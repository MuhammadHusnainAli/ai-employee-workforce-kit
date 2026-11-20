"""Employees and versions in workforce_db. Every change and its event commit together."""

from __future__ import annotations

from typing import Any

from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from wfk_platform.db import Conn, Database
from wfk_platform.outbox import enqueue, new_event

from core_python.workforce.domain.employees import VersionSpec
from core_python.workforce.domain.pay import Salary

SELECT = "SELECT * FROM employees WHERE employee_id = %s"
SELECT_FOR_UPDATE = "SELECT * FROM employees WHERE employee_id = %s FOR UPDATE"


#: Employees with their active version's model, for the org chart and anyone who reads it.
WITH_MODEL = (
    "SELECT e.*, v.model FROM employees e LEFT JOIN employee_versions v"
    " ON v.employee_id = e.employee_id AND v.version = e.active_version"
)


async def with_model(conn: Conn, row: DictRow) -> DictRow:
    """The row with its active version's model added."""
    cur = await conn.execute(
        "SELECT model FROM employee_versions WHERE employee_id = %s AND version = %s",
        (row["employee_id"], row["active_version"]),
    )
    got = await cur.fetchone()
    return {**row, "model": got["model"] if got else ""}  # type: ignore[return-value]


class NotFound(LookupError):
    pass


class Conflict(Exception):
    pass


class Precondition(Exception):
    pass


async def insert_version(
    conn: Conn, source: str, tenant: str, employee_id: str, key: str, spec: VersionSpec, *, by: str
) -> DictRow:
    """Store the next version of an employee and activate it, inside an open transaction."""
    await Employees._employee(conn, employee_id, lock=True)  # one publisher at a time
    cur = await conn.execute(
        "SELECT coalesce(max(version), 0) + 1 AS v FROM employee_versions WHERE employee_id = %s",
        (employee_id,),
    )
    version = (await cur.fetchone() or {"v": 1})["v"]
    cur = await conn.execute(
        "INSERT INTO employee_versions (tenant_id, employee_id, version, role,"
        " instructions, model, tool_grants, auto_approve, limits, idempotency_key,"
        " created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *",
        (
            tenant, employee_id, version, spec.role, spec.instructions, spec.model,
            Jsonb([g.model_dump() for g in spec.tool_grants]), spec.auto_approve,
            Jsonb(spec.limits.model_dump(mode="json")), key, by,
        ),
    )  # fmt: skip
    row = await cur.fetchone()
    assert row is not None
    await conn.execute(
        "UPDATE employees SET active_version = %s, updated_at = now() WHERE employee_id = %s",
        (version, employee_id),
    )
    data = {"employee_id": employee_id, "version": version, "by": by}
    await enqueue(
        conn, new_event("employee.version_published", source, tenant, data, subject=employee_id)
    )
    return row


async def set_salary(
    conn: Conn, source: str, tenant: str, employee_id: str, salary: Salary | None, *, by: str
) -> DictRow:
    """Set or clear a salary inside an open transaction (hiring reuses it)."""
    await Employees._employee(conn, employee_id, lock=True)
    cur = await conn.execute(
        "UPDATE employees SET salary_usd = %s, salary_period = %s, updated_at = now()"
        " WHERE employee_id = %s RETURNING *",
        (
            salary.amount_usd if salary else None,
            salary.period if salary else None,
            employee_id,
        ),
    )
    row = await cur.fetchone()
    assert row is not None
    data = {
        "employee_id": employee_id,
        "salary_usd": str(salary.amount_usd) if salary else None,
        "salary_period": salary.period if salary else None,
        "by": by,
    }
    await enqueue(conn, new_event("employee.salary_set", source, tenant, data, subject=employee_id))
    return row


class Employees:
    def __init__(self, db: Database, source: str) -> None:
        self.db = db
        self.source = source

    async def _event(self, conn: Conn, tenant: str, type: str, data: dict[str, Any]) -> None:
        await enqueue(conn, new_event(type, self.source, tenant, data, subject=data["employee_id"]))

    @staticmethod
    async def _employee(conn: Conn, employee_id: str, *, lock: bool = False) -> DictRow:
        sql = SELECT_FOR_UPDATE if lock else SELECT
        row = await (await conn.execute(sql, (employee_id,))).fetchone()
        if row is None:
            raise NotFound(f"no employee {employee_id!r}")
        return row

    async def create(self, tenant: str, employee_id: str, name: str, *, by: str) -> DictRow:
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "INSERT INTO employees (tenant_id, employee_id, name, created_by)"
                " VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING *",
                (tenant, employee_id, name, by),
            )
            row = await cur.fetchone()
            if row is None:  # it exists: the same create again is fine, a different one is not
                existing = await self._employee(conn, employee_id)
                if existing["name"] != name:
                    raise Conflict(f"employee {employee_id!r} exists with another name")
                return existing
            await self._event(conn, tenant, "employee.created", {"employee_id": employee_id})
            from core_python.workforce.adapters.postgres.org import under_co_ceo

            await under_co_ceo(conn, self.source, tenant, employee_id)
            return await self._employee(conn, employee_id)

    async def get(self, tenant: str, employee_id: str) -> DictRow:
        async with self.db.tenant_tx(tenant) as conn:
            return await with_model(conn, await self._employee(conn, employee_id))

    async def list(self, tenant: str) -> list[DictRow]:
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(WITH_MODEL + " ORDER BY e.employee_id")
            return list(await cur.fetchall())

    async def publish(
        self, tenant: str, employee_id: str, key: str, spec: VersionSpec, *, by: str
    ) -> DictRow:
        """Store a new version and activate it. The same key returns the same version."""
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "SELECT * FROM employee_versions WHERE idempotency_key = %s", (key,)
            )
            seen = await cur.fetchone()
            if seen is not None:
                if seen["employee_id"] != employee_id:
                    raise Conflict("idempotency key already used for another employee")
                return seen
            return await insert_version(conn, self.source, tenant, employee_id, key, spec, by=by)

    async def set_active(self, tenant: str, employee_id: str, version: int) -> DictRow:
        async with self.db.tenant_tx(tenant) as conn:
            await self._employee(conn, employee_id, lock=True)
            cur = await conn.execute(
                "SELECT 1 FROM employee_versions WHERE employee_id = %s AND version = %s",
                (employee_id, version),
            )
            if await cur.fetchone() is None:
                raise NotFound(f"{employee_id!r} has no version {version}")
            cur = await conn.execute(
                "UPDATE employees SET active_version = %s, updated_at = now()"
                " WHERE employee_id = %s RETURNING *",
                (version, employee_id),
            )
            row = await cur.fetchone()
            assert row is not None
            await self._event(
                conn, tenant, "employee.version_activated",
                {"employee_id": employee_id, "version": version},
            )  # fmt: skip
            return row

    async def version(self, tenant: str, employee_id: str, version: int = 0) -> tuple[DictRow, str]:
        """(version row, employee status). Version 0 means the active one."""
        async with self.db.tenant_tx(tenant) as conn:
            employee = await self._employee(conn, employee_id)
            want = version or employee["active_version"]
            if not want:
                raise NotFound(f"{employee_id!r} has no published version")
            cur = await conn.execute(
                "SELECT * FROM employee_versions WHERE employee_id = %s AND version = %s",
                (employee_id, want),
            )
            row = await cur.fetchone()
            if row is None:
                raise NotFound(f"{employee_id!r} has no version {want}")
            return row, employee["status"]

    async def set_salary(
        self, tenant: str, employee_id: str, salary: Salary | None, *, by: str
    ) -> DictRow:
        async with self.db.tenant_tx(tenant) as conn:
            row = await set_salary(conn, self.source, tenant, employee_id, salary, by=by)
            return await with_model(conn, row)

    async def set_time_zone(self, tenant: str, employee_id: str, time_zone: str) -> DictRow:
        async with self.db.tenant_tx(tenant) as conn:
            await self._employee(conn, employee_id, lock=True)
            cur = await conn.execute(
                "UPDATE employees SET time_zone = %s, updated_at = now()"
                " WHERE employee_id = %s RETURNING *",
                (time_zone, employee_id),
            )
            row = await cur.fetchone()
            assert row is not None
            await self._event(
                conn, tenant, "employee.time_zone_set",
                {"employee_id": employee_id, "time_zone": time_zone},
            )  # fmt: skip
            return await with_model(conn, row)

    async def set_status(self, tenant: str, employee_id: str, status: str) -> DictRow:
        async with self.db.tenant_tx(tenant) as conn:
            current = await self._employee(conn, employee_id, lock=True)
            if current["status"] == "offboarded":
                raise Precondition(f"{employee_id} has left the company")
            if current["status"] == status:
                return current
            cur = await conn.execute(
                "UPDATE employees SET status = %s, updated_at = now()"
                " WHERE employee_id = %s RETURNING *",
                (status, employee_id),
            )
            row = await cur.fetchone()
            assert row is not None
            event = "employee.paused" if status == "paused" else "employee.resumed"
            await self._event(conn, tenant, event, {"employee_id": employee_id})
            return row
