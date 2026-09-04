"""FastAPI dependencies: database session, authentication, authorization."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.core.errors import AuthenticationError, SystemDisabled
from app.core.security import decode_token
from app.domain.identity import Institution, User
from app.services import auth_service, config_service

settings: Settings = get_settings()

bearer_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncSession:  # type: ignore[misc]
    async with SessionLocal() as session:
        yield session  # type: ignore[misc]


DbSession = Annotated[AsyncSession, Depends(get_db)]


class Principal:
    def __init__(self, user: User, institution: Institution, claims: dict) -> None:
        self.user = user
        self.institution = institution
        self.claims = claims

    @property
    def roles(self) -> list[str]:
        return list(self.claims.get("roles") or [])

    def has_role(self, *roles: str) -> bool:
        return "super_admin" in self.roles or bool(set(self.roles).intersection(roles))


async def get_principal(
    request: Request,
    db: DbSession,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
) -> Principal:
    token = credentials.credentials if credentials else None
    if not token:
        raise AuthenticationError("Authentication required.")
    try:
        payload = decode_token(token)
    except Exception as exc:
        raise AuthenticationError("Invalid or expired token.") from exc

    result = await auth_service.get_current_user(db, token)  # validates session/revocation
    user, institution, _claims = result
    # Institutional disablement wins over a still-valid token (kill switch).
    state, reason = await config_service.get_system_state(db, institution.id)
    if state == "disabled":
        raise SystemDisabled("The MDT platform is disabled.", details={"reason": reason})
    return Principal(user, institution, payload)


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def require_roles(*roles: str):
    async def _dependency(principal: CurrentPrincipal) -> Principal:
        if not principal.has_role(*roles):
            from app.core.errors import AuthorizationError

            raise AuthorizationError(
                f"Requires one of these roles: {', '.join(roles)}.",
                details={"required": list(roles)},
            )
        return principal

    return _dependency


RequireDeveloper = Annotated[Principal, Depends(require_roles("developer", "institution_admin", "super_admin"))]
