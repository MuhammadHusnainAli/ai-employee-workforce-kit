"""GetEmployeeUsage over real gRPC, against a migrated run_db (just up)."""

import uuid
from datetime import UTC, datetime, timedelta

import grpc
import pytest
from google.protobuf.timestamp_pb2 import Timestamp

from wfk.agent_runtime.v1 import runs_pb2, runs_pb2_grpc
from wfk_platform.db import Database

from core_python.agent_runtime.adapters.ledger import Ledger
from core_python.agent_runtime.workflows.types import LedgerEntry, StartRecord

from ..conftest import OTHER_TENANT, TENANT
from .test_runs_api import code_of, tenant
from .test_runs_api import stub as stub  # the fixture

pytestmark = pytest.mark.integration


async def run(
    db: Database, employee: str, *, status: str = "completed", mode: str = "live",
    cost: float = 0.25, t: str = TENANT,
) -> str:  # fmt: skip
    ledger = Ledger(db, "//cell-local/agent-runtime")
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    await ledger.start(
        StartRecord(run_id=run_id, tenant_id=t, employee_id=employee, task="x", mode=mode)  # type: ignore[arg-type]
    )
    await ledger.record(
        LedgerEntry(
            run_id=run_id, tenant_id=t, employee_id=employee, seq=0, kind="final",
            decision={"kind": "final"}, results=[], model="fake-1", prompt_hash="a" * 64,
            input_tokens=100, output_tokens=20, cost_usd=cost, step=1, status=status,
            stop_reason="final", output="Done.", total_input_tokens=100,
            total_output_tokens=20, total_cost_usd=cost,
        )
    )  # fmt: skip
    return run_id


def ts(d: datetime) -> Timestamp:
    out = Timestamp()
    out.FromDatetime(d)
    return out


def window(employee: str, t: str = TENANT, *, days: int = 7) -> runs_pb2.GetEmployeeUsageRequest:
    now = datetime.now(UTC)
    return runs_pb2.GetEmployeeUsageRequest(
        tenant=tenant(t),
        employee_id=employee,
        since=ts(now - timedelta(days=days)),
        until=ts(now + timedelta(minutes=1)),
    )


async def test_usage_sums_live_runs_only(
    stub: runs_pb2_grpc.RunServiceStub, run_db: Database
) -> None:
    who = f"ivy-{uuid.uuid4().hex[:6]}"
    await run(run_db, who, cost=0.25)
    await run(run_db, who, cost=0.50, status="failed")
    await run(run_db, who, cost=9.0, mode="eval")  # practice: never counts
    await run(run_db, "someone-else", cost=9.0)
    got = await stub.GetEmployeeUsage(window(who))
    assert (got.runs, got.completed, got.failed) == (2, 1, 1)
    assert (got.input_tokens, got.output_tokens) == (200, 40)
    assert float(got.cost_usd) == pytest.approx(0.75)
    assert got.run_seconds >= 0


async def test_runs_outside_the_window_and_other_tenants_are_not_counted(
    stub: runs_pb2_grpc.RunServiceStub, run_db: Database
) -> None:
    who = f"sam-{uuid.uuid4().hex[:6]}"
    old = await run(run_db, who)
    async with run_db.tx() as conn:
        await conn.execute(
            "UPDATE runs SET created_at = now() - interval '30 days' WHERE run_id = %s", (old,)
        )
    await run(run_db, who, t=OTHER_TENANT)
    got = await stub.GetEmployeeUsage(window(who))
    assert (got.runs, got.cost_usd) == (0, "0")


async def test_bad_windows_are_refused(stub: runs_pb2_grpc.RunServiceStub) -> None:
    no_window = runs_pb2.GetEmployeeUsageRequest(tenant=tenant(), employee_id="ivy")
    assert await code_of(stub.GetEmployeeUsage(no_window)) == grpc.StatusCode.INVALID_ARGUMENT
    backwards = window("ivy")
    backwards.since.CopyFrom(backwards.until)
    assert await code_of(stub.GetEmployeeUsage(backwards)) == grpc.StatusCode.INVALID_ARGUMENT
    nobody = window("")
    assert await code_of(stub.GetEmployeeUsage(nobody)) == grpc.StatusCode.INVALID_ARGUMENT
