"""Model requests over real gRPC (just up): the head decides, approval publishes a version."""

import uuid

import grpc
import pytest

from wfk.common.v1 import common_pb2
from wfk.workforce_service.v1 import workforce_pb2 as pb
from wfk_platform.db import Database

from .test_hiring_api import employee, hire, key, person
from .test_workforce_api import Stub, code, events
from .test_workforce_api import stub as stub  # the fixture

pytestmark = pytest.mark.integration


async def company(s: Stub) -> str:
    """cora (co-CEO), sam heads sales, ivy in sales under sam, olu outside any department."""
    t = str(uuid.uuid4())
    await s.CreateDepartment(
        pb.CreateDepartmentRequest(tenant=person(t), department_id="sales", name="Sales")
    )
    hires = [
        hire("cora", is_co_ceo=True, model="claude-haiku"),
        hire(
            "sam",
            department_id="sales",
            manager_id="cora",
            department_head=True,
            model="claude-haiku",
        ),
        hire("ivy", department_id="sales", manager_id="sam", model="claude-haiku"),
        hire("olu", manager_id="cora", model="claude-haiku"),
    ]
    for h in hires:
        await s.HireEmployee(
            pb.HireEmployeeRequest(tenant=person(t), idempotency_key=key(), hire=h)
        )
    return t


def ask(
    t: str, eid: str, model: str = "claude-sonnet", k: str = ""
) -> pb.RequestModelChangeRequest:
    return pb.RequestModelChangeRequest(
        tenant=employee(t, eid),
        idempotency_key=key(k),
        employee_id=eid,
        model=model,
        reason="Long contracts need a stronger model.",
    )


def decide(
    ctx: common_pb2.TenantContext, request_id: str, approved: bool = True
) -> pb.DecideModelRequestRequest:
    return pb.DecideModelRequestRequest(
        tenant=ctx, request_id=request_id, approved=approved, note="ok"
    )


async def test_the_head_approves_and_a_new_version_thinks_with_the_new_model(
    stub: Stub, workforce_db: Database
) -> None:
    t = await company(stub)
    before = await stub.GetVersion(pb.GetVersionRequest(tenant=person(t), employee_id="ivy"))
    r = (await stub.RequestModelChange(ask(t, "ivy"))).request
    assert (r.from_model, r.to_model, r.approver_id) == ("claude-haiku", "claude-sonnet", "sam")
    assert r.status == pb.MODEL_REQUEST_STATUS_PENDING

    waiting = await stub.ListModelRequests(
        pb.ListModelRequestsRequest(
            tenant=employee(t, "sam"), approver_id="sam", status=pb.MODEL_REQUEST_STATUS_PENDING
        )
    )
    assert [x.request_id for x in waiting.requests] == [r.request_id]

    done = await stub.DecideModelRequest(decide(employee(t, "sam"), r.request_id))
    assert done.request.status == pb.MODEL_REQUEST_STATUS_APPROVED
    assert done.request.decided_by == "sam"
    v = done.version
    assert (v.model, v.version) == ("claude-sonnet", before.version.version + 1)
    assert done.request.new_version == v.version
    # Everything else about the employee is unchanged.
    assert v.role == before.version.role
    assert v.instructions == before.version.instructions
    assert list(v.tool_grants) == list(before.version.tool_grants)
    chart = await stub.GetOrgChart(pb.GetOrgChartRequest(tenant=person(t)))
    assert next(e for e in chart.employees if e.employee_id == "ivy").model == "claude-sonnet"
    assert {"employee.model_requested", "employee.model_decided"} <= set(
        await events(workforce_db, "ivy")
    )


async def test_nobody_approves_their_own_or_someone_elses_request(stub: Stub) -> None:
    t = await company(stub)
    r = (await stub.RequestModelChange(ask(t, "ivy"))).request
    for who in ["ivy", "olu", "cora"]:  # cora is not the approver of a sales request either
        call = stub.DecideModelRequest(decide(employee(t, who), r.request_id))
        assert await code(call) == grpc.StatusCode.PERMISSION_DENIED
    done = await stub.DecideModelRequest(decide(person(t), r.request_id, approved=False))
    assert done.request.status == pb.MODEL_REQUEST_STATUS_REJECTED
    assert not done.HasField("version")
    again = stub.DecideModelRequest(decide(employee(t, "sam"), r.request_id))
    assert await code(again) == grpc.StatusCode.FAILED_PRECONDITION
    v = await stub.GetVersion(pb.GetVersionRequest(tenant=person(t), employee_id="ivy"))
    assert v.version.model == "claude-haiku"


async def test_approvers_follow_the_chart(stub: Stub) -> None:
    t = await company(stub)
    assert (await stub.RequestModelChange(ask(t, "sam"))).request.approver_id == "cora"
    assert (await stub.RequestModelChange(ask(t, "olu"))).request.approver_id == "cora"
    assert (await stub.RequestModelChange(ask(t, "cora"))).request.approver_id == ""
    mine = await stub.ListModelRequests(
        pb.ListModelRequestsRequest(tenant=person(t), approver_id="person")
    )
    assert [x.employee_id for x in mine.requests] == ["cora"]


async def test_one_open_request_and_retries_return_the_same_one(stub: Stub) -> None:
    t = await company(stub)
    first = await stub.RequestModelChange(ask(t, "ivy", k="k1"))
    again = await stub.RequestModelChange(ask(t, "ivy", k="k1"))
    assert first.request.request_id == again.request.request_id
    other = stub.RequestModelChange(ask(t, "ivy", model="local-mock"))
    assert await code(other) == grpc.StatusCode.FAILED_PRECONDITION


async def test_bad_requests_are_refused(stub: Stub) -> None:
    t = await company(stub)
    unknown = stub.RequestModelChange(ask(t, "ivy", model="gpt-9"))
    assert await code(unknown) == grpc.StatusCode.INVALID_ARGUMENT
    same = stub.RequestModelChange(ask(t, "ivy", model="claude-haiku"))
    assert await code(same) == grpc.StatusCode.INVALID_ARGUMENT
    for_someone_else = pb.RequestModelChangeRequest(
        tenant=employee(t, "sam"),
        idempotency_key=key(),
        employee_id="ivy",
        model="claude-sonnet",
        reason="She needs it.",
    )
    call = stub.RequestModelChange(for_someone_else)
    assert await code(call) == grpc.StatusCode.PERMISSION_DENIED
    by_person = pb.RequestModelChangeRequest(
        tenant=person(t),
        idempotency_key=key(),
        employee_id="ivy",
        model="claude-sonnet",
        reason="x",
    )
    assert await code(stub.RequestModelChange(by_person)) == grpc.StatusCode.PERMISSION_DENIED
    missing = stub.DecideModelRequest(decide(person(t), str(uuid.uuid4())))
    assert await code(missing) == grpc.StatusCode.NOT_FOUND
    bad_id = stub.DecideModelRequest(decide(person(t), "nope"))
    assert await code(bad_id) == grpc.StatusCode.INVALID_ARGUMENT


async def test_other_tenants_see_nothing(stub: Stub) -> None:
    t, other = await company(stub), await company(stub)
    r = (await stub.RequestModelChange(ask(t, "ivy"))).request
    theirs = await stub.ListModelRequests(pb.ListModelRequestsRequest(tenant=person(other)))
    assert list(theirs.requests) == []
    call = stub.DecideModelRequest(decide(person(other), r.request_id))
    assert await code(call) == grpc.StatusCode.NOT_FOUND
