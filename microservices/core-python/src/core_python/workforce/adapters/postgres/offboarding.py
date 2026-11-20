"""Offboarding and deleting in workforce_db.

Offboarding is one transaction: the leaver's status, its reports moving to its manager, the
department it headed, its model requests, and `employee.offboarded` naming who to inform. The
collaboration module acts on that event (messages, cancelled tasks), once, through its inbox.

Deleting is only for an offboarded employee: its versions, its model requests and the employee
go, and `employee.deleted` keeps its id and name for whoever still holds its history.
"""

from __future__ import annotations

from typing import Any

from psycopg.rows import DictRow

from wfk_platform.db import Conn, Database
from wfk_platform.outbox import enqueue, new_event

from core_python.workforce.adapters.postgres.employees import (
    Employees,
    NotFound,
    Precondition,
    with_model,
)
from core_python.workforce.adapters.postgres.org import lock_org, members
from core_python.workforce.domain.model_requests import approver_for
from core_python.workforce.domain.offboarding import to_inform


class Offboarding:
    def __init__(self, db: Database, source: str) -> None:
        self.db = db
        self.source = source

    async def _event(self, conn: Conn, tenant: str, type: str, data: dict[str, Any]) -> None:
        await enqueue(conn, new_event(type, self.source, tenant, data, subject=data["employee_id"]))

    async def offboard(
        self, tenant: str, employee_id: str, reason: str, *, by: str
    ) -> tuple[DictRow, list[str], list[str]]:
        """(the employee, who to inform, whose manager changed). Offboarding twice changes
        nothing and informs nobody again."""
        async with self.db.tenant_tx(tenant) as conn:
            await lock_org(conn, tenant)
            people = await members(conn)
            me = people.get(employee_id)
            if me is None:
                raise NotFound(f"no employee {employee_id!r}")
            if me.status == "offboarded":
                return await with_model(conn, await Employees._employee(conn, employee_id)), [], []
            cur = await conn.execute("SELECT department_id, head_employee_id FROM departments")
            heads = {r["department_id"]: r["head_employee_id"] for r in await cur.fetchall()}
            inform = to_inform(people, heads, employee_id)

            # Reports move to the leaver's manager (the co-CEO's go to the person).
            cur = await conn.execute(
                "UPDATE employees SET manager_id = %s, updated_at = now() WHERE manager_id = %s"
                " RETURNING employee_id, title, department_id",
                (me.manager_id, employee_id),
            )
            moved = list(await cur.fetchall())
            for r in moved:
                data = {
                    "employee_id": r["employee_id"], "title": r["title"],
                    "department_id": r["department_id"], "manager_id": me.manager_id,
                    "is_co_ceo": False, "department_head": False,
                }  # fmt: skip
                await self._event(conn, tenant, "employee.placed", data)
            await conn.execute(
                "UPDATE departments SET head_employee_id = NULL WHERE head_employee_id = %s",
                (employee_id,),
            )
            cur = await conn.execute(
                "UPDATE employees SET status = 'offboarded', is_co_ceo = false,"
                " offboarded_at = now(), offboarded_by = %s, offboard_reason = %s,"
                " updated_at = now() WHERE employee_id = %s RETURNING *",
                (by, reason, employee_id),
            )
            row = await cur.fetchone()
            assert row is not None

            # Its own open model request is refused; requests it was to decide go to whoever
            # decides now.
            await conn.execute(
                "UPDATE model_requests SET status = 'rejected', decided_by = %s,"
                " decision_note = 'They left the company.', decided_at = now()"
                " WHERE employee_id = %s AND status = 'pending'",
                (by, employee_id),
            )
            people = await members(conn)
            cur = await conn.execute("SELECT department_id, head_employee_id FROM departments")
            heads = {r["department_id"]: r["head_employee_id"] for r in await cur.fetchall()}
            cur = await conn.execute(
                "SELECT request_id, employee_id FROM model_requests"
                " WHERE approver_id = %s AND status = 'pending'",
                (employee_id,),
            )
            for req in await cur.fetchall():
                await conn.execute(
                    "UPDATE model_requests SET approver_id = %s WHERE request_id = %s",
                    (approver_for(people, heads, req["employee_id"]), req["request_id"]),
                )

            await self._event(
                conn,
                tenant,
                "employee.offboarded",
                {
                    "employee_id": employee_id,
                    "name": me.name,
                    "title": me.title,
                    "reason": reason,
                    "by": by,
                    "inform": inform,
                    "reports_moved_to": me.manager_id,
                    "reports": [r["employee_id"] for r in moved],
                },
            )
            return await with_model(conn, row), inform, [r["employee_id"] for r in moved]

    async def delete(self, tenant: str, employee_id: str, *, by: str) -> DictRow:
        """Remove an offboarded employee for good. Returns the row as it was."""
        async with self.db.tenant_tx(tenant) as conn:
            await lock_org(conn, tenant)
            row = await Employees._employee(conn, employee_id, lock=True)
            if row["status"] != "offboarded":
                raise Precondition(f"offboard {employee_id} before deleting them")
            await conn.execute(
                "SELECT set_config('wfk.deleting_employee', %s, true)", (employee_id,)
            )
            await conn.execute(
                "UPDATE employees SET active_version = NULL WHERE employee_id = %s", (employee_id,)
            )
            await conn.execute("DELETE FROM model_requests WHERE employee_id = %s", (employee_id,))
            await conn.execute(
                "DELETE FROM employee_versions WHERE employee_id = %s", (employee_id,)
            )
            await conn.execute("DELETE FROM employees WHERE employee_id = %s", (employee_id,))
            await self._event(
                conn,
                tenant,
                "employee.deleted",
                {"employee_id": employee_id, "name": row["name"], "by": by},
            )
            return row
