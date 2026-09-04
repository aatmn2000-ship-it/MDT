"""Institutional authentication and authorization (sections 17, 23, 24).

All checks are enforced server-side. Domain validation is a convenience filter
only — the authoritative check is the user record plus institution status,
expiry and session revocation state.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.errors import AuthenticationError, AuthorizationError, ValidationError
from app.core.ids import new_uuid, utcnow
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_session_id,
    hash_password,
    token_fingerprint,
    verify_password,
)
from app.domain.enums import UserStatus
from app.domain.identity import AuthSession, Institution, User
from app.services import audit_service

settings: Settings = get_settings()


def email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower() if "@" in email else ""


async def resolve_institution_for_email(
    session: AsyncSession, email: str
) -> Institution | None:
    domain = email_domain(email)
    result = await session.execute(select(Institution))
    for institution in result.scalars().all():
        if domain in [d.lower() for d in (institution.email_domains or [])]:
            return institution
    return None


def _institution_active(institution: Institution) -> bool:
    if institution.status != "active":
        return False
    if institution.access_expires_at and institution.access_expires_at < utcnow():
        return False
    return True


def _user_active(user: User) -> bool:
    if user.status != UserStatus.ACTIVE.value:
        return False
    if user.access_expires_at and user.access_expires_at < utcnow():
        return False
    return True


async def authenticate(
    session: AsyncSession, email: str, password: str, request: Request | None = None
) -> tuple[User, Institution]:
    email = email.strip().lower()
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        await audit_service.record(
            session, action="auth.login_failed", actor_email=email,
            resource_type="user", resource_id=user.id if user else None,
            severity="review", request=request, metadata={"reason": "bad_credentials"},
        )
        raise AuthenticationError("Invalid credentials.")

    institution = await session.get(Institution, user.institution_id)
    if institution is None or not _institution_active(institution):
        raise AuthenticationError("Institution is inactive or access has expired.")
    if not _user_active(user):
        raise AuthenticationError("Account is not active. Contact your administrator.")

    user.last_login_at = utcnow()
    await audit_service.record(
        session, action="auth.login", actor_user_id=user.id, actor_email=user.email,
        institution_id=user.institution_id, resource_type="user", resource_id=user.id, request=request,
    )
    return user, institution


async def issue_session(
    session: AsyncSession, user: User, institution: Institution, request: Request | None = None
) -> dict[str, Any]:
    session_id = generate_session_id()
    refresh_token, refresh_expiry = create_refresh_token(subject=user.id, session_id=session_id)
    record = AuthSession(
        id=new_uuid(),
        session_id=session_id,
        user_id=user.id,
        refresh_token_hash=token_fingerprint(refresh_token),
        ip_address=request.client.host if request and request.client else None,
        user_agent=(request.headers.get("user-agent")[:500] if request else None),
        expires_at=refresh_expiry,
    )
    session.add(record)
    access_token, access_expiry = create_access_token(
        subject=user.id,
        institution_id=institution.id,
        roles=list(user.roles or []),
        email_domain=email_domain(user.email),
        session_id=session_id,
    )
    await session.flush()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_at": access_expiry.isoformat(),
        "session_id": session_id,
        "user": public_user(user, institution),
    }


async def refresh(
    session: AsyncSession, refresh_token: str, request: Request | None = None
) -> dict[str, Any]:
    try:
        payload = decode_token(refresh_token)
    except Exception as exc:
        raise AuthenticationError("Invalid refresh token.") from exc
    if payload.get("typ") != "refresh":
        raise AuthenticationError("Invalid refresh token.")

    result = await session.execute(
        select(AuthSession).where(AuthSession.session_id == payload["sid"])
    )
    record = result.scalar_one_or_none()
    if record is None or record.revoked or record.expires_at < utcnow():
        raise AuthenticationError("Session revoked or expired.")
    if record.refresh_token_hash != token_fingerprint(refresh_token):
        raise AuthenticationError("Refresh token does not match session.")
    if record.expires_at < utcnow() + timedelta(seconds=1):
        raise AuthenticationError("Session expired.")

    user = await session.get(User, record.user_id)
    institution = await session.get(Institution, user.institution_id)
    if user is None or not _user_active(user) or institution is None or not _institution_active(institution):
        raise AuthenticationError("Account or institution is no longer active.")

    record.last_seen_at = utcnow()
    access_token, access_expiry = create_access_token(
        subject=user.id,
        institution_id=institution.id,
        roles=list(user.roles or []),
        email_domain=email_domain(user.email),
        session_id=record.session_id,
    )
    await session.flush()
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_at": access_expiry.isoformat(),
        "session_id": record.session_id,
        "user": public_user(user, institution),
    }


async def get_current_user(
    session: AsyncSession, token: str
) -> tuple[User, Institution, dict[str, Any]]:
    try:
        payload = decode_token(token)
    except Exception as exc:
        raise AuthenticationError("Invalid or expired access token.") from exc
    if payload.get("typ") != "access":
        raise AuthenticationError("Invalid access token.")

    result = await session.execute(
        select(AuthSession).where(AuthSession.session_id == payload.get("sid", ""))
    )
    record = result.scalar_one_or_none()
    if record is None or record.revoked:
        raise AuthenticationError("Session revoked. Please sign in again.")
    if record.expires_at < utcnow():
        raise AuthenticationError("Session expired. Please sign in again.")

    user = await session.get(User, payload["sub"])
    if user is None or not _user_active(user):
        raise AuthenticationError("Account is not active.")
    institution = await session.get(Institution, user.institution_id)
    if institution is None or not _institution_active(institution):
        raise AuthenticationError("Institution access has been disabled.")
    record.last_seen_at = utcnow()
    return user, institution, payload


def public_user(user: User, institution: Institution | None = None) -> dict[str, Any]:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "roles": list(user.roles or []),
        "status": user.status,
        "institution_id": user.institution_id,
        "institution_name": institution.name if institution else None,
        "institution_code": institution.code if institution else None,
        "access_expires_at": user.access_expires_at.isoformat() if user.access_expires_at else None,
        "must_change_password": user.must_change_password,
    }


def require_roles(payload: dict[str, Any], required: list[str]) -> None:
    roles = set(payload.get("roles") or [])
    if "super_admin" in roles:
        return
    if not roles.intersection(required):
        raise AuthorizationError(
            f"Requires one of these roles: {', '.join(required)}.",
            details={"required": required},
        )


async def create_user(
    session: AsyncSession,
    *,
    institution: Institution,
    email: str,
    full_name: str = "",
    password: str | None = None,
    roles: list[str] | None = None,
    status: str = UserStatus.ACTIVE.value,
    actor_id: str | None = None,
) -> User:
    email = email.strip().lower()
    if "@" not in email:
        raise ValidationError("A valid email address is required.")
    allowed = [d.lower() for d in (institution.email_domains or [])]
    if allowed and email_domain(email) not in allowed:
        raise ValidationError(
            f"Email domain is not approved for {institution.name}.",
            details={"approved_domains": allowed},
        )
    existing = await session.execute(select(User).where(User.email == email))
    if existing.scalar_one_or_none() is not None:
        raise ValidationError("A user with that email already exists.")

    user = User(
        id=new_uuid(),
        institution_id=institution.id,
        email=email,
        full_name=full_name or email,
        password_hash=hash_password(password) if password else None,
        roles=roles or ["user"],
        status=status,
    )
    session.add(user)
    await session.flush()
    await audit_service.record(
        session, action="user.created", actor_user_id=actor_id, resource_type="user",
        resource_id=user.id, institution_id=institution.id,
        metadata={"email": email, "roles": user.roles},
    )
    return user


async def revoke_session(session: AsyncSession, session_id: str, *, reason: str = "revoked") -> bool:
    result = await session.execute(select(AuthSession).where(AuthSession.session_id == session_id))
    record = result.scalar_one_or_none()
    if record is None:
        return False
    record.revoked = True
    record.revoked_reason = reason
    await session.flush()
    return True


async def revoke_user_sessions(
    session: AsyncSession, user_id: str, *, reason: str = "revoked_by_admin"
) -> int:
    result = await session.execute(
        select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked.is_(False))
    )
    count = 0
    for record in result.scalars().all():
        record.revoked = True
        record.revoked_reason = reason
        count += 1
    await session.flush()
    return count
