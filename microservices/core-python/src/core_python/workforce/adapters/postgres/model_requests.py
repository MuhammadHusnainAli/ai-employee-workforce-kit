"""Model requests in workforce_db. A request, its decision, the version an approval publishes and
their events all commit together, so an approved request always has its version."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from psycopg import errors
from psycopg.rows import DictRow

from wfk_platform.db import Conn, Database
from wfk_platform.outbox import enqueue, new_event

from core_python.workforce.adapters.postgres.employees import (
    Conflict,
    Employees,
    NotFound,
    Precondition,
    insert_version,
)
from core_python.workforce.adapters.postgres.org import lock_org, members
from core_python.workforce.domain.employees import Limits, ToolGrant, VersionSpec
from core_python.workforce.domain.model_requests import (
    approver_for,
    check_request,
    decide_refusal,
)


class NotAllowed(Exception):
    """The caller may not decide this request."""


async def _active_version(conn: Conn, employee_id: str) -> DictRow:
    employee = await Employees._employee(conn, employee_id)
    cur = await conn.execute(
        "SELECT * FROM employee_versions WHERE employee_id = %s AND version = %s",
        (employee_id, employee["active_version"]),
    )
    row = await cur.fetchone()
    if row is None:
        raise Precondition(f"{employee_id!r} has no published version yet")
    return row


def _with_model(version: DictRow, model: str) -> VersionSpec:
    """The same version with another model: role, instructions, tools and limits unchanged."""
    return VersionSpec(
        role=version["role"],
        instructions=version["instructions"],
        model=model,
        tool_grants=[ToolGrant.model_validate(g) for g in version["tool_grants"]],
        auto_approve=list(version["auto_approve"]),
        limits=Limits.model_validate(version["limits"]),
    )


class ModelRequests:
    def __init__(
        self,
        db: Database,
        source: str,
        allowed: tuple[str, ...] | Callable[[], Awaitable[tuple[str, ...]]],
    ) -> None:
        self.db = db
        self.source = source
        #: The models one may ask for: a fixed list, or the model catalog asked each time.
        self.allowed = allowed

    async def _allowed(self) -> tuple[str, ...]:
        return self.allowed if isinstance(self.allowed, tuple) else await self.allowed()

    async def _event(self, conn: Conn, tenant: str, type: str, data: dict[str, Any]) -> None:
        await enqueue(conn, new_event(type, self.source, tenant, data, subject=data["employee_id"]))

    async def request(
        self, tenant: str, key: str, employee_id: str, to_model: str, reason: str
    ) -> DictRow:
        """Ask for `to_model`. The same key returns the same request."""
        allowed = await self._allowed()
        try:
            async with self.db.tenant_tx(tenant) as conn:
                cur = await conn.execute(
                    "SELECT * FROM model_requests WHERE idempotency_key = %s", (key,)
                )
                seen = await cur.fetchone()
                if seen is not None:
                    if (seen["employee_id"], seen["to_model"]) != (employee_id, to_model):
                        raise Conflict("idempotency key already used for another model request")
                    return seen
                await lock_org(conn, tenant)
                current = await _active_version(conn, employee_id)
                check_request(current["model"], to_model, reason, allowed)
                cur = await conn.execute("SELECT department_id, head_employee_id FROM departments")
                heads = {r["department_id"]: r["head_employee_id"] for r in await cur.fetchall()}
                approver = approver_for(await members(conn), heads, employee_id)
                cur = await conn.execute(
                    "INSERT INTO model_requests (tenant_id, request_id, employee_id, from_model,"
                    " to_model, reason, approver_id, idempotency_key)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
                    (
                        tenant, uuid.uuid4(), employee_id, current["model"], to_model,
                        reason.strip(), approver, key,
                    ),
                )  # fmt: skip
                row = await cur.fetchone()
                assert row is not None
                await self._event(
                    conn,
                    tenant,
                    "employee.model_requested",
                    {
                        "request_id": str(row["request_id"]),
                        "employee_id": employee_id,
                        "from_model": current["model"],
                        "to_model": to_model,
                        "approver_id": approver,
                    },
                )
                return row
        except errors.UniqueViolation:
            raise Precondition(
                f"{employee_id} already has a model request waiting for a decision"
            ) from None

    async def list(
        self,
        tenant: str,
        *,
        status: str | None = None,
        approver: str | None = None,
        employee_id: str | None = None,
    ) -> list[DictRow]:
        """Newest first. `approver` is an employee id, or "person" for the person's own."""
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "SELECT * FROM model_requests WHERE (%(s)s::text IS NULL OR status = %(s)s)"
                " AND (%(e)s::text IS NULL OR employee_id = %(e)s)"
                " AND (%(a)s::text IS NULL OR (%(a)s = 'person' AND approver_id IS NULL)"
                "      OR approver_id = %(a)s)"
                " ORDER BY created_at DESC LIMIT 200",
                {"s": status, "e": employee_id, "a": approver},
            )
            return list(await cur.fetchall())

    async def decide(
        self,
        tenant: str,
        request_id: str,
        approved: bool,
        note: str,
        *,
        by: str,
        by_person: bool,
    ) -> tuple[DictRow, DictRow | None]:
        """Approve (publish the new version) or reject. Returns (request, new version or None)."""
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "SELECT * FROM model_requests WHERE request_id = %s FOR UPDATE", (request_id,)
            )
            req = await cur.fetchone()
            if req is None:
                raise NotFound(f"no model request {request_id}")
            why = decide_refusal(req["approver_id"], by_person=by_person, by_id=by)
            if why is not None:
                raise NotAllowed(why)
            if req["status"] != "pending":
                raise Precondition(f"the model request is already {req['status']}")
            version = None
            if approved:
                current = await _active_version(conn, req["employee_id"])
                if current["model"] == req["to_model"]:
                    raise Precondition(
                        f"{req['employee_id']} already thinks with {req['to_model']}"
                    )
                version = await insert_version(
                    conn,
                    self.source,
                    tenant,
                    req["employee_id"],
                    f"model-request:{request_id}",
                    _with_model(current, req["to_model"]),
                    by=by,
                )
            cur = await conn.execute(
                "UPDATE model_requests SET status = %s, decided_by = %s, decision_note = %s,"
                " new_version = %s, decided_at = now() WHERE request_id = %s RETURNING *",
                (
                    "approved" if approved else "rejected", by, note,
                    version["version"] if version else None, request_id,
                ),
            )  # fmt: skip
            row = await cur.fetchone()
            assert row is not None
            await self._event(
                conn,
                tenant,
                "employee.model_decided",
                {
                    "request_id": request_id,
                    "employee_id": req["employee_id"],
                    "to_model": req["to_model"],
                    "approved": approved,
                    "by": by,
                    "version": version["version"] if version else None,
                },
            )
            return row, version
