"""Wiring: ModelService on a gRPC server (alone in tests, or core-python's server)."""

from __future__ import annotations

import grpc

from wfk.model_service.v1 import models_pb2_grpc
from wfk.workforce_service.v1 import workforce_pb2_grpc
from wfk_platform import GrpcHealth, HealthRegistry, add_health
from wfk_platform.db import Database

from core_python.models.adapters.catalog import Catalog
from core_python.models.adapters.gateway import Gateway, LiteLLMGateway
from core_python.models.api.models import ModelServicer
from core_python.models.settings import Settings


def create_server(
    settings: Settings,
    db: Database,
    *,
    port: int | None = None,
    gateway: Gateway | None = None,
    workforce: object | None = None,
) -> tuple[grpc.aio.Server, GrpcHealth, int]:
    """This module alone on a gRPC server, with health (tests)."""
    registry = HealthRegistry(timeout_s=settings.readiness_timeout_s)
    registry.add("postgres", db.ping)
    server = grpc.aio.server()
    health = add_health(server, registry)
    add_services(server, settings, db, gateway=gateway, workforce=workforce)
    bound = server.add_insecure_port(f"{settings.host}:{settings.port if port is None else port}")
    return server, health, bound


def add_services(
    server: grpc.aio.Server,
    settings: Settings,
    db: Database,
    *,
    gateway: Gateway | None = None,
    workforce: object | None = None,
) -> None:
    """ModelService, on a server that may also carry other modules' services."""
    gateway = gateway or LiteLLMGateway(settings.model_gateway_url, settings.model_gateway_key)
    workforce = workforce or workforce_pb2_grpc.WorkforceServiceStub(
        grpc.aio.insecure_channel(settings.workforce_address)
    )
    servicer = ModelServicer(Catalog(db), gateway, workforce)
    models_pb2_grpc.add_ModelServiceServicer_to_server(servicer, server)
