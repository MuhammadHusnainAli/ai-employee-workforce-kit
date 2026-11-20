"""The catalog's safe metadata in models_db. Never a key or token: those live in the gateway."""

from __future__ import annotations

from psycopg import errors
from psycopg.rows import DictRow

from wfk_platform.db import Database

from core_python.models.domain.catalog import ModelSpec


class Exists(Exception):
    pass


class Catalog:
    def __init__(self, db: Database) -> None:
        self.db = db

    async def list(self) -> list[DictRow]:
        async with self.db.tx() as conn:
            cur = await conn.execute("SELECT * FROM models ORDER BY name")
            return list(await cur.fetchall())

    async def get(self, name: str) -> DictRow | None:
        async with self.db.tx() as conn:
            cur = await conn.execute("SELECT * FROM models WHERE name = %s", (name,))
            return await cur.fetchone()

    async def add(self, spec: ModelSpec, *, by: str) -> DictRow:
        try:
            async with self.db.tx() as conn:
                cur = await conn.execute(
                    "INSERT INTO models (name, provider, provider_model, api_base, api_version,"
                    " key_hint, added_by) VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING *",
                    (
                        spec.name, spec.provider, spec.provider_model, spec.api_base,
                        spec.api_version, spec.key_hint(), by,
                    ),
                )  # fmt: skip
                row = await cur.fetchone()
                assert row is not None
                return row
        except errors.UniqueViolation:
            raise Exists(f"there is already a model called {spec.name!r}") from None

    async def remove(self, name: str) -> bool:
        async with self.db.tx() as conn:
            cur = await conn.execute("DELETE FROM models WHERE name = %s RETURNING name", (name,))
            return await cur.fetchone() is not None
