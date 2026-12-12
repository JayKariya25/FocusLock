import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_config

_JWT_ALGORITHM = "HS256"
_hasher = PasswordHasher()

# Used to keep login timing similar whether or not the username exists.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

# Pairing codes avoid look-alike characters (0/O, 1/I/L).
_PAIRING_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


# --- passwords ---------------------------------------------------------------

def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


# --- keyed hashes for short codes ---------------------------------------------

def keyed_hash(purpose: str, value: str) -> str:
    """HMAC-SHA256 with a server-side pepper.

    A 6-digit OTP has only 10^6 possibilities, so a plain SHA-256 could be reversed
    instantly from a leaked database. Without the pepper the stored value is useless.
    """
    key = get_config().otp_pepper.get_secret_value().encode()
    return hmac.new(key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def generate_otp() -> str:
    return f"{secrets.randbelow(10**6):06d}"


def generate_pairing_code() -> str:
    raw = "".join(secrets.choice(_PAIRING_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def normalize_pairing_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


# --- JWTs --------------------------------------------------------------------

def _secret() -> str:
    return get_config().jwt_secret.get_secret_value()


def create_user_token(user_id: int, now: datetime) -> tuple[str, datetime]:
    expires_at = now + timedelta(minutes=get_config().user_token_ttl_minutes)
    claims = {"sub": str(user_id), "typ": "user", "iat": int(now.timestamp()),
              "exp": int(expires_at.timestamp())}
    return jwt.encode(claims, _secret(), algorithm=_JWT_ALGORITHM), expires_at


def create_device_token(device_id: int, user_id: int, kind: str, now: datetime) -> str:
    # Device tokens do not expire; they are revoked server-side via devices.revoked_at.
    claims = {"sub": str(device_id), "uid": user_id, "typ": "device", "kind": kind,
              "iat": int(now.timestamp())}
    return jwt.encode(claims, _secret(), algorithm=_JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    # Expiry is checked by the caller against the injectable clock, not wall time.
    return jwt.decode(
        token,
        _secret(),
        algorithms=[_JWT_ALGORITHM],
        options={"require": ["sub", "typ", "iat"], "verify_exp": False, "verify_iat": False},
    )
