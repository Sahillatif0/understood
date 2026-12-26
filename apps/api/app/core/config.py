from functools import cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="UNDERSTOOD_", env_file=ROOT / ".env", extra="ignore"
    )

    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://understood:understood_local@127.0.0.1:5432/understood"
    )
    database_connect_timeout: int = Field(default=3, gt=0, le=30)
    local_repository_roots: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")
    allowed_origin_hosts: tuple[str, ...] = ("localhost", "127.0.0.1")
    allowed_origin_ports: tuple[int, ...] = (3000, 8000)
    github_token: SecretStr | None = None


@cache
def get_settings() -> Settings:
    return Settings()
