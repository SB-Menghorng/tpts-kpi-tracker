"""Centralized Google service-account credential loading."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from google.oauth2.service_account import Credentials

from config.settings import AppSettings


def _normalize_service_account_info(info: dict[str, object]) -> dict[str, object]:
    """Normalize escaped newlines in `private_key` from TOML/env secrets."""
    normalized = dict(info)
    private_key = normalized.get("private_key")
    if isinstance(private_key, str) and "\\n" in private_key:
        normalized["private_key"] = private_key.replace("\\n", "\n")
    return normalized


def load_service_account_credentials(
    settings: AppSettings,
    scopes: Sequence[str],
) -> Credentials:
    """Load Google service-account credentials from JSON string, file path, or `secret/`."""
    if settings.google_service_account_json.strip():
        info = json.loads(settings.google_service_account_json, strict=False)
        return Credentials.from_service_account_info(
            _normalize_service_account_info(info), scopes=list(scopes)
        )

    if settings.google_service_account_file.strip():
        cred_path = Path(settings.google_service_account_file.strip())
        if not cred_path.is_file():
            raise FileNotFoundError(f"Service account file not found: {cred_path}")
        return Credentials.from_service_account_file(str(cred_path), scopes=list(scopes))

    secret_dir = Path("secret")
    if secret_dir.is_dir():
        candidates = sorted(secret_dir.glob("*.json"))
        if candidates:
            return Credentials.from_service_account_file(str(candidates[0]), scopes=list(scopes))

    raise RuntimeError(
        "Google service account credentials are not configured. "
        "Set GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_SERVICE_ACCOUNT_JSON."
    )
