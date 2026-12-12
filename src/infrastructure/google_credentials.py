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


def _load_from_st_secrets_table() -> dict[str, object] | None:
    """Optionally load a `[google_service_account]` or `[gcp_service_account]` table."""
    try:
        import streamlit as st

        for section in ("google_service_account", "gcp_service_account"):
            if section in st.secrets:
                raw = st.secrets[section]
                if hasattr(raw, "to_dict"):
                    return dict(raw.to_dict())
                return dict(raw)
    except Exception:
        pass
    return None


def _build_credentials(
    info: dict[str, object],
    scopes: Sequence[str],
    source_label: str,
) -> Credentials:
    normalized = _normalize_service_account_info(info)
    try:
        return Credentials.from_service_account_info(normalized, scopes=list(scopes))
    except Exception as exc:
        import base64

        pk = str(normalized.get("private_key", ""))
        begin = "-----BEGIN PRIVATE KEY-----"
        end = "-----END PRIVATE KEY-----"
        body = (
            pk.split(begin, 1)[1].split(end, 1)[0]
            if begin in pk and end in pk
            else ""
        )
        body_clean = "".join(body.split())
        der_len = -1
        asn1_len = -1
        try:
            der = base64.b64decode(body_clean, validate=False)
            der_len = len(der)
            if len(der) >= 4 and der[0] == 0x30 and der[1] == 0x82:
                asn1_len = 4 + ((der[2] << 8) | der[3])
        except Exception:
            pass
        raise ValueError(
            f"{exc} (source={source_label}, client_email={normalized.get('client_email', '')}, "
            f"key_id={str(normalized.get('private_key_id', ''))[:8]}, "
            f"pk_len={len(pk)}, b64_len={len(body_clean)}, "
            f"der_len={der_len}, asn1_len={asn1_len})"
        ) from exc


def load_service_account_credentials(
    settings: AppSettings,
    scopes: Sequence[str],
) -> Credentials:
    """Load Google service-account credentials from st.secrets, JSON, file, or `secret/`."""
    table_info = _load_from_st_secrets_table()
    if table_info is not None:
        return _build_credentials(table_info, scopes, "st_secrets_table")

    if settings.google_service_account_json.strip():
        info = json.loads(settings.google_service_account_json, strict=False)
        return _build_credentials(info, scopes, "google_service_account_json")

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
