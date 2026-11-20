"""CollaborationService over gRPC (contracts/proto/wfk/collaboration_service/v1)."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, NoReturn, TypeVar

import grpc
from google.protobuf.timestamp_pb2 import Timestamp
from psycopg.rows import DictRow

from wfk.collaboration_service.v1 import collaboration_pb2 as pb
from wfk.collaboration_service.v1 import collaboration_pb2_grpc
from wfk.common.v1 import common_pb2

from core_python.collaboration.adapters.answerer import Answerer
from core_python.collaboration.adapters.colleagues import Colleagues
from core_python.collaboration.adapters.postgres.conversations import (
    PERSON_WHO,
    Conversations,
    Who,
)
from core_python.collaboration.adapters.postgres.reviews import Reviews
from core_python.collaboration.adapters.postgres.standups import Standups
from core_python.collaboration.domain.conversations import MAX_CALL_TURNS, PERSON, speaker
from core_python.collaboration.domain.errors import Closed, Invalid, NotAParticipant, NotFound
from core_python.collaboration.domain.review import VERDICTS
from core_python.collaboration.domain.standup import DISCUSSION_S

T = TypeVar("T")
MAX_TEXT = 20_000
KIND_TO_PB = {
    "direct": pb.CONVERSATION_KIND_DIRECT,
    "call": pb.CONVERSATION_KIND_CALL,
    "standup": pb.CONVERSATION_KIND_STANDUP,
}
KIND_FROM_PB = {v: k for k, v in KIND_TO_PB.items()}


async def _abort(context: grpc.aio.ServicerContext, code: grpc.StatusCode, msg: str) -> NoReturn:
    await context.abort(code, msg)
    raise AssertionError("unreachable")


def _ts(value: Any) -> Timestamp:
    ts = Timestamp()
    ts.FromDatetime(value)
    return ts


def tenant_of(t: common_pb2.TenantContext) -> str:
    try:
        return str(uuid.UUID(t.tenant_id))
    except ValueError:
        raise Invalid("tenant.tenant_id must be a UUID") from None


def who(t: common_pb2.TenantContext) -> Who:
    """The speaker: an employee (actor kind EMPLOYEE) or the person (anyone else)."""
    if t.actor.kind == common_pb2.ACTOR_KIND_EMPLOYEE:
        if not t.actor.id:
            raise Invalid("an employee caller needs actor.id")
        return Who(*speaker("employee", t.actor.id))
    return Who(*speaker("person", t.actor.id))


def text_of(value: str) -> str:
    text = value.strip()
    if not text or len(text) > MAX_TEXT:
        raise Invalid(f"text is required (at most {MAX_TEXT:,} characters)")
    return text


def key_of(k: common_pb2.IdempotencyKey) -> str:
    if not k.value or len(k.value) > 200:
        raise Invalid("idempotency_key is required (at most 200 characters)")
    return k.value


def conversation_id_of(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise Invalid("conversation_id must be a UUID") from None


def message_pb(row: DictRow) -> pb.Message:
    return pb.Message(
        conversation_id=str(row["conversation_id"]),
        seq=row["seq"],
        message_id=str(row["message_id"]),
        author=row["author"],
        author_kind=row["author_kind"],
        kind=row["kind"],
        text=row["text"],
        created_at=_ts(row["created_at"]),
    )


def conversation_pb(
    row: DictRow, participants: list[DictRow], last: DictRow | None = None
) -> pb.Conversation:
    c = pb.Conversation(
        conversation_id=str(row["conversation_id"]),
        kind=KIND_TO_PB[row["kind"]],
        topic=row["topic"],
        status=row["status"],
        started_by=row["started_by"],
        participants=[pb.Participant(id=p["participant"], kind=p["kind"]) for p in participants],
        turns=row["turns"],
        max_turns=row["max_turns"],
        last_seq=row["last_seq"],
        created_at=_ts(row["created_at"]),
        updated_at=_ts(row["updated_at"]),
    )
    if last is not None:
        c.last_message.CopyFrom(message_pb(last))
    return c


def standup_pb(row: DictRow) -> pb.Standup:
    summary = row["summary"] or {}
    s = pb.Standup(
        standup_id=str(row["standup_id"]),
        department_id=row["department_id"],
        status=row["status"],
        led_by=row["led_by"],
        started_by=row["started_by"],
        discussion_s=row["discussion_s"],
        assign_next_steps=row["assign_next_steps"],
        reports=[
            pb.StandupReport(
                employee_id=r.get("employee_id", ""),
                title=r.get("title", ""),
                done=r.get("done", ""),
                next=r.get("next", ""),
                blockers=r.get("blockers", ""),
                idle=bool(r.get("idle")),
            )
            for r in row["reports"]
        ],
        where_we_are=summary.get("where_we_are", ""),
        where_we_go=summary.get("where_we_go", ""),
        next_steps=[
            pb.NextStep(
                owner=n.get("owner", ""), action=n.get("action", ""), task_id=n.get("task_id", "")
            )
            for n in summary.get("next_steps", [])
        ],
        risks=list(summary.get("risks", [])),
        error=row["error"],
        created_at=_ts(row["created_at"]),
    )
    if row["finished_at"] is not None:
        s.finished_at.CopyFrom(_ts(row["finished_at"]))
    return s


class PersonOnly(Exception):
    pass


def _person_only(t: common_pb2.TenantContext, what: str) -> None:
    if t.actor.kind != common_pb2.ACTOR_KIND_HUMAN:
        raise PersonOnly(f"only the person (the CEO) can {what}")


def review_id_of(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise Invalid("review_id must be a UUID") from None


def standing_pb(s: dict[str, Any] | None) -> pb.Standing:
    if not s:
        return pb.Standing()
    return pb.Standing(
        payroll_usd=str(s.get("payroll_usd", "0")),
        model_cost_usd=str(s.get("model_cost_usd", "0")),
        people=int(s.get("people", 0)),
        unpaid=int(s.get("unpaid", 0)),
        idle=int(s.get("idle", 0)),
        recommended={str(k): int(v) for k, v in (s.get("recommended") or {}).items()},
        where_we_stand=str(s.get("where_we_stand", "")),
        strong=list(s.get("strong") or []),
        concerns=list(s.get("concerns") or []),
        by=str(s.get("by", "")),
    )


def review_pb(row: DictRow) -> pb.WeeklyReview:
    r = pb.WeeklyReview(
        review_id=str(row["review_id"]),
        week_start=_ts(row["week_start"]),
        week_end=_ts(row["week_end"]),
        status=row["status"],
        started_by=row["started_by"],
        people=row["people"],
        standing=standing_pb(row["standing"]),
        error=row["error"],
        created_at=_ts(row["created_at"]),
    )
    if row["finished_at"] is not None:
        r.finished_at.CopyFrom(_ts(row["finished_at"]))
    return r


def _items(raw: list[dict[str, Any]]) -> list[pb.WorkItem]:
    return [
        pb.WorkItem(
            task_id=t.get("task_id", ""),
            title=t.get("title", ""),
            status=t.get("status", ""),
            output=(t.get("output") or "")[:2000],
        )
        for t in raw
    ]


def report_pb(row: DictRow) -> pb.WeeklyReport:
    p, f, c = row["person"], row["facts"], row["case"]
    rec = row["recommendation"] or {}
    u = f.get("usage") or {}
    salary = p.get("weekly_salary_usd")
    r = pb.WeeklyReport(
        review_id=str(row["review_id"]),
        employee_id=row["employee_id"],
        name=p.get("name", ""),
        title=p.get("title", ""),
        department_id=p.get("department_id", ""),
        manager_id=p.get("manager_id", ""),
        is_co_ceo=bool(p.get("is_co_ceo")),
        model=p.get("model", ""),
        weekly_salary_usd="" if salary is None else str(salary),
        finished=_items(f.get("finished") or []),
        failed=_items(f.get("failed") or []),
        open=_items(f.get("open") or []),
        runs=int(u.get("runs", 0)),
        completed_runs=int(u.get("completed", 0)),
        failed_runs=int(u.get("failed", 0)),
        tokens=int(u.get("input_tokens", 0)) + int(u.get("output_tokens", 0)),
        model_cost_usd=str(u.get("cost_usd", "0")),
        run_hours=round(int(u.get("run_seconds", 0)) / 3600, 1),
        capped=bool(f.get("capped")),
        idle=bool(c.get("idle")),
        case_summary=c.get("summary", ""),
        highlights=[
            pb.Highlight(task_id=h.get("task_id", ""), worth=h.get("worth", ""))
            for h in c.get("highlights") or []
        ],
        justified=c.get("justified", "unclear"),
        why=c.get("why", ""),
        struck=int(c.get("struck", 0)),
        case_fallback=bool(c.get("fallback")),
        recommended_by=rec.get("by", ""),
        recommendation=rec.get("verdict", ""),
        recommendation_reason=rec.get("reason", ""),
        recommendation_automatic=bool(rec.get("automatic")),
        verdict=row["verdict"] or "",
        verdict_note=row["verdict_note"],
        decided_by=row["decided_by"] or "",
    )
    if row["decided_at"] is not None:
        r.decided_at.CopyFrom(_ts(row["decided_at"]))
    return r


class CollaborationServicer(collaboration_pb2_grpc.CollaborationServiceServicer):
    def __init__(
        self,
        conversations: Conversations,
        answerer: Answerer,
        colleagues: Colleagues,
        standups: Standups,
        reviews: Reviews,
    ) -> None:
        self.conversations = conversations
        self.answerer = answerer
        self.colleagues = colleagues
        self.standups = standups
        self.reviews = reviews

    async def _guard(
        self, context: grpc.aio.ServicerContext, call: Callable[[], Awaitable[T]]
    ) -> T:
        try:
            return await call()
        except Invalid as exc:
            await _abort(context, grpc.StatusCode.INVALID_ARGUMENT, str(exc))
        except NotFound as exc:
            await _abort(context, grpc.StatusCode.NOT_FOUND, str(exc))
        except Closed as exc:
            await _abort(context, grpc.StatusCode.FAILED_PRECONDITION, str(exc))
        except (NotAParticipant, PersonOnly) as exc:
            await _abort(context, grpc.StatusCode.PERMISSION_DENIED, str(exc))

    async def SendMessage(
        self, request: pb.SendMessageRequest, context: grpc.aio.ServicerContext
    ) -> pb.SendMessageResponse:
        async def call() -> pb.SendMessageResponse:
            tenant, frm = tenant_of(request.tenant), who(request.tenant)
            to = request.to.strip()
            if not to:
                raise Invalid("to is required: an employee id or 'person'")
            target = PERSON_WHO if to == PERSON else Who(to, "employee", to)
            row = await self.conversations.send(
                tenant, frm, target, text_of(request.text), key_of(request.idempotency_key)
            )
            return pb.SendMessageResponse(message=message_pb(row))

        return await self._guard(context, call)

    async def PostMessage(
        self, request: pb.PostMessageRequest, context: grpc.aio.ServicerContext
    ) -> pb.PostMessageResponse:
        async def call() -> pb.PostMessageResponse:
            row = await self.conversations.post(
                tenant_of(request.tenant),
                conversation_id_of(request.conversation_id),
                who(request.tenant),
                text_of(request.text),
                key_of(request.idempotency_key),
            )
            return pb.PostMessageResponse(message=message_pb(row))

        return await self._guard(context, call)

    async def ListConversations(
        self, request: pb.ListConversationsRequest, context: grpc.aio.ServicerContext
    ) -> pb.ListConversationsResponse:
        async def call() -> pb.ListConversationsResponse:
            limit = request.limit or 50
            if not 1 <= limit <= 200:
                raise Invalid("limit must be 1 to 200")
            rows = await self.conversations.list(
                tenant_of(request.tenant),
                participant=request.participant or None,
                kind=KIND_FROM_PB.get(request.kind),
                limit=limit,
            )
            return pb.ListConversationsResponse(
                conversations=[conversation_pb(c, p, last) for c, p, last in rows]
            )

        return await self._guard(context, call)

    async def GetConversation(
        self, request: pb.GetConversationRequest, context: grpc.aio.ServicerContext
    ) -> pb.GetConversationResponse:
        async def call() -> pb.GetConversationResponse:
            limit = request.limit or 200
            if not 1 <= limit <= 500:
                raise Invalid("limit must be 1 to 500")
            thread = await self.conversations.thread(
                tenant_of(request.tenant),
                conversation_id_of(request.conversation_id),
                max(request.after_seq, 0),
                limit,
            )
            return pb.GetConversationResponse(
                conversation=conversation_pb(thread.conversation, thread.participants),
                messages=[message_pb(m) for m in thread.messages],
            )

        return await self._guard(context, call)

    async def ReadInbox(
        self, request: pb.ReadInboxRequest, context: grpc.aio.ServicerContext
    ) -> pb.ReadInboxResponse:
        async def call() -> pb.ReadInboxResponse:
            rows = await self.conversations.inbox(
                tenant_of(request.tenant), who(request.tenant).participant
            )
            return pb.ReadInboxResponse(messages=[message_pb(r) for r in rows])

        return await self._guard(context, call)

    async def AskColleague(
        self, request: pb.AskColleagueRequest, context: grpc.aio.ServicerContext
    ) -> pb.AskColleagueResponse:
        async def call() -> pb.AskColleagueResponse:
            tenant, caller = tenant_of(request.tenant), who(request.tenant)
            key, question = key_of(request.idempotency_key), text_of(request.question)
            name = request.colleague.strip()
            if name == caller.participant:
                raise Invalid("ask someone else: you cannot call yourself")
            colleague = await self.colleagues.get(tenant, name)
            if colleague is None:
                raise NotFound(f"no employee {name!r} to call")
            if colleague.status != "active":
                raise Closed(f"{name} is {colleague.status} and cannot take calls")
            turn = await self.conversations.ask(
                tenant,
                caller,
                name,
                question,
                key,
                conversation_id=conversation_id_of(request.conversation_id)
                if request.conversation_id
                else None,
                topic=request.topic.strip() or question[:120],
            )
            answer = turn.answer
            if answer is None:
                answer = await self.answerer.answer(
                    colleague, caller.author, turn.transcript, question
                )
                left = await self.conversations.answer(
                    tenant, turn.conversation_id, name, answer, key
                )
            else:
                left = max(MAX_CALL_TURNS - turn.turns, 0)
            return pb.AskColleagueResponse(
                conversation_id=turn.conversation_id, answer=answer, turns_left=left
            )

        return await self._guard(context, call)

    # ---- standups --------------------------------------------------------------------------

    async def StartStandup(
        self, request: pb.StartStandupRequest, context: grpc.aio.ServicerContext
    ) -> pb.StartStandupResponse:
        async def call() -> pb.StartStandupResponse:
            seconds = request.discussion_s if request.HasField("discussion_s") else DISCUSSION_S
            if not 0 <= seconds <= 3600:
                raise Invalid("discussion_s must be 0 to 3600")
            if len(request.department_id) > 63:
                raise Invalid("department_id is at most 63 characters")
            row = await self.standups.start(
                tenant_of(request.tenant),
                key_of(request.idempotency_key),
                department_id=request.department_id,
                discussion_s=seconds,
                assign_next_steps=request.assign_next_steps,
                started_by=who(request.tenant).author,
            )
            return pb.StartStandupResponse(standup=standup_pb(row))

        return await self._guard(context, call)

    async def GetStandup(
        self, request: pb.GetStandupRequest, context: grpc.aio.ServicerContext
    ) -> pb.GetStandupResponse:
        async def call() -> pb.GetStandupResponse:
            row = await self.standups.get(
                tenant_of(request.tenant), conversation_id_of(request.standup_id)
            )
            return pb.GetStandupResponse(standup=standup_pb(row))

        return await self._guard(context, call)

    async def ListStandups(
        self, request: pb.ListStandupsRequest, context: grpc.aio.ServicerContext
    ) -> pb.ListStandupsResponse:
        async def call() -> pb.ListStandupsResponse:
            limit = request.limit or 20
            if not 1 <= limit <= 100:
                raise Invalid("limit must be 1 to 100")
            rows = await self.standups.list(tenant_of(request.tenant), limit)
            return pb.ListStandupsResponse(standups=[standup_pb(r) for r in rows])

        return await self._guard(context, call)

    async def EndStandupDiscussion(
        self, request: pb.EndStandupDiscussionRequest, context: grpc.aio.ServicerContext
    ) -> pb.EndStandupDiscussionResponse:
        async def call() -> pb.EndStandupDiscussionResponse:
            row = await self.standups.request_end(
                tenant_of(request.tenant), conversation_id_of(request.standup_id)
            )
            return pb.EndStandupDiscussionResponse(standup=standup_pb(row))

        return await self._guard(context, call)

    # ---- weekly reviews --------------------------------------------------------------------

    async def StartWeeklyReview(
        self, request: pb.StartWeeklyReviewRequest, context: grpc.aio.ServicerContext
    ) -> pb.StartWeeklyReviewResponse:
        async def call() -> pb.StartWeeklyReviewResponse:
            _person_only(request.tenant, "ask for the weekly reports")
            now = datetime.now(UTC)
            until = request.week_end.ToDatetime(tzinfo=UTC) if request.HasField("week_end") else now
            if until > now + timedelta(minutes=5):
                raise Invalid("week_end cannot be in the future")
            row = await self.reviews.start(
                tenant_of(request.tenant),
                key_of(request.idempotency_key),
                since=until - timedelta(days=7),
                until=until,
                started_by=who(request.tenant).author,
            )
            return pb.StartWeeklyReviewResponse(review=review_pb(row))

        return await self._guard(context, call)

    async def GetWeeklyReview(
        self, request: pb.GetWeeklyReviewRequest, context: grpc.aio.ServicerContext
    ) -> pb.GetWeeklyReviewResponse:
        async def call() -> pb.GetWeeklyReviewResponse:
            review, reports = await self.reviews.get(
                tenant_of(request.tenant), review_id_of(request.review_id)
            )
            return pb.GetWeeklyReviewResponse(
                review=review_pb(review), reports=[report_pb(r) for r in reports]
            )

        return await self._guard(context, call)

    async def ListWeeklyReviews(
        self, request: pb.ListWeeklyReviewsRequest, context: grpc.aio.ServicerContext
    ) -> pb.ListWeeklyReviewsResponse:
        async def call() -> pb.ListWeeklyReviewsResponse:
            limit = request.limit or 20
            if not 1 <= limit <= 100:
                raise Invalid("limit must be 1 to 100")
            rows = await self.reviews.list(tenant_of(request.tenant), limit)
            return pb.ListWeeklyReviewsResponse(reviews=[review_pb(r) for r in rows])

        return await self._guard(context, call)

    async def DecideReport(
        self, request: pb.DecideReportRequest, context: grpc.aio.ServicerContext
    ) -> pb.DecideReportResponse:
        async def call() -> pb.DecideReportResponse:
            _person_only(request.tenant, "decide on an employee")
            if request.verdict not in VERDICTS:
                raise Invalid("verdict must be keep, watch or let_go")
            if len(request.note) > 2_000:
                raise Invalid("note is at most 2,000 characters")
            tenant, review_id = tenant_of(request.tenant), review_id_of(request.review_id)
            review, reports = await self.reviews.get(tenant, review_id)
            if review["status"] != "done":
                raise Closed("the review is still being written: decide once it is done")
            if request.employee_id not in {r["employee_id"] for r in reports}:
                raise Invalid(f"{request.employee_id} is not in this review")
            by = who(request.tenant).author
            # Pause first: if it fails nothing is recorded, and a retry pauses again harmlessly.
            if request.verdict == "let_go":
                await self.colleagues.pause(tenant, request.employee_id, by)
            row = await self.reviews.decide(
                tenant, review_id, request.employee_id, request.verdict,
                request.note.strip(), by=by,
            )  # fmt: skip
            return pb.DecideReportResponse(
                report=report_pb(row), paused=request.verdict == "let_go"
            )

        return await self._guard(context, call)
