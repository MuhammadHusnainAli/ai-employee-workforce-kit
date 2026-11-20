"""The model catalog: what a model entry must say, per provider, and what the gateway is told.
No I/O.

Each provider kind becomes the gateway's (LiteLLM's) parameters for one model. The key or token
goes only to the gateway; what is kept here is safe to show: the provider, its model or
deployment, the endpoint, and the key's last 4 characters.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Provider = Literal["anthropic", "anthropic_token", "azure_ai_foundry", "azure_openai", "openai"]
NAME = re.compile(r"^[a-z][a-z0-9._-]{1,62}$")
PROVIDER_MODEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,199}$")
AZURE_OPENAI_VERSION = "2024-10-21"
#: Anthropic's header for OAuth-style auth tokens.
ANTHROPIC_OAUTH_BETA = "oauth-2025-04-20"


class InvalidModel(ValueError):
    pass


class ModelSpec(BaseModel):
    name: str
    provider: Provider
    provider_model: str
    api_base: str = ""
    api_version: str = ""
    secret: str = Field(repr=False)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if not NAME.match(v):
            raise ValueError(
                "name: lowercase letters, digits, '.', '_' and '-', 2 to 63 long, from a letter"
            )
        return v

    @field_validator("provider_model")
    @classmethod
    def _provider_model(cls, v: str) -> str:
        v = v.strip()
        if not PROVIDER_MODEL.match(v):
            raise ValueError("provider_model: the provider's model or deployment name, no spaces")
        return v

    @field_validator("secret")
    @classmethod
    def _secret(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 8 or len(v) > 8192 or any(c.isspace() for c in v):
            raise ValueError("the key or token is missing or malformed")
        return v

    @model_validator(mode="after")
    def _endpoint(self) -> ModelSpec:
        base = self.api_base.strip().rstrip("/")
        if self.provider in ("azure_ai_foundry", "azure_openai") and not base:
            raise ValueError("api_base: the Azure endpoint is required")
        if base and not base.startswith("https://"):
            raise ValueError("api_base must be an https:// URL")
        if len(base) > 500:
            raise ValueError("api_base is at most 500 characters")
        self.api_base = base
        if self.provider == "azure_openai":
            self.api_version = self.api_version.strip() or AZURE_OPENAI_VERSION
        else:
            self.api_version = ""
        return self

    def key_hint(self) -> str:
        return self.secret[-4:]


def gateway_params(spec: ModelSpec) -> dict[str, Any]:
    """The gateway's litellm_params for this model."""
    m = spec.provider_model
    match spec.provider:
        case "anthropic":
            return {"model": f"anthropic/{m}", "api_key": spec.secret}
        case "anthropic_token":
            # An auth token goes as a bearer token, with Anthropic's OAuth beta header.
            return {
                "model": f"anthropic/{m}",
                "api_key": spec.secret,
                "extra_headers": {
                    "Authorization": f"Bearer {spec.secret}",
                    "anthropic-beta": ANTHROPIC_OAUTH_BETA,
                },
            }
        case "azure_ai_foundry":
            return {"model": f"azure_ai/{m}", "api_base": spec.api_base, "api_key": spec.secret}
        case "azure_openai":
            return {
                "model": f"azure/{m}",
                "api_base": spec.api_base,
                "api_key": spec.secret,
                "api_version": spec.api_version,
            }
        case "openai":
            params: dict[str, Any] = {"model": f"openai/{m}", "api_key": spec.secret}
            if spec.api_base:
                params["api_base"] = spec.api_base
            return params


def built_in_provider(litellm_model: str) -> tuple[str, str]:
    """(provider kind, provider model) of a model named in the gateway's config file."""
    prefix, _, rest = litellm_model.partition("/")
    kind = {"anthropic": "anthropic", "azure_ai": "azure_ai_foundry", "azure": "azure_openai"}.get(
        prefix, "openai" if prefix == "openai" else "other"
    )
    return kind, rest or litellm_model


def gateway_id(name: str) -> str:
    """The gateway's id for an added model: stable, so adding again replaces it."""
    return f"wfk-{name}"
