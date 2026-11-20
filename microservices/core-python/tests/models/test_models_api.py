"""ModelService over real gRPC and a real models_db (just up). The gateway and the org chart are
faked: the gateway records what it is told, so the test sees exactly where the key goes."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import grpc
import pytest

from wfk.common.v1 import common_pb2
from wfk.model_service.v1 import models_pb2 as pb
from wfk.model_service.v1 import models_pb2_grpc
from wfk.workforce_service.v1 import workforce_pb2 as wf
from wfk_platform.db import Database

from core_python.models.adapters.gateway import GatewayError
from core_python.models.app import create_server
from core_python.models.settings import Settings

pytestmark = pytest.mark.integration
KEY = "sk-ant-api03-secret-ABCD"


@dataclass
class FakeGateway:
    added: dict[str, dict[str, Any]] = field(default_factory=dict)
    down: bool = False

    async def models(self) -> list[dict[str, Any]]:
        if self.down:
            raise GatewayError("the model gateway is unreachable")
        built = [
            {
                "name": "claude-haiku",
                "litellm_model": "anthropic/claude-haiku-5-5",
                "db_model": False,
            }
        ]
        return built + [
            {"name": v["name"], "litellm_model": v["params"]["model"], "db_model": True}
            for v in self.added.values()
        ]

    async def add(self, model_id: str, name: str, params: dict[str, Any]) -> None:
        if self.down:
            raise GatewayError("the model gateway is unreachable")
        self.added[model_id] = {"name": name, "params": params}

    async def remove(self, model_id: str) -> None:
        self.added.pop(model_id, None)

    async def test(self, name: str) -> tuple[bool, str, int]:
        return (True, "OK", 120) if name == "claude-haiku" else (False, "401 bad key", 80)


@dataclass
class FakeWorkforce:
    users: dict[str, str] = field(default_factory=dict)  # employee -> model

    async def GetOrgChart(self, request: Any, **_: Any) -> wf.GetOrgChartResponse:
        return wf.GetOrgChartResponse(
            employees=[wf.Employee(employee_id=e, model=m) for e, m in self.users.items()]
        )


@dataclass
class Rig:
    stub: models_pb2_grpc.ModelServiceStub
    gateway: FakeGateway
    workforce: FakeWorkforce
    db: Database


@pytest.fixture
async def rig(models_db: Database) -> AsyncIterator[Rig]:
    gateway, workforce = FakeGateway(), FakeWorkforce()
    server, _, port = create_server(
        Settings(host="127.0.0.1"), models_db, port=0, gateway=gateway, workforce=workforce
    )
    await server.start()
    async with grpc.aio.insecure_channel(f"127.0.0.1:{port}") as channel:
        yield Rig(models_pb2_grpc.ModelServiceStub(channel), gateway, workforce, models_db)
    await server.stop(grace=None)


def person() -> common_pb2.TenantContext:
    return common_pb2.TenantContext(
        tenant_id=str(uuid.uuid4()),
        actor=common_pb2.Actor(kind=common_pb2.ACTOR_KIND_HUMAN, id="maria"),
    )


def an_employee() -> common_pb2.TenantContext:
    return common_pb2.TenantContext(
        tenant_id=str(uuid.uuid4()),
        actor=common_pb2.Actor(kind=common_pb2.ACTOR_KIND_EMPLOYEE, id="ivy"),
    )


def foundry(name: str = "gpt-4o-azure", **kw: Any) -> pb.AddModelRequest:
    base: dict[str, Any] = {
        "tenant": person(), "name": name, "provider": pb.PROVIDER_KIND_AZURE_AI_FOUNDRY,
        "provider_model": "gpt-4o", "api_base": "https://acme.services.ai.azure.com/models",
        "secret": KEY,
    }  # fmt: skip
    return pb.AddModelRequest(**{**base, **kw})


async def code(call: object) -> grpc.StatusCode:
    with pytest.raises(grpc.aio.AioRpcError) as caught:
        await call  # type: ignore[misc]
    return caught.value.code()


async def test_adding_a_model_sends_the_key_to_the_gateway_only(rig: Rig) -> None:
    got = await rig.stub.AddModel(foundry())
    m = got.model
    assert (m.name, m.provider, m.key_hint, m.built_in) == (
        "gpt-4o-azure", pb.PROVIDER_KIND_AZURE_AI_FOUNDRY, "ABCD", False,
    )  # fmt: skip
    assert rig.gateway.added["wfk-gpt-4o-azure"]["params"]["api_key"] == KEY
    async with rig.db.tx() as conn:
        rows = await (await conn.execute("SELECT * FROM models")).fetchall()
    assert KEY not in str(rows), "the key never reaches models_db"
    listed = await rig.stub.ListModels(pb.ListModelsRequest(tenant=person()))
    assert [(x.name, x.built_in) for x in listed.models] == [
        ("claude-haiku", True), ("gpt-4o-azure", False),
    ]  # fmt: skip
    assert listed.models[0].provider == pb.PROVIDER_KIND_ANTHROPIC
    assert all(KEY not in str(x) for x in listed.models)


async def test_names_must_be_free_and_entries_valid(rig: Rig) -> None:
    await rig.stub.AddModel(foundry())
    assert await code(rig.stub.AddModel(foundry())) == grpc.StatusCode.ALREADY_EXISTS
    assert await code(rig.stub.AddModel(foundry("claude-haiku"))) == grpc.StatusCode.ALREADY_EXISTS
    for bad in [
        foundry("x y"),
        foundry(api_base="http://insecure"),
        foundry(secret="short"),
        foundry(provider=pb.PROVIDER_KIND_UNSPECIFIED),
        foundry(api_base=""),
    ]:
        assert await code(rig.stub.AddModel(bad)) == grpc.StatusCode.INVALID_ARGUMENT
    assert await code(rig.stub.AddModel(foundry("m2", tenant=an_employee()))) == (
        grpc.StatusCode.PERMISSION_DENIED
    )


async def test_a_gateway_that_is_down_leaves_nothing_half_added(rig: Rig) -> None:
    rig.gateway.down = True
    assert await code(rig.stub.AddModel(foundry())) == grpc.StatusCode.UNAVAILABLE
    rig.gateway.down = False
    listed = await rig.stub.ListModels(pb.ListModelsRequest(tenant=person()))
    assert [x.name for x in listed.models] == ["claude-haiku"]


async def test_removing_refuses_built_ins_and_models_still_in_use(rig: Rig) -> None:
    await rig.stub.AddModel(foundry())
    remove = pb.RemoveModelRequest(tenant=person(), name="gpt-4o-azure")
    rig.workforce.users = {"ivy": "gpt-4o-azure", "sam": "claude-haiku"}
    assert await code(rig.stub.RemoveModel(remove)) == grpc.StatusCode.FAILED_PRECONDITION
    built_in = pb.RemoveModelRequest(tenant=person(), name="claude-haiku")
    assert await code(rig.stub.RemoveModel(built_in)) == grpc.StatusCode.FAILED_PRECONDITION
    missing = pb.RemoveModelRequest(tenant=person(), name="nope")
    assert await code(rig.stub.RemoveModel(missing)) == grpc.StatusCode.NOT_FOUND
    rig.workforce.users = {"sam": "claude-haiku"}
    await rig.stub.RemoveModel(remove)
    assert rig.gateway.added == {}
    listed = await rig.stub.ListModels(pb.ListModelsRequest(tenant=person()))
    assert [x.name for x in listed.models] == ["claude-haiku"]


async def test_testing_a_model(rig: Rig) -> None:
    ok = await rig.stub.TestModel(pb.TestModelRequest(tenant=person(), name="claude-haiku"))
    assert (ok.ok, ok.reply, ok.latency_ms) == (True, "OK", 120)
    await rig.stub.AddModel(foundry())
    bad = await rig.stub.TestModel(pb.TestModelRequest(tenant=person(), name="gpt-4o-azure"))
    assert (bad.ok, bad.error) == (False, "401 bad key")
    unknown = pb.TestModelRequest(tenant=person(), name="nope")
    assert await code(rig.stub.TestModel(unknown)) == grpc.StatusCode.NOT_FOUND
