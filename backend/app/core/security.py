from enum import Enum
from typing import Optional
from fastapi import Header, HTTPException, status

from app.core.config import get_settings


class UserRole(str, Enum):
    OPERATOR = "operator"
    FIELD_TEAM = "field_team"
    VIEWER = "viewer"


def get_current_role(
    authorization: Optional[str] = Header(default=None),
    x_relief360_role: Optional[str] = Header(default=None),
) -> UserRole:
    """
    Lightweight configurable role check.
    When AUTH_REQUIRED=false (default for local dev), honours X-RELIEF360-Role or defaults to operator.
    When AUTH_REQUIRED=true, validates bearer token against configured operator/field_team tokens.
    """
    settings = get_settings()
    if not settings.auth_required:
        if x_relief360_role:
            try:
                return UserRole(x_relief360_role.lower())
            except ValueError:
                return UserRole.VIEWER
        return UserRole.OPERATOR

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token.",
        )
    token = authorization.removeprefix("Bearer ").strip()
    if settings.operator_api_token and token == settings.operator_api_token:
        return UserRole.OPERATOR
    if settings.field_team_api_token and token == settings.field_team_api_token:
        return UserRole.FIELD_TEAM
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Invalid credentials for requested role.",
    )


def require_operator(role: UserRole) -> None:
    if role != UserRole.OPERATOR:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator role required for this action.",
        )


def require_operator_or_field_team(role: UserRole) -> None:
    if role not in (UserRole.OPERATOR, UserRole.FIELD_TEAM):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or Field Team role required for this action.",
        )


def check_ws_token(token: Optional[str]) -> bool:
    """Validate optional WebSocket query token when AUTH_REQUIRED=true."""
    settings = get_settings()
    if not settings.auth_required:
        return True
    if not token:
        return False
    valid_tokens = {
        t for t in (settings.operator_api_token, settings.field_team_api_token) if t
    }
    return token in valid_tokens
