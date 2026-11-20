"""ModelService over gRPC (contracts/proto/wfk/model_service/v1/models.proto)."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any, NoReturn, TypeVar

import grpc
from google.protobuf.timestamp_pb2 import Timestamp
from psycopg.rows import DictRow
from pydantic import ValidationError

from wfk.common.v1 import common_pb2
from wfk.model_service.v1 import models_pb2 as pb
from wfk.model_service.v1 import models_pb2_grpc
from wfk.workforce_service.v1 import workforce_pb2 as wf

from core_python.models.adapters.catalog import Catalog, Exists
from core_python.models.adapters.gateway import Gateway, GatewayError
from core_python.models.domain.catalog import (
    ModelSpec,
    built_in_provider,
    gateway_id,
    gateway_params,
)

T = TypeVar("T")
KIND_TO_PB = {
    "anthropic": pb.PROVIDER_KIND_ANTHROPIC,
    "anthropic_token": pb.PROVIDER_KIND_ANTHROPIC_TOKEN,
    "azure_ai_foundry": pb.PROVIDER_KIND_AZURE_AI_FOUNDRY,
    "azure_openai": pb.PROVIDER_KIND_AZURE_OPENAI,
    "openai": pb.PROVIDER_KIND_OPENAI,
    "other": pb.PROVIDER_KIND_OTHER,
}
KIND_FROM_PB = {v: k for k, v in KIND_TO_PB.items() if k != "other"}


class Invalid(ValueError):
    pass


class Forbidden(Exception):
    pass


class InUse(Exception):
    pass


class Missing(LookupError):
    pass


async def _abort(context: grpc.aio.ServicerContext, code: grpc.StatusCode, msg: str) -> NoReturn:
    await context.abort(code, msg)
    raise AssertionError("unreachable")


def _ts(value: Any) -> Timestamp:
    ts = Timestamp()
    ts.FromDatetime(value)
    return ts


def _person(t: common_pb2.TenantContext, what: str) -> str:
    if t.actor.kind != common_pb2.ACTOR_KIND_HUMAN:
        raise Forbidden(f"only a person can {what}")
    try:
        uuid.UUID(t.tenant_id)
    except ValueError:
        raise Invalid("tenant.tenant_id must be a UUID") from None
    return t.actor.id or "unknown"


def added_pb(row: DictRow) -> pb.Model:
    return pb.Model(
        name=row["name"],
        provider=KIND_TO_PB[row["provider"]],
        provider_model=row["provider_model"],
        api_base=row["api_base"],
        api_version=row["api_version"],
        key_hint=row["key_hint"],
        built_in=False,
        added_by=row["added_by"],
        created_at=_ts(row["created_at"]),
    )


class ModelServicer(models_pb2_grpc.ModelServiceServicer):
    def __init__(self, catalog: Catalog, gateway: Gateway, workforce: Any) -> None:
        self.catalog = catalog
        self.gateway = gateway
        self.workforce = workforce

    async def _guard(
        self, context: grpc.aio.ServicerContext, call: Callable[[], Awaitable[T]]
    ) -> T:
        try:
            return await call()
        except (Invalid, ValidationError) as exc:
            await _abort(context, grpc.StatusCode.INVALID_ARGUMENT, _clean(exc))
        except Forbidden as exc:
            await _abort(context, grpc.StatusCode.PERMISSION_DENIED, str(exc))
        except Exists as exc:
            await _abort(context, grpc.StatusCode.ALREADY_EXISTS, str(exc))
        except InUse as exc:
            await _abort(context, grpc.StatusCode.FAILED_PRECONDITION, str(exc))
        except Missing as exc:
            await _abort(context, grpc.StatusCode.NOT_FOUND, str(exc))
        except GatewayError as exc:
            await _abort(context, grpc.StatusCode.UNAVAILABLE, str(exc))

    async def _built_in(self) -> list[dict[str, Any]]:
        return [m for m in await self.gateway.models() if not m["db_model"]]

    async def ListModels(
        self, request: pb.ListModelsRequest, context: grpc.aio.ServicerContext
    ) -> pb.ListModelsResponse:
        async def call() -> pb.ListModelsResponse:
            out: list[pb.Model] = []
            for m in sorted(await self._built_in(), key=lambda x: x["name"]):
                kind, provider_model = built_in_provider(m["litellm_model"])
                out.append(
                    pb.Model(
                        name=m["name"],
                        provider=KIND_TO_PB.get(kind, pb.PROVIDER_KIND_OTHER),
                        provider_model=provider_model,
                        built_in=True,
                    )
                )
            out += [added_pb(r) for r in await self.catalog.list()]
            return pb.ListModelsResponse(models=out)

        return await self._guard(context, call)

    async def AddModel(
        self, request: pb.AddModelRequest, context: grpc.aio.ServicerContext
    ) -> pb.AddModelResponse:
        async def call() -> pb.AddModelResponse:
            by = _person(request.tenant, "add a model")
            kind = KIND_FROM_PB.get(request.provider)
            if kind is None:
                raise Invalid("provider must be one of the provider kinds")
            spec = ModelSpec(
                name=request.name.strip(),
                provider=kind,  # type: ignore[arg-type]
                provider_model=request.provider_model,
                api_base=request.api_base,
                api_version=request.api_version,
                secret=request.secret,
            )
            if spec.name in {m["name"] for m in await self._built_in()}:
                raise Exists(f"{spec.name!r} is a built-in model: pick another name")
            if await self.catalog.get(spec.name) is not None:
                raise Exists(f"there is already a model called {spec.name!r}")
            # Gateway first: if storing the row then fails, adding again replaces the entry.
            await self.gateway.add(gateway_id(spec.name), spec.name, gateway_params(spec))
            row = await self.catalog.add(spec, by=by)
            return pb.AddModelResponse(model=added_pb(row))

        return await self._guard(context, call)

    async def RemoveModel(
        self, request: pb.RemoveModelRequest, context: grpc.aio.ServicerContext
    ) -> pb.RemoveModelResponse:
        async def call() -> pb.RemoveModelResponse:
            _person(request.tenant, "remove a model")
            name = request.name.strip()
            if name in {m["name"] for m in await self._built_in()}:
                raise InUse(f"{name!r} is built in (the gateway's config file): it stays")
            if await self.catalog.get(name) is None:
                raise Missing(f"no model {name!r}")
            chart = await self.workforce.GetOrgChart(
                wf.GetOrgChartRequest(tenant=request.tenant), timeout=10
            )
            users = sorted(e.employee_id for e in chart.employees if e.model == name)
            if users:
                raise InUse(f"{', '.join(users)} still think with {name}: change their model first")
            await self.catalog.remove(name)
            await self.gateway.remove(gateway_id(name))
            return pb.RemoveModelResponse()

        return await self._guard(context, call)

    async def TestModel(
        self, request: pb.TestModelRequest, context: grpc.aio.ServicerContext
    ) -> pb.TestModelResponse:
        async def call() -> pb.TestModelResponse:
            _person(request.tenant, "test a model")
            name = request.name.strip()
            known = {m["name"] for m in await self.gateway.models()}
            if name not in known:
                raise Missing(f"no model {name!r}")
            ok, said, ms = await self.gateway.test(name)
            return pb.TestModelResponse(
                ok=ok, reply=said if ok else "", error="" if ok else said, latency_ms=ms
            )

        return await self._guard(context, call)


def _clean(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(str(e.get("msg", "")).removeprefix("Value error, ") for e in exc.errors())
    return str(exc)
