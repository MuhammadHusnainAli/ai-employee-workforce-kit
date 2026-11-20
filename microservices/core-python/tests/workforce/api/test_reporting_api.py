"""Everyone but the co-CEO reports to someone; time zones. Over real gRPC (just up)."""

import uuid

import grpc
import pytest

from wfk.workforce_service.v1 import workforce_pb2 as pb
from wfk_platform.db import Database

from core_python.workforce.domain.org import Member, manager_for

from .test_hiring_api import employee, hire, key, person
from .test_workforce_api import Stub, code, events
from .test_workforce_api import stub as stub  # the fixture

pytestmark = pytest.mark.integration


def test_no_manager_means_the_co_ceo() -> None:
    people = {
        "cora": Member(employee_id="cora", name="Cora", is_co_ceo=True),
        "ana": Member(employee_id="ana", name="Ana"),
    }
    assert manager_for(people, "ana", None, is_co_ceo=False) == "cora"
    assert manager_for(people, "ana", "sam", is_co_ceo=False) == "sam"
    assert manager_for(people, "cora", None, is_co_ceo=True) is None
    assert manager_for({"ana": people["ana"]}, "ana", None, is_co_ceo=False) is None


async def chart(s: Stub, t: str) -> dict[str, pb.Employee]:
    got = await s.GetOrgChart(pb.GetOrgChartRequest(tenant=person(t)))
    return {e.employee_id: e for e in got.employees}


async def test_people_without_a_manager_report_to_the_co_ceo(
    stub: Stub, workforce_db: Database
) -> None:
    t = str(uuid.uuid4())
    # Before there is a co-CEO, people report to the person.
    await stub.CreateEmployee(
        pb.CreateEmployeeRequest(tenant=person(t), employee_id="ana", name="Ana")
    )
    await stub.HireEmployee(
        pb.HireEmployeeRequest(tenant=person(t), idempotency_key=key(), hire=hire("live"))
    )
    assert {e.manager_id for e in (await chart(stub, t)).values()} == {""}

    # Naming the co-CEO moves them under it.
    await stub.HireEmployee(
        pb.HireEmployeeRequest(
            tenant=person(t), idempotency_key=key(), hire=hire("cora", is_co_ceo=True)
        )
    )
    c = await chart(stub, t)
    assert (c["ana"].manager_id, c["live"].manager_id, c["cora"].manager_id) == ("cora", "cora", "")
    assert "employee.placed" in await events(workforce_db, "ana")

    # From then on, no manager means the co-CEO: on create, on hire and on placing.
    made = await stub.CreateEmployee(
        pb.CreateEmployeeRequest(tenant=person(t), employee_id="mo", name="Mo")
    )
    assert made.employee.manager_id == "cora"
    hired = await stub.HireEmployee(
        pb.HireEmployeeRequest(tenant=person(t), idempotency_key=key(), hire=hire("sam"))
    )
    assert hired.employee.manager_id == "cora"
    placed = await stub.PlaceEmployee(
        pb.PlaceEmployeeRequest(tenant=person(t), employee_id="sam", title="Lead")
    )
    assert placed.employee.manager_id == "cora"
    under_sam = await stub.PlaceEmployee(
        pb.PlaceEmployeeRequest(tenant=person(t), employee_id="mo", manager_id="sam")
    )
    assert under_sam.employee.manager_id == "sam"


async def test_time_zones(stub: Stub) -> None:
    t = str(uuid.uuid4())
    got = await stub.HireEmployee(
        pb.HireEmployeeRequest(
            tenant=person(t), idempotency_key=key(), hire=hire("cora", is_co_ceo=True)
        )
    )
    assert got.employee.time_zone == "UTC"
    set_ = await stub.SetTimeZone(
        pb.SetTimeZoneRequest(tenant=person(t), employee_id="cora", time_zone="Asia/Karachi")
    )
    assert set_.employee.time_zone == "Asia/Karachi"
    assert (await chart(stub, t))["cora"].time_zone == "Asia/Karachi"
    bad = pb.SetTimeZoneRequest(tenant=person(t), employee_id="cora", time_zone="Mars/Olympus")
    assert await code(stub.SetTimeZone(bad)) == grpc.StatusCode.INVALID_ARGUMENT
    by_ceo = pb.SetTimeZoneRequest(tenant=employee(t, "cora"), employee_id="cora", time_zone="UTC")
    assert await code(stub.SetTimeZone(by_ceo)) == grpc.StatusCode.PERMISSION_DENIED
    missing = pb.SetTimeZoneRequest(tenant=person(t), employee_id="nobody", time_zone="UTC")
    assert await code(stub.SetTimeZone(missing)) == grpc.StatusCode.NOT_FOUND
