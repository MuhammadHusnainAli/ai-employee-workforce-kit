"""The WeeklyReview's activities: everything that reads the org chart, the task and run modules,
calls a model, or writes collab_db. Each one reads back what it already stored before doing any
work, so a retry never asks a model twice."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC
from decimal import Decimal, InvalidOperation
from typing import Any

from agent_harness.llm_providers import CompletionRequest, Provider
from agent_harness.types import Message
from google.protobuf.timestamp_pb2 import Timestamp
from temporalio import activity

from wfk.agent_runtime.v1 import runs_pb2
from wfk.common.v1 import common_pb2
from wfk.task_service.v1 import tasks_pb2 as tasks
from wfk.workforce_service.v1 import workforce_pb2 as wf

from core_python.collaboration.adapters.postgres.reviews import Reviews
from core_python.collaboration.domain.review import (
    TASK_LIMIT,
    Case,
    Person,
    Recommendation,
    ReportView,
    Usage,
    WeekFacts,
    WorkItem,
    case_prompt,
    idle_case,
    idle_recommendation,
    lead_for,
    no_lead,
    parse_case,
    parse_recommendation,
    parse_summary,
    plain_summary,
    recommendation_prompt,
    standing,
    summary_prompt,
    week_facts,
)
from core_python.collaboration.review.types import (
    CaseInput,
    FailInput,
    FinishInput,
    LeadInput,
    ReviewInput,
    StatusInput,
)
from core_python.collaboration.standup.activities import TASK_STATUS


def _service(tenant_id: str) -> common_pb2.TenantContext:
    return common_pb2.TenantContext(
        tenant_id=tenant_id,
        actor=common_pb2.Actor(kind=common_pb2.ACTOR_KIND_SERVICE, id="collaboration"),
    )


def _ts(value: Any) -> Timestamp:
    out = Timestamp()
    out.FromDatetime(value)
    return out


def _decimal(value: str) -> Decimal | None:
    try:
        return Decimal(value) if value else None
    except InvalidOperation:
        return None


class ReviewActivities:
    def __init__(
        self,
        store: Reviews,
        workforce: Any,
        tasks: Any,
        runs: Any,
        provider: Provider,
        *,
        deadline_s: float = 10.0,
    ) -> None:
        self.store = store
        self.workforce = workforce
        self.tasks = tasks
        self.runs = runs
        self.provider = provider
        self.deadline_s = deadline_s

    async def _ask(self, who: Person, purpose: str, system: str, user: str, tokens: int) -> str:
        req = CompletionRequest.model_validate(
            {
                "model": who.model,
                "system": system,
                "messages": [Message.user(user)],
                "max_tokens": tokens,
                "temperature": 0.2,
                "metadata": {"purpose": purpose, "employee_id": who.employee_id},
            }
        )
        return (await self.provider.complete(req)).message.text or ""

    @activity.defn(name="review_roster")
    async def roster(self, inp: ReviewInput) -> list[Person]:
        """Every active employee with its model, role and weekly salary, the co-CEO first."""
        chart = await self.workforce.GetOrgChart(
            wf.GetOrgChartRequest(tenant=_service(inp.tenant_id)), timeout=self.deadline_s
        )
        people: list[Person] = []
        for e in chart.employees:
            if e.status != wf.EMPLOYEE_STATUS_ACTIVE or not e.active_version:
                continue
            got = await self.workforce.GetVersion(
                wf.GetVersionRequest(tenant=_service(inp.tenant_id), employee_id=e.employee_id),
                timeout=self.deadline_s,
            )
            people.append(
                Person(
                    employee_id=e.employee_id,
                    name=e.name,
                    title=e.title,
                    role=got.version.role,
                    department_id=e.department_id,
                    manager_id=e.manager_id,
                    is_co_ceo=e.is_co_ceo,
                    model=got.version.model,
                    weekly_salary_usd=_decimal(e.weekly_salary_usd),
                )
            )
        people.sort(key=lambda p: (not p.is_co_ceo, p.department_id, p.employee_id))
        return people

    async def _facts(self, inp: ReviewInput, p: Person) -> WeekFacts:
        listed = await self.tasks.ListTasks(
            tasks.ListTasksRequest(
                tenant=_service(inp.tenant_id), employee_id=p.employee_id, limit=TASK_LIMIT
            ),
            timeout=self.deadline_s,
        )
        items = [
            WorkItem(
                task_id=t.task_id,
                title=t.title,
                status=TASK_STATUS.get(t.status, "queued"),
                updated_at=t.updated_at.ToDatetime(tzinfo=UTC),
                output=t.output,
            )
            for t in listed.tasks
        ]
        used = await self.runs.GetEmployeeUsage(
            runs_pb2.GetEmployeeUsageRequest(
                tenant=_service(inp.tenant_id),
                employee_id=p.employee_id,
                since=_ts(inp.since),
                until=_ts(inp.until),
            ),
            timeout=self.deadline_s,
        )
        usage = Usage(
            runs=used.runs,
            completed=used.completed,
            failed=used.failed,
            input_tokens=used.input_tokens,
            output_tokens=used.output_tokens,
            cost_usd=_decimal(used.cost_usd) or Decimal(0),
            run_seconds=used.run_seconds,
        )
        return week_facts(
            items,
            usage,
            p.weekly_salary_usd,
            since=inp.since,
            until=inp.until,
            capped=len(items) >= TASK_LIMIT,
        )

    @activity.defn(name="review_case")
    async def case(self, c: CaseInput) -> Case:
        """The facts of one employee's week and its case, stored once."""
        inp, p = c.inp, c.person
        kept = await self.store.report(inp.tenant_id, inp.review_id, p.employee_id)
        if kept is not None:
            return Case.model_validate(kept["case"])
        facts = await self._facts(inp, p)
        if facts.idle:
            case = idle_case()
        else:
            system, user = case_prompt(p, facts)
            case = parse_case(
                await self._ask(p, "review-case", system, user, 700), facts.task_ids()
            )
        row = await self.store.keep_case(
            inp.tenant_id,
            inp.review_id,
            p.employee_id,
            p.model_dump(mode="json"),
            facts.model_dump(mode="json"),
            case.model_dump(mode="json"),
        )
        return Case.model_validate(row["case"])

    @activity.defn(name="review_lead")
    async def lead(self, li: LeadInput) -> Recommendation:
        """The lead's recommendation on one report, stored once."""
        inp, p = li.inp, li.person
        row = await self.store.report(inp.tenant_id, inp.review_id, p.employee_id)
        if row is None:
            raise RuntimeError(f"no report for {p.employee_id} yet")  # the case comes first
        if row["recommendation"] is not None:
            return Recommendation.model_validate(row["recommendation"])
        facts = WeekFacts.model_validate(row["facts"])
        case = Case.model_validate(row["case"])
        lead = lead_for(p, li.people)
        if facts.idle:
            rec = idle_recommendation(lead)
        elif lead is None:
            rec = no_lead()
        else:
            system, user = recommendation_prompt(lead, p, facts, case)
            text = await self._ask(lead, "review-lead", system, user, 300)
            rec = parse_recommendation(text, lead.employee_id)
        kept = await self.store.keep_recommendation(
            inp.tenant_id, inp.review_id, p.employee_id, rec.model_dump(mode="json")
        )
        return Recommendation.model_validate(kept)

    @activity.defn(name="review_status")
    async def status(self, s: StatusInput) -> None:
        await self.store.set_status(s.inp.tenant_id, s.inp.review_id, s.status, s.people)

    @activity.defn(name="review_finish")
    async def finish(self, f: FinishInput) -> None:
        """Where the company stands: computed figures, plus the co-CEO's note when there is one."""
        inp = f.inp
        review, rows = await self.store.get(inp.tenant_id, inp.review_id)
        if review["status"] == "done":
            return
        views = [
            ReportView(
                person=Person.model_validate(r["person"]),
                facts=WeekFacts.model_validate(r["facts"]),
                case=Case.model_validate(r["case"]),
                recommendation=Recommendation.model_validate(r["recommendation"] or {}),
            )
            for r in rows
        ]
        figures = standing(views)
        ceo = next((p for p in f.people if p.is_co_ceo), None)
        if ceo is None or not views:
            result = plain_summary(figures)
        else:
            system, user = summary_prompt(ceo, views, figures)
            text = await self._ask(ceo, "review-summary", system, user, 700)
            result = parse_summary(
                text, figures, {v.person.employee_id for v in views}, ceo.employee_id
            )
        await self.store.finish(inp.tenant_id, inp.review_id, result.model_dump(mode="json"))

    @activity.defn(name="review_fail")
    async def fail(self, f: FailInput) -> None:
        await self.store.fail(f.inp.tenant_id, f.inp.review_id, f.error)

    def all(self) -> list[Callable[..., Any]]:
        return [self.roster, self.case, self.lead, self.status, self.finish, self.fail]
