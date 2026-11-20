from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from wfk_platform import ServiceSettings


class Settings(ServiceSettings):
    """The models module's settings (env prefix WFK_)."""

    model_config = SettingsConfigDict(env_prefix="WFK_", extra="ignore")

    service_name: str = "models"
    port: int = 7001
    database_url: str = "postgresql://wfk:wfk@127.0.0.1:7017/models_db"

    # The Model Gateway (LiteLLM): its admin API stores models and their keys.
    model_gateway_url: str = "http://127.0.0.1:7024/v1"
    model_gateway_key: str = "sk-wfk-local"
    # Who still thinks with a model (the workforce module).
    workforce_address: str = "127.0.0.1:7001"
