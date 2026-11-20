"""Offboarding and deleting over real gRPC (just up)."""

import uuid

import grpc
import pytest

from wfk.workforce_service.v1 import workforce_pb2 as pb
from wfk_platform.db import Database

from .test_hiring_api import employee, hire, key, person
from .test_workforce_api import Stub, code
from .test_workforce_api import stub as stub  # the fixture

pytestmark = pytest.mark.integration


async def company(s: Stub) -> str:
    """cora (co-CEO); sam heads sales; lee under sam; ivy and max under lee; olu under cora."""
    t = str(uuid.uuid4())
    await s.CreateDepartment(
        pb.CreateDepartmentRequest(tenant=person(t), department_id="sales", name="Sales")
    )
    for h in [
        hire("cora", is_co_ceo=True),
        hire("sam", department_id="sales", manager_id="cora", department_head=True),
        hire("lee", department_id="sales", manager_id="sam"),
        hire("ivy", department_id="sales", manager_id="lee"),
        hire("max", department_id="sales", manager_id="lee"),
        hire("olu", manager_id="cora"),
    ]:
        await s.HireEmployee(
            pb.HireEmployeeRequest(tenant=person(t), idempotency_key=key(), hire=h)
        )
    return t


async def outbox(db: Database, subject: str, type_: str) -> list[dict[str, object]]:
    async with db.tx() as conn:
        cur = await conn.execute(
            "SELECT data FROM outbox WHERE subject = %s AND type = %s ORDER BY seq",
            (subject, type_),
        )
        return [r["data"] for r in await cur.fetchall()]


def offboard(t: str, eid: str, reason: str = "Moving on") -> pb.OffboardEmployeeRequest:
    return pb.OffboardEmployeeRequest(tenant=person(t), employee_id=eid, reason=reason)


async def test_offboarding_moves_the_team_and_names_who_to_tell(
    stub: Stub, workforce_db: Database
) -> None:
    t = await company(stub)
    got = await stub.OffboardEmployee(offboard(t, "lee"))
    assert got.employee.status == pb.EMPLOYEE_STATUS_OFFBOARDED
    assert got.employee.offboard_reason == "Moving on" and got.employee.HasField("offboarded_at")
    assert list(got.reports_moved) == ["ivy", "max"]
    assert list(got.informed) == ["ivy", "max", "sam"]

    chart = await stub.GetOrgChart(pb.GetOrgChartRequest(tenant=person(t)))
    people = {e.employee_id: e for e in chart.employees}
    assert "lee" not in people, "offboarded people leave the chart"
    assert people["ivy"].manager_id == people["max"].manager_id == "sam"
    listed = await stub.ListEmployees(pb.ListEmployeesRequest(tenant=person(t)))
    assert "lee" in {e.employee_id for e in listed.employees}, "but stay in the list until deleted"

    (event,) = await outbox(workforce_db, "lee", "employee.offboarded")
    assert event["inform"] == ["ivy", "max", "sam"] and event["reason"] == "Moving on"

    again = await stub.OffboardEmployee(offboard(t, "lee"))
    assert list(again.informed) == [], "a repeat informs nobody again"
    assert len(await outbox(workforce_db, "lee", "employee.offboarded")) == 1


async def test_an_offboarded_employee_cannot_come_back_or_lead(stub: Stub) -> None:
    t = await company(stub)
    await stub.OffboardEmployee(offboard(t, "lee"))
    resume = pb.ResumeEmployeeRequest(tenant=person(t), employee_id="lee")
    assert await code(stub.ResumeEmployee(resume)) == grpc.StatusCode.FAILED_PRECONDITION
    under_lee = pb.PlaceEmployeeRequest(tenant=person(t), employee_id="olu", manager_id="lee")
    assert await code(stub.PlaceEmployee(under_lee)) == grpc.StatusCode.INVALID_ARGUMENT
    v = await stub.GetVersion(pb.GetVersionRequest(tenant=person(t), employee_id="lee"))
    assert v.status == pb.EMPLOYEE_STATUS_OFFBOARDED


async def test_offboarding_a_head_or_the_co_ceo(stub: Stub) -> None:
    t = await company(stub)
    await stub.OffboardEmployee(offboard(t, "sam"))
    depts = await stub.ListDepartments(pb.ListDepartmentsRequest(tenant=person(t)))
    assert depts.departments[0].head_employee_id == ""
    gone = await stub.OffboardEmployee(offboard(t, "cora"))
    assert not gone.employee.is_co_ceo
    # A new co-CEO can be named; the old one's reports moved to the person, and are adopted.
    await stub.HireEmployee(
        pb.HireEmployeeRequest(
            tenant=person(t), idempotency_key=key(), hire=hire("nia", is_co_ceo=True)
        )
    )
    chart = await stub.GetOrgChart(pb.GetOrgChartRequest(tenant=person(t)))
    managers = {e.employee_id: e.manager_id for e in chart.employees}
    assert managers["olu"] == managers["lee"] == "nia"


async def test_model_requests_follow_the_leaver(stub: Stub) -> None:
    t = await company(stub)
    mine = await stub.RequestModelChange(
        pb.RequestModelChangeRequest(
            tenant=employee(t, "max"), idempotency_key=key(), employee_id="max",
            model="claude-sonnet", reason="Harder deals.",
        )
    )  # fmt: skip
    assert mine.request.approver_id == "sam"
    asked = await stub.RequestModelChange(
        pb.RequestModelChangeRequest(
            tenant=employee(t, "sam"), idempotency_key=key(), employee_id="sam",
            model="claude-sonnet", reason="Planning.",
        )
    )  # fmt: skip
    await stub.OffboardEmployee(offboard(t, "sam"))
    reqs = await stub.ListModelRequests(pb.ListModelRequestsRequest(tenant=person(t)))
    by_id = {r.request_id: r for r in reqs.requests}
    assert by_id[mine.request.request_id].approver_id == "cora", "the next approver decides"
    assert by_id[asked.request.request_id].status == pb.MODEL_REQUEST_STATUS_REJECTED


async def test_delete_only_after_offboarding_and_only_by_a_person(
    stub: Stub, workforce_db: Database
) -> None:
    t = await company(stub)
    early = pb.DeleteEmployeeRequest(tenant=person(t), employee_id="ivy")
    assert await code(stub.DeleteEmployee(early)) == grpc.StatusCode.FAILED_PRECONDITION
    by_ceo = pb.OffboardEmployeeRequest(tenant=employee(t, "cora"), employee_id="ivy")
    assert await code(stub.OffboardEmployee(by_ceo)) == grpc.StatusCode.PERMISSION_DENIED

    await stub.OffboardEmployee(offboard(t, "ivy"))
    as_ceo = pb.DeleteEmployeeRequest(tenant=employee(t, "cora"), employee_id="ivy")
    assert await code(stub.DeleteEmployee(as_ceo)) == grpc.StatusCode.PERMISSION_DENIED
    await stub.DeleteEmployee(pb.DeleteEmployeeRequest(tenant=person(t), employee_id="ivy"))
    gone = pb.GetEmployeeRequest(tenant=person(t), employee_id="ivy")
    assert await code(stub.GetEmployee(gone)) == grpc.StatusCode.NOT_FOUND
    (event,) = await outbox(workforce_db, "ivy", "employee.deleted")
    assert event["name"] == "Ivy"
    missing = pb.DeleteEmployeeRequest(tenant=person(t), employee_id="ivy")
    assert await code(stub.DeleteEmployee(missing)) == grpc.StatusCode.NOT_FOUND

    # Versions are still immutable for everyone else.
    async with workforce_db.tx() as conn:
        with pytest.raises(Exception, match="immutable"):
            await conn.execute("DELETE FROM employee_versions WHERE employee_id = 'max'")
