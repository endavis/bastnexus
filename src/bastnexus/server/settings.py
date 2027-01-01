"""Server settings, read from environment variables and secret files."""

from __future__ import annotations

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

SECRETS_DIR = Path("/run/secrets")


class Settings(BaseSettings):
    """Settings named ``BASTNEXUS_<NAME>``.

    A file of the same name in lower case under ``/run/secrets`` also works, so a
    password need not be an environment variable. The environment wins if both exist.
    """

    model_config = SettingsConfigDict(env_prefix="BASTNEXUS_")

    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "bastnexus"
    database_user: str = "bastnexus"
    database_password: SecretStr = SecretStr("")
    web_dir: Path | None = None
    """The built web UI. Unset in development, where Vite serves it."""

    @property
    def database_url(self) -> URL:
        """The SQLAlchemy address of the database."""
        return URL.create(
            "postgresql+psycopg",
            username=self.database_user,
            password=self.database_password.get_secret_value() or None,
            host=self.database_host,
            port=self.database_port,
            database=self.database_name,
        )


def load_settings(secrets_dir: Path = SECRETS_DIR) -> Settings:
    """Read the settings, using *secrets_dir* only when it exists."""
    return Settings(_secrets_dir=secrets_dir if secrets_dir.is_dir() else None)
