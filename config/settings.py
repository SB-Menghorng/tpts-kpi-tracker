"""Application configuration loaded from environment variables or Streamlit secrets."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from pydantic import BaseModel, Field


def _read_config_value(key: str, default: str = "") -> str:
    """Read a configuration key from environment variables, falling back to Streamlit secrets."""
    if key in os.environ:
        return os.environ[key].strip()

    try:
        import streamlit as st

        if key in st.secrets:
            secret_val = st.secrets[key]
            return str(secret_val).strip()
    except Exception:
        # st.secrets is unavailable or unconfigured outside a Streamlit runtime.
        pass

    return default


class AppSettings(BaseModel):
    """Typed runtime settings for TPTS authentication and data exploration."""

    app_title: str = "HC Team Performance Tracking System (TPTS)"
    admin_password: str = ""
    admin_password_hash: str = ""
    session_ttl_minutes: int = Field(default=480, ge=1)

    google_drive_folder_id: str = ""
    registry_spreadsheet_id: str = ""
    registry_sheet_name: str = "source_file_registry"
    registry_sheet_gid: int = Field(default=0, ge=0)
    mapping_sheet_name: str = "worksheet_mapping_registry"
    criteria_change_sheet_name: str = "criteria_change_verifications"
    google_service_account_file: str = ""
    google_service_account_json: str = ""

    @classmethod
    def from_env(cls) -> AppSettings:
        """Load settings from `.env`, environment variables, and Streamlit secrets."""
        load_dotenv(override=False)
        ttl_raw = _read_config_value("TPTS_SESSION_TTL_MINUTES", "480")
        try:
            ttl_minutes = max(1, int(ttl_raw))
        except ValueError:
            ttl_minutes = 480

        gid_raw = _read_config_value("TPTS_REGISTRY_SHEET_GID", "0")
        try:
            registry_gid = max(0, int(gid_raw))
        except ValueError:
            registry_gid = 0

        admin_password_env = os.environ.get("TPTS_ADMIN_PASSWORD", "").strip()
        admin_hash = (
            ""
            if admin_password_env and "TPTS_ADMIN_PASSWORD_HASH" not in os.environ
            else _read_config_value("TPTS_ADMIN_PASSWORD_HASH")
        )

        return cls(
            admin_password=_read_config_value("TPTS_ADMIN_PASSWORD"),
            admin_password_hash=admin_hash,
            session_ttl_minutes=ttl_minutes,
            google_drive_folder_id=_read_config_value("TPTS_GOOGLE_DRIVE_FOLDER_ID"),
            registry_spreadsheet_id=_read_config_value("TPTS_REGISTRY_SPREADSHEET_ID"),
            registry_sheet_name=_read_config_value(
                "TPTS_REGISTRY_SHEET_NAME", "source_file_registry"
            ),
            registry_sheet_gid=registry_gid,
            mapping_sheet_name=_read_config_value(
                "TPTS_MAPPING_SHEET_NAME", "worksheet_mapping_registry"
            ),
            criteria_change_sheet_name=_read_config_value(
                "TPTS_CRITERIA_CHANGE_SHEET_NAME", "criteria_change_verifications"
            ),
            google_service_account_file=_read_config_value("GOOGLE_SERVICE_ACCOUNT_FILE"),
            google_service_account_json=_read_config_value("GOOGLE_SERVICE_ACCOUNT_JSON"),
        )
