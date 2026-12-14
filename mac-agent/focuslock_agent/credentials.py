"""Device JWT storage in the macOS Keychain (via `keyring`). One entry per server URL."""

import contextlib

import keyring
from keyring.errors import PasswordDeleteError

SERVICE = "FocusLock Agent"


def get_token(server_url: str) -> str | None:
    return keyring.get_password(SERVICE, server_url)


def set_token(server_url: str, token: str) -> None:
    keyring.set_password(SERVICE, server_url, token)


def delete_token(server_url: str) -> None:
    with contextlib.suppress(PasswordDeleteError):
        keyring.delete_password(SERVICE, server_url)
