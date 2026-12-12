"""Centralized Google service-account credential loading."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from google.oauth2.service_account import Credentials

from config.settings import AppSettings


def _normalize_service_account_info(info: dict[str, object]) -> dict[str, object]:
    """Normalize `private_key` PEM formatting from TOML/env secrets."""
    normalized = dict(info)
    private_key = normalized.get("private_key")
    if isinstance(private_key, str) and "BEGIN PRIVATE KEY" in private_key:
        cleaned = private_key.replace("\\\\n", "\n").replace("\\n", "\n").replace("\r", "")
        begin_marker = "-----BEGIN PRIVATE KEY-----"
        end_marker = "-----END PRIVATE KEY-----"
        if begin_marker in cleaned and end_marker in cleaned:
            body = cleaned.split(begin_marker, 1)[1].split(end_marker, 1)[0]
            body_b64 = "".join(body.split())
            lines = [body_b64[i : i + 64] for i in range(0, len(body_b64), 64)]
            normalized["private_key"] = (
                f"{begin_marker}\n" + "\n".join(lines) + f"\n{end_marker}\n"
            )
        else:
            normalized["private_key"] = cleaned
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
