from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from time import monotonic

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.auth.security import decode_token
from app.db import get_db
from app.models import User, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/me/login")
settings = get_settings()


@dataclass(frozen=True, slots=True)
class AuthUser:
    id: uuid.UUID
    username: str
    role: UserRole
    is_active: bool
    created_at: datetime


_user_cache: dict[uuid.UUID, tuple[float, AuthUser]] = {}
_user_cache_lock = Lock()


def _build_auth_user(user: User) -> AuthUser:
    # Developer usernames are treated as elevated operators without changing DB role constraints.
    effective_role = UserRole.HOD if user.username.strip().lower() in settings.developer_usernames_set else user.role
    return AuthUser(
        id=user.id,
        username=user.username,
        role=effective_role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


def _get_cached_user(user_id: uuid.UUID) -> AuthUser | None:
    ttl = settings.auth_user_cache_ttl_seconds
    if ttl <= 0:
        return None

    now = monotonic()
    with _user_cache_lock:
        cached = _user_cache.get(user_id)
        if cached is None:
            return None
        expires_at, user = cached
        if expires_at <= now:
            _user_cache.pop(user_id, None)
            return None
        return user


def _set_cached_user(user: AuthUser) -> AuthUser:
    ttl = settings.auth_user_cache_ttl_seconds
    if ttl <= 0:
        return user

    with _user_cache_lock:
        _user_cache[user.id] = (monotonic() + ttl, user)
    return user


def cache_user_from_model(user: User) -> AuthUser:
    return _set_cached_user(_build_auth_user(user))


def invalidate_user_cache(user_id: uuid.UUID | str | None = None) -> None:
    with _user_cache_lock:
        if user_id is None:
            _user_cache.clear()
            return
        try:
            resolved_id = uuid.UUID(str(user_id))
        except Exception:  # noqa: BLE001
            return
        _user_cache.pop(resolved_id, None)


def get_current_user(db: Session = Depends(get_db), token: str = Depends(oauth2_scheme)) -> AuthUser:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise credentials_exception
        user_uuid = uuid.UUID(str(user_id))
    except Exception as exc:  # noqa: BLE001
        raise credentials_exception from exc

    cached_user = _get_cached_user(user_uuid)
    if cached_user is not None:
        return cached_user

    user = db.scalar(select(User).where(User.id == user_uuid))
    if user is None:
        raise credentials_exception
    return _set_cached_user(_build_auth_user(user))


def get_current_active_user(current_user: AuthUser = Depends(get_current_user)) -> AuthUser:
    if not current_user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User access disabled")
    return current_user
