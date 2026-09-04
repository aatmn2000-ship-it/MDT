"""Server-side authentication primitives.

Plan sections 17 / 23 / 24: authentication and authorization are enforced
server-side only. No master password or shared institutional secret is ever
embedded in a client package; clients hold short-lived access tokens that can
be revoked centrally.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

import jwt

from app.core.config import get_settings

settings = get_settings()

Role = Literal["user", "reviewer", "developer", "institution_admin", "super_admin"]


# --------------------------------------------------------------------------
# Password hashing (PBKDF2-HMAC-SHA256; swap for argon2id if available)
# --------------------------------------------------------------------------
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        settings.password_hash_iterations,
    )
    return f"pbkdf2_sha256${settings.password_hash_iterations}${salt.hex()}${dk.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_hex, hash_hex = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
        return hmac.compare_digest(dk.hex(), hash_hex)
    except (ValueError, AttributeError):
        return False


# --------------------------------------------------------------------------
# JWT access / refresh tokens
# --------------------------------------------------------------------------
def _now() -> datetime:
    return datetime.now(tz=timezone.utc)


def create_access_token(
    *,
    subject: str,
    institution_id: str,
    roles: list[str],
    email_domain: str,
    session_id: str,
) -> tuple[str, datetime]:
    expires_at = _now() + timedelta(minutes=settings.access_token_ttl_minutes)
    payload: dict[str, Any] = {
        "sub": subject,
        "typ": "access",
        "sid": session_id,
        "inst": institution_id,
        "roles": roles,
        "dom": email_domain,
        "iat": int(_now().timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": uuid.uuid4().hex,
        "iss": "mdt-platform",
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_at


def create_refresh_token(*, subject: str, session_id: str) -> tuple[str, datetime]:
    expires_at = _now() + timedelta(days=settings.refresh_token_ttl_days)
    payload: dict[str, Any] = {
        "sub": subject,
        "typ": "refresh",
        "sid": session_id,
        "iat": int(_now().timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": uuid.uuid4().hex,
        "iss": "mdt-platform",
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_at


def decode_token(token: str) -> dict[str, Any]:
    """Raises jwt.PyJWTError on invalid/expired tokens."""
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],
        issuer="mdt-platform",
    )


def token_fingerprint(token: str) -> str:
    """Non-reversible identifier stored so sessions can be revoked by hash."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_id() -> str:
    return secrets.token_urlsafe(24)
