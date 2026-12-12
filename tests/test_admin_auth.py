"""Unit and UI tests for single-admin password authentication."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from streamlit.testing.v1 import AppTest

from config.settings import AppSettings
from src.application.auth_service import AdminAuthService
from src.core.session import (
    MAX_FAILED_ATTEMPTS,
    clear_session,
    get_lockout_remaining_seconds,
    is_authenticated,
    record_failed_attempt,
    set_authenticated_session,
)

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_hash_and_verify_password_round_trip() -> None:
    hashed = AdminAuthService.hash_password("S3cur3!Admin#2026")
    assert hashed.startswith("pbkdf2_sha256$")
    assert AdminAuthService.verify_password("S3cur3!Admin#2026", hashed) is True
    assert AdminAuthService.verify_password("wrong-password", hashed) is False
    assert AdminAuthService.verify_password("", hashed) is False


def test_verify_password_handles_malformed_hash_safely() -> None:
    assert AdminAuthService.verify_password("secret", "pbkdf2_sha256$invalid") is False
    assert AdminAuthService.verify_password("secret", "pbkdf2_sha256$notint$aa$bb") is False
    assert AdminAuthService.verify_password("secret", "") is False


def test_authenticate_with_hashed_password_succeeds_and_sets_expiry() -> None:
    hashed = AdminAuthService.hash_password("AdminPass123!")
    settings = AppSettings(admin_password_hash=hashed, session_ttl_minutes=60)
    service = AdminAuthService(settings)
    now = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)

    result = service.authenticate("AdminPass123!", now=now)

    assert result.authenticated is True
    assert result.username == "admin"
    assert result.error is None
    assert result.authenticated_at == now
    assert result.expires_at == now + timedelta(minutes=60)


def test_authenticate_rejects_invalid_password() -> None:
    settings = AppSettings(admin_password="CorrectPassword!")
    service = AdminAuthService(settings)

    result = service.authenticate("WrongPassword!")

    assert result.authenticated is False
    assert result.error == "Invalid admin password."


def test_authenticate_fails_closed_when_unconfigured() -> None:
    settings = AppSettings(admin_password="", admin_password_hash="")
    service = AdminAuthService(settings)

    assert service.is_configured is False
    result = service.authenticate("anything")
    assert result.authenticated is False
    assert result.error is not None
    assert "not configured" in result.error.lower()


def test_session_lifecycle_and_expiration() -> None:
    settings = AppSettings(admin_password="AdminPass123!", session_ttl_minutes=30)
    service = AdminAuthService(settings)
    start = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)

    result = service.authenticate("AdminPass123!", now=start)
    session_state: dict[str, object] = {}

    assert is_authenticated(session_state, service, now=start) is False

    set_authenticated_session(session_state, result)
    assert is_authenticated(session_state, service, now=start + timedelta(minutes=15)) is True
    assert is_authenticated(session_state, service, now=start + timedelta(minutes=31)) is False
    assert session_state.get("auth_authenticated") is False

    set_authenticated_session(session_state, result)
    clear_session(session_state)
    assert is_authenticated(session_state, service, now=start) is False


def test_app_login_flow_rejects_wrong_password_and_allows_valid_admin(monkeypatch) -> None:
    pw_hash = AdminAuthService.hash_password("MyAdminSecret99!")
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD_HASH", pw_hash)
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD", "")

    at = AppTest.from_file(APP_PATH)
    at.secrets["TPTS_ADMIN_PASSWORD_HASH"] = pw_hash
    at.secrets["TPTS_ADMIN_PASSWORD"] = ""
    at.run()

    assert len(at.error) == 0
    assert len(at.text_input) == 1
    assert at.text_input[0].label == "Admin Password"

    # Wrong password keeps user on login screen and displays error
    at.text_input[0].input("wrong-pass")
    at.form_submit_button[0].click().run()
    assert len(at.error) == 1
    assert "Invalid admin password" in at.error[0].value

    # Correct password signs in as single admin
    at.text_input[0].input("MyAdminSecret99!")
    at.form_submit_button[0].click().run()
    assert len(at.error) == 0
    assert any("admin" in m.value.lower() for m in at.markdown)

    # Sign out returns to login page
    sign_out_btn = [b for b in at.button if b.label == "Sign Out"]
    assert len(sign_out_btn) == 1
    sign_out_btn[0].click().run()
    assert len(at.text_input) == 1
    assert at.text_input[0].label == "Admin Password"


def test_app_shows_warning_when_admin_password_not_configured(monkeypatch) -> None:
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD", "")
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD_HASH", "")

    at = AppTest.from_file(APP_PATH).run()

    assert len(at.warning) == 1
    assert "not configured" in at.warning[0].value.lower()


def test_failed_login_attempts_trigger_temporary_lockout() -> None:
    session_state: dict[str, object] = {}
    start = datetime(2026, 12, 12, 10, 0, tzinfo=UTC)

    for _ in range(MAX_FAILED_ATTEMPTS - 1):
        record_failed_attempt(session_state, now=start)
        assert get_lockout_remaining_seconds(session_state, now=start) == 0

    record_failed_attempt(session_state, now=start)
    assert get_lockout_remaining_seconds(session_state, now=start) > 0
    assert get_lockout_remaining_seconds(session_state, now=start + timedelta(seconds=65)) == 0
