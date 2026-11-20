"""Weekly reviews over real gRPC (just up): who may start and decide, and what let_go does."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import grpc
import pytest
from agent_harness import FakeProvider
from google.protobuf.timestamp_pb2 import Timestamp

from wfk.collaboration_service.v1 import collaboration_pb2 as pb
from wfk.collaboration_service.v1 import collaboration_pb2_grpc
from wfk_platform.db import Database

from core_python.collaboration.adapters.answerer import Answerer
from core_python.collaboration.adapters.colleagues import StaticColleagues
from core_python.collaboration.adapters.postgres.reviews import Reviews
from core_python.collaboration.app import create_server, source
from core_python.collaboration.settings import Settings

from .test_collaboration_api import as_employee, as_person, key

pytestmark = pytest.mark.integration
Stub = collaboration_pb2_grpc.CollaborationServiceStub


@dataclass
class Rig:
    stub: Stub
    colleagues: StaticColleagues
    store: Reviews


@pytest.fixture
async def rig(collab_db: Database) -> AsyncIterator[Rig]:
    colleagues = StaticColleagues({})
    settings = Settings(host="127.0.0.1")
    server, _, port = create_server(
        settings, collab_db, port=0, answerer=Answerer(FakeProvider(["x"], loop=True)),
        colleagues=colleagues,
    )  # fmt: skip
    await server.start()
    async with grpc.aio.insecure_channel(f"127.0.0.1:{port}") as channel:
        yield Rig(Stub(channel), colleagues, Reviews(collab_db, source(settings)))
    await server.stop(grace=None)


async def code(call: object) -> grpc.StatusCode:
    with pytest.raises(grpc.aio.AioRpcError) as caught:
        await call  # type: ignore[misc]
    return caught.value.code()


async def done_review(r: Rig, t: str) -> str:
    """A review started over the API, then written as the workflow would (two reports)."""
    got = await r.stub.StartWeeklyReview(
        pb.StartWeeklyReviewRequest(tenant=as_person(t), idempotency_key=key())
    )
    rid = got.review.review_id
    for eid in ("ivy", "sam"):
        facts = {
            "since": "2026-11-13T00:00:00+00:00", "until": "2026-11-20T00:00:00+00:00",
            "finished": [{"task_id": f"t-{eid}", "title": "Work", "status": "completed",
                          "updated_at": "2026-11-19T00:00:00+00:00", "output": "Done"}],
            "usage": {"runs": 1, "cost_usd": "0.10", "run_seconds": 7200},
        }  # fmt: skip
        case = {"summary": "Worked.", "highlights": [{"task_id": f"t-{eid}", "worth": "Some"}],
                "justified": "partly", "struck": 1}  # fmt: skip
        person = {
            "employee_id": eid,
            "name": eid.title(),
            "model": "claude-haiku",
            "weekly_salary_usd": "500.00",
            "manager_id": "sam" if eid == "ivy" else "",
        }
        await r.store.keep_case(t, rid, eid, person, facts, case)
        await r.store.keep_recommendation(
            t, rid, eid, {"by": "sam", "verdict": "watch", "reason": "Thin."}
        )
    await r.store.finish(t, rid, {"payroll_usd": "1000.00", "model_cost_usd": "0.20", "people": 2})
    return rid


async def test_only_the_person_asks_for_reports_and_one_runs_at_a_time(rig: Rig) -> None:
    t = str(uuid.uuid4())
    as_ceo = pb.StartWeeklyReviewRequest(tenant=as_employee("cora", t), idempotency_key=key())
    assert await code(rig.stub.StartWeeklyReview(as_ceo)) == grpc.StatusCode.PERMISSION_DENIED
    first = await rig.stub.StartWeeklyReview(
        pb.StartWeeklyReviewRequest(tenant=as_person(t), idempotency_key=key("k"))
    )
    r = first.review
    assert r.status == "collecting" and r.started_by == "maria"
    span = r.week_end.ToDatetime() - r.week_start.ToDatetime()
    assert span == timedelta(days=7)
    again = await rig.stub.StartWeeklyReview(
        pb.StartWeeklyReviewRequest(tenant=as_person(t), idempotency_key=key("k"))
    )
    assert again.review.review_id == r.review_id
    second = pb.StartWeeklyReviewRequest(tenant=as_person(t), idempotency_key=key())
    assert await code(rig.stub.StartWeeklyReview(second)) == grpc.StatusCode.FAILED_PRECONDITION
    future = Timestamp()
    future.FromDatetime(datetime.now(UTC) + timedelta(days=2))
    ahead = pb.StartWeeklyReviewRequest(
        tenant=as_person(str(uuid.uuid4())), idempotency_key=key(), week_end=future
    )
    assert await code(rig.stub.StartWeeklyReview(ahead)) == grpc.StatusCode.INVALID_ARGUMENT


async def test_no_verdict_until_the_review_is_done(rig: Rig) -> None:
    t = str(uuid.uuid4())
    got = await rig.stub.StartWeeklyReview(
        pb.StartWeeklyReviewRequest(tenant=as_person(t), idempotency_key=key())
    )
    early = pb.DecideReportRequest(
        tenant=as_person(t), review_id=got.review.review_id, employee_id="ivy", verdict="keep"
    )
    assert await code(rig.stub.DecideReport(early)) == grpc.StatusCode.FAILED_PRECONDITION


async def test_the_person_reads_every_report_and_decides(rig: Rig) -> None:
    t = str(uuid.uuid4())
    rid = await done_review(rig, t)
    got = await rig.stub.GetWeeklyReview(
        pb.GetWeeklyReviewRequest(tenant=as_person(t), review_id=rid)
    )
    assert got.review.status == "done" and got.review.standing.payroll_usd == "1000.00"
    ivy = next(x for x in got.reports if x.employee_id == "ivy")
    assert (ivy.weekly_salary_usd, ivy.model, ivy.manager_id) == ("500.00", "claude-haiku", "sam")
    assert [w.task_id for w in ivy.finished] == ["t-ivy"] and ivy.run_hours == 2.0
    assert (ivy.struck, ivy.justified, ivy.recommendation, ivy.recommended_by) == (
        1,
        "partly",
        "watch",
        "sam",
    )

    keep = await rig.stub.DecideReport(
        pb.DecideReportRequest(
            tenant=as_person(t), review_id=rid, employee_id="sam", verdict="keep", note="Good."
        )
    )
    assert (keep.report.verdict, keep.paused) == ("keep", False)
    let_go = await rig.stub.DecideReport(
        pb.DecideReportRequest(
            tenant=as_person(t), review_id=rid, employee_id="ivy", verdict="let_go"
        )
    )
    assert (let_go.report.verdict, let_go.paused, let_go.report.decided_by) == (
        "let_go",
        True,
        "maria",
    )
    assert rig.colleagues.paused == ["ivy"], "let go pauses; nothing is deleted"
    assert rig.colleagues.paused.count("sam") == 0


async def test_bad_verdicts_and_callers(rig: Rig) -> None:
    t = str(uuid.uuid4())
    rid = await done_review(rig, t)

    def decide(**kw: object) -> pb.DecideReportRequest:
        base: dict[str, object] = {
            "tenant": as_person(t),
            "review_id": rid,
            "employee_id": "ivy",
            "verdict": "keep",
        }
        return pb.DecideReportRequest(**{**base, **kw})  # type: ignore[arg-type]

    assert (
        await code(rig.stub.DecideReport(decide(verdict="fire")))
        == grpc.StatusCode.INVALID_ARGUMENT
    )
    assert (
        await code(rig.stub.DecideReport(decide(employee_id="nobody")))
        == grpc.StatusCode.INVALID_ARGUMENT
    )
    assert (
        await code(rig.stub.DecideReport(decide(tenant=as_employee("sam", t))))
        == grpc.StatusCode.PERMISSION_DENIED
    )
    assert (
        await code(rig.stub.DecideReport(decide(review_id="x"))) == grpc.StatusCode.INVALID_ARGUMENT
    )
    other = str(uuid.uuid4())
    hidden = pb.GetWeeklyReviewRequest(tenant=as_person(other), review_id=rid)
    assert await code(rig.stub.GetWeeklyReview(hidden)) == grpc.StatusCode.NOT_FOUND
    assert rig.colleagues.paused == []
    listed = await rig.stub.ListWeeklyReviews(pb.ListWeeklyReviewsRequest(tenant=as_person(t)))
    assert [x.review_id for x in listed.reviews] == [rid]
