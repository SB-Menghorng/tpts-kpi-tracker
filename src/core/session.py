"""Streamlit session state management for single-admin authentication."""

from __future__ import annotations

from collections.abc import MutableMapping
from datetime import UTC, datetime, timedelta
from typing import Any

from src.application.auth_service import AdminAuthService, AuthResult

_KEY_AUTHENTICATED = "auth_authenticated"
_KEY_USERNAME = "auth_username"
_KEY_AUTHENTICATED_AT = "auth_authenticated_at"
_KEY_EXPIRES_AT = "auth_expires_at"
_KEY_FAILED_ATTEMPTS = "auth_failed_attempts"
_KEY_LOCKED_UNTIL = "auth_locked_until"

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 60


def record_failed_attempt(
    session_state: MutableMapping[str, Any],
    now: datetime | None = None,
) -> int:
    """Increment failed login attempts and apply temporary lockout after threshold."""
    current = now or datetime.now(UTC)
    attempts = int(session_state.get(_KEY_FAILED_ATTEMPTS, 0)) + 1
    session_state[_KEY_FAILED_ATTEMPTS] = attempts
    if attempts >= MAX_FAILED_ATTEMPTS:
        session_state[_KEY_LOCKED_UNTIL] = current + timedelta(seconds=LOCKOUT_SECONDS)
    return attempts


def reset_failed_attempts(session_state: MutableMapping[str, Any]) -> None:
    """Reset failed login counter and lockout state."""
    session_state.pop(_KEY_FAILED_ATTEMPTS, None)
    session_state.pop(_KEY_LOCKED_UNTIL, None)


def get_lockout_remaining_seconds(
    session_state: MutableMapping[str, Any],
    now: datetime | None = None,
) -> int:
    """Return remaining lockout seconds if locked out, otherwise 0."""
    locked_until = session_state.get(_KEY_LOCKED_UNTIL)
    if not isinstance(locked_until, datetime):
        return 0
    current = now or datetime.now(UTC)
    if current >= locked_until:
        reset_failed_attempts(session_state)
        return 0
    return max(1, int((locked_until - current).total_seconds()))


def set_authenticated_session(session_state: MutableMapping[str, Any], result: AuthResult) -> None:
    """Persist an authenticated admin session into session state."""
    if not result.authenticated:
        clear_session(session_state)
        return

    session_state[_KEY_AUTHENTICATED] = True
    session_state[_KEY_USERNAME] = result.username
    session_state[_KEY_AUTHENTICATED_AT] = result.authenticated_at
    session_state[_KEY_EXPIRES_AT] = result.expires_at
    reset_failed_attempts(session_state)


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
