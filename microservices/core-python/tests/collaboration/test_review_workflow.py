"""The WeeklyReview workflow on the local stack (just up): Temporal and collab_db are real; the
org chart, tasks and run ledger are faked at their gRPC surface; the model is scripted."""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from agent_harness import FakeProvider
from agent_harness.llm_providers import CompletionRequest
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from wfk.agent_runtime.v1 import runs_pb2
from wfk.task_service.v1 import tasks_pb2 as tasks
from wfk.workforce_service.v1 import workforce_pb2 as wf
from wfk_platform.db import Database

from core_python.collaboration.adapters.postgres.reviews import Reviews
from core_python.collaboration.review.activities import ReviewActivities
from core_python.collaboration.review.types import CaseInput, ReviewInput
from core_python.collaboration.review.workflow import WeeklyReview
from core_python.collaboration.standup.activities import StandupActivities
from core_python.collaboration.worker import build_worker, review_workflow_id

from .test_standup_workflow import Fake, ts

pytestmark = pytest.mark.integration
SOURCE = "//cell-test/collaboration"


def chart() -> wf.GetOrgChartResponse:
    def e(eid: str, title: str, manager: str = "", **kw: object) -> wf.Employee:
        return wf.Employee(
            employee_id=eid, name=eid.title(), title=title, manager_id=manager, active_version=1,
            status=kw.pop("status", wf.EMPLOYEE_STATUS_ACTIVE), **kw,  # type: ignore[arg-type]
        )  # fmt: skip

    return wf.GetOrgChartResponse(
        employees=[
            e("cora", "Co-CEO", is_co_ceo=True, weekly_salary_usd="2000.00"),
            e("sam", "Head of Sales", "cora", department_id="sales", weekly_salary_usd="1500.00"),
            e("ivy", "Sales Intern", "sam", department_id="sales", weekly_salary_usd="500.00"),
            e("mo", "Designer", "cora"),  # no salary, no work
            e("gone", "Analyst", "cora", status=wf.EMPLOYEE_STATUS_PAUSED),
        ]
    )


def tasks_of(req: tasks.ListTasksRequest) -> tasks.ListTasksResponse:
    now = datetime.now(UTC)
    mine = {
        "ivy": [
            tasks.Task(task_id="t-ivy-1", title="Qualify leads", status=tasks.TASK_STATUS_COMPLETED,
                       output="12 leads qualified", updated_at=ts(now - timedelta(days=1))),
            tasks.Task(task_id="t-ivy-old", title="Old work", status=tasks.TASK_STATUS_COMPLETED,
                       updated_at=ts(now - timedelta(days=20))),
        ],
        "sam": [
            tasks.Task(task_id="t-sam-1", title="Acme demo", status=tasks.TASK_STATUS_COMPLETED,
                       output="Demo booked", updated_at=ts(now - timedelta(hours=3))),
        ],
        "cora": [
            tasks.Task(task_id="t-cora-1", title="Q4 goal", status=tasks.TASK_STATUS_RUNNING,
                       updated_at=ts(now)),
        ],
    }  # fmt: skip
    return tasks.ListTasksResponse(tasks=mine.get(req.employee_id, []))


def usage_of(req: runs_pb2.GetEmployeeUsageRequest) -> runs_pb2.GetEmployeeUsageResponse:
    cost = {"ivy": "0.10", "sam": "0.40", "cora": "1.50"}.get(req.employee_id)
    if cost is None:
        return runs_pb2.GetEmployeeUsageResponse(cost_usd="0")
    return runs_pb2.GetEmployeeUsageResponse(
        runs=2, completed=2, input_tokens=1000, output_tokens=200, cost_usd=cost, run_seconds=3600
    )


def script(req: CompletionRequest) -> str:
    meta = req.metadata or {}
    purpose, who = meta.get("purpose"), meta.get("employee_id")
    if purpose == "review-case":
        if who == "ivy":
            return json.dumps(
                {
                    "summary": "Qualified leads.",
                    "highlights": [
                        {"task_id": "t-ivy-1", "worth": "12 leads for sales"},
                        {"task_id": "t-ivy-old", "worth": "Old work, not this week"},
                        {"task_id": "t-made-up", "worth": "Closed a $1M deal"},
                    ],
                    "justified": "yes",
                    "why": "Leads matter.",
                }
            )
        return json.dumps({"summary": "Did my job.", "highlights": [], "justified": "partly"})
    if purpose == "review-lead":
        return json.dumps({"verdict": "watch", "reason": "Leads, but no deals yet."})
    return json.dumps({"where_we_stand": "Sales is moving.", "strong": ["sam"], "concerns": ["mo"]})


@dataclass
class Rig:
    client: Client
    queue: str
    store: Reviews
    provider: FakeProvider
    activities: ReviewActivities


@asynccontextmanager
async def rig(db: Database) -> AsyncIterator[Rig]:
    try:
        client = await Client.connect("127.0.0.1:7018", data_converter=pydantic_data_converter)
    except Exception as exc:
        pytest.skip(f"Temporal not running (just up): {exc}")
    workforce = Fake(
        {
            "GetOrgChart": chart(),
            "GetVersion": lambda r: wf.GetVersionResponse(
                version=wf.EmployeeVersion(role=f"{r.employee_id} works here.", model="m")
            ),
        }
    )
    provider = FakeProvider([script], loop=True)
    store = Reviews(db, SOURCE)
    acts = ReviewActivities(
        store, workforce, Fake({"ListTasks": tasks_of}), Fake({"GetEmployeeUsage": usage_of}),
        provider,
    )  # fmt: skip
    standups = StandupActivities(None, Fake(), Fake(), provider)  # type: ignore[arg-type]
    queue = f"review-test-{uuid.uuid4().hex[:8]}"
    async with build_worker(client, standups, queue, reviews=acts):
        yield Rig(client, queue, store, provider, acts)


async def run_review(r: Rig) -> tuple[str, str]:
    tenant = str(uuid.uuid4())
    until = datetime.now(UTC)
    row = await r.store.start(
        tenant, uuid.uuid4().hex, since=until - timedelta(days=7), until=until, started_by="maria"
    )
    rid = str(row["review_id"])
    inp = ReviewInput(tenant_id=tenant, review_id=rid, since=until - timedelta(days=7), until=until)
    handle = await r.client.start_workflow(
        WeeklyReview.run, inp, id=review_workflow_id(rid), task_queue=r.queue,
        execution_timeout=timedelta(seconds=90),
    )  # fmt: skip
    assert await asyncio.wait_for(handle.result(), 60) == "done"
    return tenant, rid


def purposes(p: FakeProvider) -> list[tuple[str, str]]:
    return sorted(
        ((r.metadata or {}).get("purpose", ""), (r.metadata or {}).get("employee_id", ""))
        for r in p.requests
    )


async def test_every_active_employee_reports_and_the_ceo_gets_the_standing(
    collab_db: Database,
) -> None:
    async with rig(collab_db) as r:
        tenant, rid = await run_review(r)
        review, rows = await r.store.get(tenant, rid)
    assert review["status"] == "done" and review["people"] == 4
    reports = {row["employee_id"]: row for row in rows}
    assert set(reports) == {"cora", "sam", "ivy", "mo"}, "paused people are not reviewed"

    ivy = reports["ivy"]
    assert [t["task_id"] for t in ivy["facts"]["finished"]] == ["t-ivy-1"], (
        "last month's work is out"
    )
    assert ivy["facts"]["weekly_salary_usd"] == "500.00"
    assert [h["task_id"] for h in ivy["case"]["highlights"]] == ["t-ivy-1"]
    assert ivy["case"]["struck"] == 2, "old and invented tasks are struck"
    assert ivy["recommendation"] == {
        "by": "sam", "verdict": "watch", "reason": "Leads, but no deals yet.",
        "automatic": False, "fallback": False,
    }  # fmt: skip

    assert reports["sam"]["recommendation"]["by"] == "cora"
    assert reports["cora"]["recommendation"]["automatic"], "the co-CEO reports to the person"
    mo = reports["mo"]
    assert mo["case"]["idle"] and mo["recommendation"]["verdict"] == "watch"
    assert mo["recommendation"]["automatic"]

    # One case each for the three with work, a lead for ivy and sam, one summary. Nothing for mo.
    assert purposes(r.provider) == [
        ("review-case", "cora"), ("review-case", "ivy"), ("review-case", "sam"),
        ("review-lead", "cora"), ("review-lead", "sam"), ("review-summary", "cora"),
    ]  # fmt: skip
    lead_for_ivy = next(
        q for q in r.provider.requests if (q.metadata or {}).get("purpose") == "review-lead"
        and "Sales Intern" in (q.system or "")
    )  # fmt: skip
    assert lead_for_ivy.model == "m"

    s = review["standing"]
    assert s["payroll_usd"] == "4000.00" and s["unpaid"] == 1 and s["idle"] == 1
    assert s["model_cost_usd"] == "2.000000"
    assert (s["strong"], s["concerns"], s["by"]) == (["sam"], ["mo"], "cora")


async def test_a_retried_step_never_asks_the_model_again(collab_db: Database) -> None:
    async with rig(collab_db) as r:
        tenant, rid = await run_review(r)
        before = len(r.provider.requests)
        _, rows = await r.store.get(tenant, rid)
        ivy = next(x for x in rows if x["employee_id"] == "ivy")
        person = ivy["person"]
        until = datetime.now(UTC)
        inp = ReviewInput(
            tenant_id=tenant, review_id=rid, since=until - timedelta(days=7), until=until
        )
        from core_python.collaboration.domain.review import Person

        again = await r.activities.case(CaseInput(inp=inp, person=Person.model_validate(person)))
        assert again.struck == 2
        assert len(r.provider.requests) == before


async def test_a_second_review_waits_for_the_first(collab_db: Database) -> None:
    store = Reviews(collab_db, SOURCE)
    tenant, until = str(uuid.uuid4()), datetime.now(UTC)
    await store.start(tenant, "k1", since=until - timedelta(days=7), until=until, started_by="m")
    from core_python.collaboration.domain.errors import Closed

    with pytest.raises(Closed):
        await store.start(
            tenant, "k2", since=until - timedelta(days=7), until=until, started_by="m"
        )
    same = await store.start(tenant, "k1", since=until, until=until, started_by="m")
    assert same["idempotency_key"] == "k1", "the same key is the same review"
