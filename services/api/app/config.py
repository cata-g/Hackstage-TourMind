from datetime import date
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from tourmind_common.clock import today as _today


def _default_contracts_dir() -> Path:
    here = Path(__file__).resolve()
    # repo checkout: services/api/app/config.py -> repo root; docker image: CONTRACTS_DIR=/contracts
    return here.parents[3] / "contracts" if len(here.parents) > 3 else Path("/contracts")


class Settings(BaseSettings):
    """Read from the environment; names match .env.example."""
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql://tourmind:tourmind@localhost:5432/tourmind"

    minio_endpoint: str = "http://localhost:9000"
    minio_public_endpoint: str = "http://localhost:9000"
    minio_root_user: str = "tourmind"
    minio_root_password: str = "tourmind-secret"
    presign_ttl_seconds: int = 900

    smtp_host: str = "localhost"
    smtp_port: int = 1025

    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: int = 10
    embeddings_model: str = ""
    embeddings_dim: int | None = None

    demo_password: str = ""
    demo_mode: bool = False
    dev_tools: bool = False  # /dev test page (routers/dev.py); never enable outside a local stack
    session_secret: str = "tourmind-local-session-secret"
    cookie_secure: bool = True
    today_override: date | None = None
    tz_default: str = "Europe/Bucharest"
    public_web_url: str = "http://localhost:3000"

    contracts_dir: Path = _default_contracts_dir()

    @field_validator("embeddings_dim", "today_override", mode="before")
    @classmethod
    def _empty_is_none(cls, value):
        return None if value == "" else value

    def today(self) -> date:
        return _today(override=self.today_override.isoformat() if self.today_override else "", tz=self.tz_default)


@lru_cache
def get_settings() -> Settings:
    return Settings()
