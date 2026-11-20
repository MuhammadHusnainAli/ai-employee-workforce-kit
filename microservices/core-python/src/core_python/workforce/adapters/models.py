"""Which models an employee may ask for: the models module's catalog (ModelService.ListModels).

Only when the models module cannot be reached does workforce fall back to its configured list,
so a model request never fails just because the catalog is restarting.
"""

from __future__ import annotations

import logging

import grpc

from wfk.common.v1 import common_pb2
from wfk.model_service.v1 import models_pb2, models_pb2_grpc

log = logging.getLogger(__name__)


class CatalogModels:
    def __init__(self, address: str, fallback: tuple[str, ...], *, deadline_s: float = 5.0):
        self.stub = models_pb2_grpc.ModelServiceStub(grpc.aio.insecure_channel(address))
        self.fallback = fallback
        self.deadline_s = deadline_s

    async def __call__(self) -> tuple[str, ...]:
        try:
            got = await self.stub.ListModels(
                models_pb2.ListModelsRequest(
                    tenant=common_pb2.TenantContext(
                        actor=common_pb2.Actor(kind=common_pb2.ACTOR_KIND_SERVICE, id="workforce")
                    )
                ),
                timeout=self.deadline_s,
            )
        except grpc.aio.AioRpcError as exc:
            log.warning(
                "model catalog unreachable; using the configured list",
                extra={"error": str(exc.code())},
            )
            return self.fallback
        return tuple(m.name for m in got.models)
