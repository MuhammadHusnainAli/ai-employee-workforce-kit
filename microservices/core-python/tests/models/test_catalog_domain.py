"""What a model entry must say, and what the gateway is told, per provider. No I/O."""

import pytest
from pydantic import ValidationError

from core_python.models.domain.catalog import (
    ModelSpec,
    built_in_provider,
    gateway_id,
    gateway_params,
)

KEY = "sk-test-0123456789abcd"


def spec(**kw: str) -> ModelSpec:
    base = {
        "name": "m-1",
        "provider": "anthropic",
        "provider_model": "claude-sonnet-5-5",
        "secret": KEY,
    }
    return ModelSpec.model_validate({**base, **kw})


def test_anthropic_with_a_key_or_a_token() -> None:
    assert gateway_params(spec()) == {"model": "anthropic/claude-sonnet-5-5", "api_key": KEY}
    token = gateway_params(spec(provider="anthropic_token"))
    assert token["extra_headers"]["Authorization"] == f"Bearer {KEY}"
    assert token["extra_headers"]["anthropic-beta"].startswith("oauth-")


def test_azure_ai_foundry_and_azure_openai() -> None:
    foundry = spec(
        provider="azure_ai_foundry", provider_model="gpt-4o",
        api_base="https://acme.services.ai.azure.com/models/",
    )  # fmt: skip
    assert gateway_params(foundry) == {
        "model": "azure_ai/gpt-4o",
        "api_base": "https://acme.services.ai.azure.com/models",
        "api_key": KEY,
    }
    aoai = gateway_params(
        spec(
            provider="azure_openai",
            provider_model="gpt4o-prod",
            api_base="https://acme.openai.azure.com",
        )
    )
    assert aoai["model"] == "azure/gpt4o-prod" and aoai["api_version"] == "2024-10-21"


def test_openai_and_compatible_endpoints() -> None:
    assert gateway_params(spec(provider="openai", provider_model="gpt-4o")) == {
        "model": "openai/gpt-4o",
        "api_key": KEY,
    }
    local = gateway_params(
        spec(provider="openai", provider_model="llama3", api_base="https://llm.acme.dev/v1")
    )
    assert local["api_base"] == "https://llm.acme.dev/v1"


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "Bad Name"},
        {"name": "1abc"},
        {"provider_model": "has spaces"},
        {"secret": "short"},
        {"secret": "has a space inside it"},
        {"provider": "azure_openai", "provider_model": "x"},  # no endpoint
        {"provider": "openai", "api_base": "http://plain.example"},  # not https
        {"provider": "bedrock"},
    ],
)
def test_bad_entries_are_refused(bad: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        spec(**bad)


def test_only_the_last_four_characters_are_kept_and_the_secret_is_not_printed() -> None:
    s = spec()
    assert s.key_hint() == "abcd"
    assert KEY not in repr(s)


def test_built_in_models_and_ids() -> None:
    assert built_in_provider("anthropic/claude-haiku-5-5") == ("anthropic", "claude-haiku-5-5")
    assert built_in_provider("openai/local-mock") == ("openai", "local-mock")
    assert built_in_provider("bedrock/x") == ("other", "x")
    assert gateway_id("gpt-4o-azure") == "wfk-gpt-4o-azure"
