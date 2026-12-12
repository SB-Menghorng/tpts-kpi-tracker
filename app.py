"""HC Team Performance Tracking System (TPTS) — Application Entrypoint."""

from __future__ import annotations

import streamlit as st

from config.settings import AppSettings
from src.application.auth_service import AdminAuthService
from src.application.exploration_service import DataExplorationService
from src.application.file_classifier import FileClassifier
from src.core.session import clear_session, is_authenticated
from src.infrastructure.drive_client import DriveClient
from src.infrastructure.sheets_client import GoogleSheetsClient
from src.pages.exploration import render_exploration_page
from src.pages.login import render_login_page
from src.repositories.source_registry_repository import GoogleSheetsSourceRegistryRepository


def build_exploration_service(settings: AppSettings) -> DataExplorationService:
    """Wire live read-only Drive client, Sheets client, and Registry repository."""
    if not settings.google_drive_folder_id.strip():
        raise ValueError("TPTS_GOOGLE_DRIVE_FOLDER_ID is not configured.")
    if not settings.registry_spreadsheet_id.strip():
        raise ValueError("TPTS_REGISTRY_SPREADSHEET_ID is not configured.")

    drive_client = DriveClient.from_settings(settings)
    sheets_client = GoogleSheetsClient.from_settings(settings)
    repository = GoogleSheetsSourceRegistryRepository(
        sheets_client=sheets_client,
        spreadsheet_id=settings.registry_spreadsheet_id,
        sheet_gid=settings.registry_sheet_gid,
    )
    return DataExplorationService(
        drive_client=drive_client,
        registry_repository=repository,
        classifier=FileClassifier(),
        sheets_client=sheets_client,
    )


def main() -> None:
    """Run the Streamlit application with single-admin password authentication."""
    settings = AppSettings.from_env()
    auth_service = AdminAuthService(settings)
    authenticated = is_authenticated(st.session_state, auth_service)

    st.set_page_config(
        page_title="TPTS — Admin Portal",
        page_icon="🔐",
        layout="centered" if not authenticated else "wide",
    )

    if not authenticated:
        render_login_page(auth_service, settings.app_title)
        st.stop()

    with st.sidebar:
        st.markdown("### Signed in as `admin`")
        if st.button("Sign Out", use_container_width=True):
            clear_session(st.session_state)
            st.rerun()

    service_factory = st.session_state.get(
        "exploration_service_factory", build_exploration_service
    )
    render_exploration_page(settings, service_factory)


if __name__ == "__main__":
    main()
