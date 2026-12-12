"""Single-admin password-based authentication service."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from config.settings import AppSettings

_HASH_SCHEME = "pbkdf2_sha256"
_DEFAULT_ITERATIONS = 600_000


class AuthResult(BaseModel):
    """Outcome of a single-admin authentication attempt."""

    authenticated: bool
    username: str = "admin"
    error: str | None = None
    authenticated_at: datetime | None = None
    expires_at: datetime | None = None


class AdminAuthService:
    """Authenticates the single admin account using a configured password or PBKDF2 hash."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    @property
    def is_configured(self) -> bool:
        """Return True when either an admin password hash or password is configured."""
        return bool(
            self._settings.admin_password_hash.strip() or self._settings.admin_password.strip()
        )

    @staticmethod
    def hash_password(password: str, iterations: int = _DEFAULT_ITERATIONS) -> str:
        """Create a salted PBKDF2-SHA256 password hash string."""
        if not password:
            raise ValueError("Password must not be empty.")
        salt = secrets.token_bytes(16)
        derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return f"{_HASH_SCHEME}${iterations}${salt.hex()}${derived.hex()}"

    @staticmethod
    def verify_password(plain_password: str, configured_secret: str) -> bool:
        """Verify a plaintext password against a PBKDF2 hash or raw secret in constant time."""
        if not plain_password or not configured_secret:
            return False

        if configured_secret.startswith(f"{_HASH_SCHEME}$"):
            parts = configured_secret.split("$")
            if len(parts) != 4:
                return False
            _, iter_str, salt_hex, expected_hex = parts
            try:
                iterations = int(iter_str)
                salt = bytes.fromhex(salt_hex)
                expected_bytes = bytes.fromhex(expected_hex)
            except ValueError:
                return False
            if iterations <= 0 or not salt or not expected_bytes:
                return False
            actual_bytes = hashlib.pbkdf2_hmac(
                "sha256", plain_password.encode("utf-8"), salt, iterations
            )
            return hmac.compare_digest(actual_bytes, expected_bytes)

        return hmac.compare_digest(
            plain_password.encode("utf-8"),
            configured_secret.encode("utf-8"),
        )

    def authenticate(self, password: str, now: datetime | None = None) -> AuthResult:
        """Authenticate the single admin user with the provided password."""
        current_time = now or datetime.now(UTC)

        if not self.is_configured:
            return AuthResult(
                authenticated=False,
                error=(
                    "Admin password is not configured. Set TPTS_ADMIN_PASSWORD_HASH "
                    "or TPTS_ADMIN_PASSWORD in .env or Streamlit secrets."
                ),
            )

        if not password:
            return AuthResult(authenticated=False, error="Please enter the admin password.")

        configured_secret = (
            self._settings.admin_password_hash.strip() or self._settings.admin_password.strip()
        )
        if not self.verify_password(password, configured_secret):
            return AuthResult(authenticated=False, error="Invalid admin password.")

        expires_at = current_time + timedelta(minutes=self._settings.session_ttl_minutes)
        return AuthResult(
            authenticated=True,
            username="admin",
            authenticated_at=current_time,
            expires_at=expires_at,
        )

    @staticmethod
    def is_session_valid(
        authenticated: bool,
        expires_at: datetime | None,
        now: datetime | None = None,
    ) -> bool:
        """Check whether an authenticated session is still within its TTL."""
        if not authenticated or expires_at is None:
            return False
        current_time = now or datetime.now(UTC)
        return current_time < expires_at
