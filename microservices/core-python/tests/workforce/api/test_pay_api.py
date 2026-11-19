"""Salaries and models in the org chart, over real gRPC (just up)."""

import grpc
import pytest

from wfk.workforce_service.v1 import workforce_pb2 as pb
from wfk_platform.db import Database

from .test_hiring_api import company, employee, hire, key, person
from .test_workforce_api import Stub, code, events
from .test_workforce_api import stub as stub  # the fixture

pytestmark = pytest.mark.integration


async def test_a_hire_with_a_salary_shows_it_weekly_with_the_model(stub: Stub) -> None:
    t = await company(stub)
    got = await stub.HireEmployee(
        pb.HireEmployeeRequest(
            tenant=person(t),
            idempotency_key=key(),
            hire=hire(
                "ivy", department_id="sales", manager_id="co-ceo", model="claude-haiku",
                salary_usd="12.50", salary_period="hour",
            ),
        )
    )  # fmt: skip
    assert (got.employee.salary_usd, got.employee.salary_period) == ("12.50", "hour")
    assert got.employee.weekly_salary_usd == "500.00"
    assert got.employee.model == "claude-haiku"
    chart = await stub.GetOrgChart(pb.GetOrgChartRequest(tenant=person(t)))
    ivy = next(e for e in chart.employees if e.employee_id == "ivy")
    assert (ivy.weekly_salary_usd, ivy.model) == ("500.00", "claude-haiku")
    ceo = next(e for e in chart.employees if e.employee_id == "co-ceo")
    assert (ceo.salary_usd, ceo.weekly_salary_usd, ceo.model) == ("", "", "local-mock")


async def test_only_a_person_sets_a_salary_and_it_can_be_cleared(
    stub: Stub, workforce_db: Database
) -> None:
    t = await company(stub)
    req = pb.SetSalaryRequest(
        tenant=person(t), employee_id="co-ceo", salary_usd="260000", period="year"
    )
    got = await stub.SetSalary(req)
    assert got.employee.weekly_salary_usd == "5000.00"
    assert got.employee.model == "local-mock"

    as_ceo = pb.SetSalaryRequest(
        tenant=employee(t), employee_id="co-ceo", salary_usd="999999", period="year"
    )
    assert await code(stub.SetSalary(as_ceo)) == grpc.StatusCode.PERMISSION_DENIED

    cleared = await stub.SetSalary(pb.SetSalaryRequest(tenant=person(t), employee_id="co-ceo"))
    assert (cleared.employee.salary_usd, cleared.employee.salary_period) == ("", "")
    assert (await events(workforce_db, "co-ceo")).count("employee.salary_set") == 2


@pytest.mark.parametrize(
    ("amount", "period"),
    [("0", "hour"), ("abc", "hour"), ("10", "month"), ("10", ""), ("", "hour")],
)
async def test_bad_salaries_are_invalid(stub: Stub, amount: str, period: str) -> None:
    t = await company(stub)
    req = pb.SetSalaryRequest(
        tenant=person(t), employee_id="co-ceo", salary_usd=amount, period=period
    )
    assert await code(stub.SetSalary(req)) == grpc.StatusCode.INVALID_ARGUMENT


async def test_salary_for_a_missing_employee_or_another_tenant(stub: Stub) -> None:
    t, other = await company(stub), await company(stub)
    await stub.SetSalary(
        pb.SetSalaryRequest(tenant=person(t), employee_id="co-ceo", salary_usd="10", period="hour")
    )
    req = pb.SetSalaryRequest(tenant=person(t), employee_id="nobody", salary_usd="1", period="hour")
    assert await code(stub.SetSalary(req)) == grpc.StatusCode.NOT_FOUND
    theirs = await stub.GetEmployee(
        pb.GetEmployeeRequest(tenant=person(other), employee_id="co-ceo")
    )
    assert theirs.employee.salary_usd == ""


async def test_a_requested_hire_keeps_its_salary(stub: Stub) -> None:
    t = await company(stub)
    req = await stub.RequestHire(
        pb.RequestHireRequest(
            tenant=employee(t), idempotency_key=key(), reason="More demos",
            hire=hire("sam", salary_usd="52000", salary_period="year"),
        )
    )  # fmt: skip
    assert req.request.hire.salary_usd == "52000.00"
    decided = await stub.DecideHireRequest(
        pb.DecideHireRequestRequest(
            tenant=person(t), request_id=req.request.request_id, approved=True
        )
    )
    assert decided.employee.weekly_salary_usd == "1000.00"
