"""Streamlit session state management for single-admin authentication."""

from __future__ import annotations

from collections.abc import MutableMapping
from datetime import datetime
from typing import Any

from src.application.auth_service import AdminAuthService, AuthResult

_KEY_AUTHENTICATED = "auth_authenticated"
_KEY_USERNAME = "auth_username"
_KEY_AUTHENTICATED_AT = "auth_authenticated_at"
_KEY_EXPIRES_AT = "auth_expires_at"


def set_authenticated_session(session_state: MutableMapping[str, Any], result: AuthResult) -> None:
    """Persist an authenticated admin session into session state."""
    if not result.authenticated:
        clear_session(session_state)
        return

    session_state[_KEY_AUTHENTICATED] = True
    session_state[_KEY_USERNAME] = result.username
    session_state[_KEY_AUTHENTICATED_AT] = result.authenticated_at
    session_state[_KEY_EXPIRES_AT] = result.expires_at


def clear_session(session_state: MutableMapping[str, Any]) -> None:
    """Clear all authentication keys from session state."""
    session_state[_KEY_AUTHENTICATED] = False
    session_state.pop(_KEY_USERNAME, None)
    session_state.pop(_KEY_AUTHENTICATED_AT, None)
    session_state.pop(_KEY_EXPIRES_AT, None)


def is_authenticated(
    session_state: MutableMapping[str, Any],
    auth_service: AdminAuthService,
    now: datetime | None = None,
) -> bool:
    """Return True if the session is authenticated and not expired; otherwise clear it."""
    authenticated = bool(session_state.get(_KEY_AUTHENTICATED, False))
    expires_at = session_state.get(_KEY_EXPIRES_AT)
    if not isinstance(expires_at, datetime):
        expires_at = None

    if auth_service.is_session_valid(authenticated, expires_at, now=now):
        return True

    if authenticated:
        clear_session(session_state)
    return False
