"""Encrypting the secrets kept in the database, such as the Steam key."""

from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_NONCE_LENGTH = 12


class WrongKeyError(Exception):
    """The secret was encrypted with another key, or changed since."""


class Cipher:
    """AES-256-GCM. Each secret is tied to its *purpose*, so one can't stand in for another."""

    def __init__(self, key: bytes) -> None:
        self._aes = AESGCM(key)

    def encrypt(self, secret: str, purpose: str) -> bytes:
        """Encrypt *secret*."""
        nonce = os.urandom(_NONCE_LENGTH)
        return nonce + self._aes.encrypt(nonce, secret.encode(), purpose.encode())

    def decrypt(self, encrypted: bytes, purpose: str) -> str:
        """Undo ``encrypt``. Raises ``WrongKeyError`` when the key does not fit."""
        nonce, data = encrypted[:_NONCE_LENGTH], encrypted[_NONCE_LENGTH:]
        try:
            return self._aes.decrypt(nonce, data, purpose.encode()).decode()
        except InvalidTag:
            raise WrongKeyError from None
