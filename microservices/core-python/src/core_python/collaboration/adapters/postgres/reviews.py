"""Weekly reviews in collab_db.

Every write keeps the first answer: a report's facts and case are stored once, its recommendation
once, the standing once. A retried activity reads back what is there instead of asking a model
again, so the person decides on exactly what was written.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from psycopg.rows import DictRow
from psycopg.types.json import Jsonb

from wfk_platform.db import Conn, Database
from wfk_platform.outbox import enqueue, new_event

from core_python.collaboration.domain.errors import Closed, Invalid, NotFound


class Reviews:
    def __init__(self, db: Database, source: str) -> None:
        self.db = db
        self.source = source

    async def _event(self, conn: Conn, tenant: str, type: str, data: dict[str, Any]) -> None:
        await enqueue(conn, new_event(type, self.source, tenant, data, subject=data["review_id"]))

    @staticmethod
    async def _review(conn: Conn, review_id: str, *, lock: bool = False) -> DictRow:
        sql = "SELECT * FROM weekly_reviews WHERE review_id = %s"
        cur = await conn.execute(sql + " FOR UPDATE" if lock else sql, (review_id,))
        row = await cur.fetchone()
        if row is None:
            raise NotFound(f"no weekly review {review_id}")
        return row

    async def start(
        self, tenant: str, key: str, *, since: datetime, until: datetime, started_by: str
    ) -> DictRow:
        """Record the review; collab.review_started starts the WeeklyReview workflow."""

        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "SELECT * FROM weekly_reviews WHERE idempotency_key = %s", (key,)
            )
            seen = await cur.fetchone()
            if seen is not None:
                return seen
            cur = await conn.execute(
                "SELECT review_id FROM weekly_reviews"
                " WHERE status IN ('collecting', 'recommending', 'summarising')"
            )
            if await cur.fetchone() is not None:
                raise Closed("a weekly review is already running: wait for it to finish")
            cur = await conn.execute(
                "INSERT INTO weekly_reviews (tenant_id, review_id, week_start, week_end,"
                " started_by, idempotency_key) VALUES (%s, %s, %s, %s, %s, %s) RETURNING *",
                (tenant, uuid.uuid4(), since, until, started_by, key),
            )
            row = await cur.fetchone()
            assert row is not None
            await self._event(
                conn,
                tenant,
                "collab.review_started",
                {
                    "review_id": str(row["review_id"]),
                    "since": since.isoformat(),
                    "until": until.isoformat(),
                    "started_by": started_by,
                },
            )
            return row

    async def get(self, tenant: str, review_id: str) -> tuple[DictRow, list[DictRow]]:
        async with self.db.tenant_tx(tenant) as conn:
            review = await self._review(conn, review_id)
            cur = await conn.execute(
                "SELECT * FROM weekly_reports WHERE review_id = %s ORDER BY employee_id",
                (review_id,),
            )
            return review, list(await cur.fetchall())

    async def list(self, tenant: str, limit: int) -> list[DictRow]:
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "SELECT * FROM weekly_reviews ORDER BY created_at DESC LIMIT %s", (limit,)
            )
            return list(await cur.fetchall())

    async def set_status(self, tenant: str, review_id: str, status: str, people: int = -1) -> None:
        async with self.db.tenant_tx(tenant) as conn:
            await conn.execute(
                "UPDATE weekly_reviews SET status = %s,"
                " people = CASE WHEN %s >= 0 THEN %s ELSE people END"
                " WHERE review_id = %s AND status NOT IN ('done', 'failed')",
                (status, people, people, review_id),
            )

    async def report(self, tenant: str, review_id: str, employee_id: str) -> DictRow | None:
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "SELECT * FROM weekly_reports WHERE review_id = %s AND employee_id = %s",
                (review_id, employee_id),
            )
            return await cur.fetchone()

    async def keep_case(
        self,
        tenant: str,
        review_id: str,
        employee_id: str,
        person: dict[str, Any],
        facts: dict[str, Any],
        case: dict[str, Any],
    ) -> DictRow:
        """Store the report's facts and case unless it has them already; return what is kept."""
        async with self.db.tenant_tx(tenant) as conn:
            await conn.execute(
                "INSERT INTO weekly_reports (tenant_id, review_id, employee_id, person, facts,"
                ' "case") VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING',
                (tenant, review_id, employee_id, Jsonb(person), Jsonb(facts), Jsonb(case)),
            )
            cur = await conn.execute(
                "SELECT * FROM weekly_reports WHERE review_id = %s AND employee_id = %s",
                (review_id, employee_id),
            )
            row = await cur.fetchone()
            assert row is not None
            return row

    async def keep_recommendation(
        self, tenant: str, review_id: str, employee_id: str, recommendation: dict[str, Any]
    ) -> dict[str, Any]:
        async with self.db.tenant_tx(tenant) as conn:
            cur = await conn.execute(
                "UPDATE weekly_reports SET recommendation = coalesce(recommendation, %s)"
                " WHERE review_id = %s AND employee_id = %s RETURNING recommendation",
                (Jsonb(recommendation), review_id, employee_id),
            )
            row = await cur.fetchone()
            if row is None:
                raise NotFound(f"no report for {employee_id} in review {review_id}")
            return row["recommendation"]

    async def finish(self, tenant: str, review_id: str, standing: dict[str, Any]) -> dict[str, Any]:
        """Keep the standing (the first one written) and mark the review done."""
        async with self.db.tenant_tx(tenant) as conn:
            row = await self._review(conn, review_id, lock=True)
            if row["status"] == "done":
                return row["standing"]
            cur = await conn.execute(
                "UPDATE weekly_reviews SET standing = coalesce(standing, %s), status = 'done',"
                " finished_at = now() WHERE review_id = %s RETURNING standing",
                (Jsonb(standing), review_id),
            )
            kept = await cur.fetchone()
            assert kept is not None
            await self._event(
                conn, tenant, "collab.review_finished", {"review_id": review_id, "status": "done"}
            )
            return kept["standing"]

    async def fail(self, tenant: str, review_id: str, error: str) -> None:
        async with self.db.tenant_tx(tenant) as conn:
            row = await self._review(conn, review_id, lock=True)
            if row["status"] in ("done", "failed"):
                return
            await conn.execute(
                "UPDATE weekly_reviews SET status = 'failed', error = %s, finished_at = now()"
                " WHERE review_id = %s",
                (error[:2000], review_id),
            )
            await self._event(
                conn, tenant, "collab.review_finished", {"review_id": review_id, "status": "failed"}
            )

    async def decide(
        self, tenant: str, review_id: str, employee_id: str, verdict: str, note: str, *, by: str
    ) -> DictRow:
        """Record the person's verdict on one report. Deciding again replaces it."""
        async with self.db.tenant_tx(tenant) as conn:
            review = await self._review(conn, review_id)
            if review["status"] != "done":
                raise Closed("the review is still being written: decide once it is done")
            cur = await conn.execute(
                "UPDATE weekly_reports SET verdict = %s, verdict_note = %s, decided_by = %s,"
                " decided_at = now() WHERE review_id = %s AND employee_id = %s RETURNING *",
                (verdict, note, by, review_id, employee_id),
            )
            row = await cur.fetchone()
            if row is None:
                raise Invalid(f"{employee_id} is not in this review")
            await self._event(
                conn,
                tenant,
                "collab.review_decided",
                {"review_id": review_id, "employee_id": employee_id, "verdict": verdict, "by": by},
            )
            return row
