from __future__ import annotations

from pydantic_settings import SettingsConfigDict

from wfk_platform import ServiceSettings


class Settings(ServiceSettings):
    """This service's settings. Add service-specific fields here (env prefix WFK_)."""

    model_config = SettingsConfigDict(env_prefix="WFK_", extra="ignore")

    service_name: str = "workforce-service"
    # One local port, from the 7000-7030 range (deployments/README.md).
    port: int = 7001
    database_url: str = "postgresql://wfk:wfk@127.0.0.1:7017/workforce_db"
    # The models employees may ask for (the Model Gateway's names), comma separated.
    allowed_models: str = "local-mock,claude-haiku,claude-sonnet"

    def models(self) -> tuple[str, ...]:
        return tuple(m.strip() for m in self.allowed_models.split(",") if m.strip())

    # The models module (ModelService): the catalog of models employees may ask for. Unset: the
    # configured list above only.
    models_address: str = ""
