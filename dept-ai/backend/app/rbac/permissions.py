from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, status

from app.auth.dependencies import get_current_active_user
from app.config import get_settings
from app.models import User, UserRole

settings = get_settings()


def require_roles(*allowed_roles: UserRole) -> Callable:
    def _dependency(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return current_user

    return _dependency


def require_developer() -> Callable:
    def _dependency(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.username.strip().lower() not in settings.developer_usernames_set:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Developer access required")
        return current_user

    return _dependency
