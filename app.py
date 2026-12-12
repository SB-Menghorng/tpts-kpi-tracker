"""HC Team Performance Tracking System (TPTS) — Application Entrypoint."""

from __future__ import annotations

import streamlit as st

from config.settings import AppSettings
from src.application.auth_service import AdminAuthService
from src.application.exploration_service import DataExplorationService
from src.application.file_classifier import FileClassifier
from src.application.kpi_dashboard_service import KPIDashboardService
from src.application.worksheet_mapping_service import WorksheetMappingService
from src.core.session import clear_session, is_authenticated
from src.infrastructure.drive_client import DriveClient
from src.infrastructure.sheets_client import GoogleSheetsClient
from src.pages.dashboard import render_dashboard_page
from src.pages.exploration import render_exploration_page
from src.pages.login import render_login_page
from src.pages.worksheet_mapping import render_worksheet_mapping_page
from src.repositories.criteria_change_repository import GoogleSheetsCriteriaChangeRepository
from src.repositories.source_registry_repository import GoogleSheetsSourceRegistryRepository
from src.repositories.worksheet_mapping_repository import GoogleSheetsWorksheetMappingRepository

_STEP_EXPLORATION = "1. File Exploration & Verification"
_STEP_WORKSHEET_MAPPING = "2. Worksheet Mapping Confirmation"
_STEP_DASHBOARD = "3. Team KPI Completion Dashboard"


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
        sheet_name=settings.registry_sheet_name,
    )
    return DataExplorationService(
        drive_client=drive_client,
        registry_repository=repository,
        classifier=FileClassifier(),
        sheets_client=sheets_client,
    )


def build_worksheet_mapping_service(settings: AppSettings) -> WorksheetMappingService:
    """Wire live Sheets reader, Source Registry, and Worksheet Mapping repository."""
    if not settings.registry_spreadsheet_id.strip():
        raise ValueError("TPTS_REGISTRY_SPREADSHEET_ID is not configured.")

    sheets_client = GoogleSheetsClient.from_settings(settings)
    source_repo = GoogleSheetsSourceRegistryRepository(
        sheets_client=sheets_client,
        spreadsheet_id=settings.registry_spreadsheet_id,
        sheet_gid=settings.registry_sheet_gid,
        sheet_name=settings.registry_sheet_name,
    )
    mapping_repo = GoogleSheetsWorksheetMappingRepository(
        sheets_client=sheets_client,
        spreadsheet_id=settings.registry_spreadsheet_id,
        sheet_name=settings.mapping_sheet_name,
    )
    return WorksheetMappingService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        sheets_reader=sheets_client,
    )


def build_kpi_dashboard_service(settings: AppSettings) -> KPIDashboardService:
    """Wire live Source Registry, Worksheet Mapping, Criteria Change, and Sheets reader."""
    if not settings.registry_spreadsheet_id.strip():
        raise ValueError("TPTS_REGISTRY_SPREADSHEET_ID is not configured.")

    sheets_client = GoogleSheetsClient.from_settings(settings)
    source_repo = GoogleSheetsSourceRegistryRepository(
        sheets_client=sheets_client,
        spreadsheet_id=settings.registry_spreadsheet_id,
        sheet_gid=settings.registry_sheet_gid,
        sheet_name=settings.registry_sheet_name,
    )
    mapping_repo = GoogleSheetsWorksheetMappingRepository(
        sheets_client=sheets_client,
        spreadsheet_id=settings.registry_spreadsheet_id,
        sheet_name=settings.mapping_sheet_name,
    )
    change_repo = GoogleSheetsCriteriaChangeRepository(
        sheets_client=sheets_client,
        spreadsheet_id=settings.registry_spreadsheet_id,
        sheet_name=settings.criteria_change_sheet_name,
    )
    return KPIDashboardService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        criteria_change_repository=change_repo,
        sheets_reader=sheets_client,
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
        st.markdown("## TPTS Admin Portal")
        st.caption("Signed in as `admin`")
        st.divider()
        selected_step = st.radio(
            "Workflow Step",
            options=[_STEP_EXPLORATION, _STEP_WORKSHEET_MAPPING, _STEP_DASHBOARD],
            key="admin_workflow_step",
        )
        st.divider()
        st.caption("Pipeline: File Discovery → Worksheet Mapping → KPI Dashboard (`v1.0.1`)")
        if st.button("Sign Out", use_container_width=True):
            clear_session(st.session_state)
            st.rerun()

    if selected_step == _STEP_DASHBOARD:
        dashboard_factory = st.session_state.get(
            "kpi_dashboard_service_factory", build_kpi_dashboard_service
        )
        render_dashboard_page(settings, dashboard_factory)
    elif selected_step == _STEP_WORKSHEET_MAPPING:
        mapping_factory = st.session_state.get(
            "worksheet_mapping_service_factory", build_worksheet_mapping_service
        )
        render_worksheet_mapping_page(settings, mapping_factory)
    else:
        service_factory = st.session_state.get(
            "exploration_service_factory", build_exploration_service
        )
        render_exploration_page(settings, service_factory)


if __name__ == "__main__":
    main()
