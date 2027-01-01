"""Server settings, read from environment variables and secret files."""

from __future__ import annotations

import base64
import binascii
from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

SECRETS_DIR = Path("/run/secrets")


def _decode_key(value: SecretStr) -> bytes:
    try:
        key = base64.b64decode(value.get_secret_value(), validate=True)
    except binascii.Error, ValueError:
        key = b""
    if len(key) != 32:
        raise ValueError("must be a key made by `bastnexus generate-key`")
    return key


def _check_key(value: SecretStr) -> SecretStr:
    if value.get_secret_value():
        _decode_key(value)
    return value


class Settings(BaseSettings):
    """Settings named ``BASTNEXUS_<NAME>``.

    A file of the same name in lower case under ``/run/secrets`` also works, so a
    password need not be an environment variable. The environment wins if both exist.
    """

    model_config = SettingsConfigDict(
        env_prefix="BASTNEXUS_",
        # An error must not show a password or key in the log.
        hide_input_in_errors=True,
    )

    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "bastnexus"
    database_user: str = "bastnexus"
    database_password: SecretStr = SecretStr("")
    secret_key: Annotated[SecretStr, AfterValidator(_check_key)] = SecretStr("")
    """Encrypts stored secrets. Without it, stores can't be connected."""
    web_dir: Path | None = None
    """The built web UI. Unset in development, where Vite serves it."""

    @property
    def encryption_key(self) -> bytes | None:
        """The 32 bytes behind ``secret_key``, if it is set."""
        return _decode_key(self.secret_key) if self.secret_key.get_secret_value() else None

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
