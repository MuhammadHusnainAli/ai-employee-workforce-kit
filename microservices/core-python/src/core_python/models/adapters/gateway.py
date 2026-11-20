"""The Model Gateway's admin API (LiteLLM with STORE_MODEL_IN_DB): the one place that writes
model credentials, which the gateway keeps encrypted in its own database."""

from __future__ import annotations

import time
from typing import Any, Protocol

import httpx

#: How long a test call may take, at most (the web app waits a little longer).
TEST_TIMEOUT_S = 15


class GatewayError(Exception):
    """The gateway refused or could not be reached."""


class Gateway(Protocol):
    async def models(self) -> list[dict[str, Any]]:
        """Every model the gateway serves: {name, litellm_model, db_model (added at runtime)}."""
        ...

    async def add(self, model_id: str, name: str, params: dict[str, Any]) -> None: ...

    async def remove(self, model_id: str) -> None: ...

    async def test(self, name: str) -> tuple[bool, str, int]:
        """(answered, the reply or the error, milliseconds)."""
        ...


class LiteLLMGateway:
    def __init__(self, url: str, key: str, *, timeout_s: float = 20.0) -> None:
        # The OpenAI-style URL ends in /v1; the admin API sits at the root.
        self.root = url.rstrip("/").removesuffix("/v1")
        self.headers = {"Authorization": f"Bearer {key}"}
        self.timeout_s = timeout_s

    async def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            async with httpx.AsyncClient(timeout=self.timeout_s) as client:
                r = await client.request(method, self.root + path, json=body, headers=self.headers)
        except httpx.HTTPError as exc:
            raise GatewayError(f"the model gateway is unreachable: {exc}") from None
        if r.status_code >= 400:
            raise GatewayError(f"the model gateway said {r.status_code}: {_detail(r)}")
        return r.json()

    async def models(self) -> list[dict[str, Any]]:
        got = await self._call("GET", "/model/info")
        return [
            {
                "name": m.get("model_name", ""),
                "litellm_model": (m.get("litellm_params") or {}).get("model", ""),
                "db_model": bool((m.get("model_info") or {}).get("db_model")),
                "id": (m.get("model_info") or {}).get("id", ""),
            }
            for m in got.get("data", [])
        ]

    async def add(self, model_id: str, name: str, params: dict[str, Any]) -> None:
        # Adding again replaces: remove whatever has this id first.
        await self.remove(model_id)
        await self._call(
            "POST",
            "/model/new",
            {"model_name": name, "litellm_params": params, "model_info": {"id": model_id}},
        )

    async def remove(self, model_id: str) -> None:
        try:
            await self._call("POST", "/model/delete", {"id": model_id})
        except GatewayError as exc:
            if "404" not in str(exc) and "not found" not in str(exc).lower():
                raise

    async def test(self, name: str) -> tuple[bool, str, int]:
        started = time.monotonic()
        try:
            got = await self._call(
                "POST",
                "/v1/chat/completions",
                {
                    "model": name,
                    "messages": [{"role": "user", "content": "Reply with the single word OK."}],
                    "max_tokens": 10,
                    # One honest try: a bad endpoint or key should fail fast, not be retried.
                    "num_retries": 0,
                    "timeout": TEST_TIMEOUT_S,
                },
            )
        except GatewayError as exc:
            return False, str(exc)[:500], int((time.monotonic() - started) * 1000)
        text = ((got.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        return True, str(text)[:200], int((time.monotonic() - started) * 1000)


def _detail(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return r.text[:300]
    err = body.get("error") if isinstance(body, dict) else None
    if isinstance(err, dict):
        return str(err.get("message") or err)[:300]
    return (
        str(body.get("detail") or err or body)[:300] if isinstance(body, dict) else str(body)[:300]
    )
