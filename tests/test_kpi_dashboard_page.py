"""Streamlit AppTest UI tests for Step 3: Team KPI Completion Dashboard."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.application.kpi_dashboard_service import KPIDashboardService
from src.models.kpi_dashboard import CriteriaChangeStatus
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.models.worksheet_mapping import (
    ColumnMapping,
    MappingVerificationStatus,
    TeamRangeAnnotation,
    WorksheetMappingRecord,
)
from src.repositories.criteria_change_repository import InMemoryCriteriaChangeRepository
from src.repositories.source_registry_repository import InMemorySourceRegistryRepository
from src.repositories.worksheet_mapping_repository import InMemoryWorksheetMappingRepository

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class _FakeSheetsReader:
    def __init__(self) -> None:
        self._tabs = {
            "f-nov": [("Production - Processing", 20)],
            "f-dec": [("Production - Processing", 20)],
        }
        self._rows = {
            ("f-nov", "Production - Processing"): [
                [
                    "Item",
                    "Criteria",
                    "Target",
                    "Actual",
                    "Target Score",
                    "Actual Score",
                    "%",
                    "Weight",
                ],
                ["", "Peeling BC", "", "", "", "", "", ""],
                ["1", "Yield Rate", "95%", "95%", "5", "5", "", "50%"],
                ["2", "Old KPI", "0", "0", "5", "5", "", "50%"],
                ["", "TOTAL", "", "", "", "", "", "100%"],
            ],
            ("f-dec", "Production - Processing"): [
                [
                    "Item",
                    "Criteria",
                    "Target",
                    "Actual",
                    "Target Score",
                    "Actual Score",
                    "%",
                    "Weight",
                ],
                ["", "Peeling BC", "", "", "", "", "", ""],
                ["1", "Yield Rate", "95%", "96%", "5", "5", "", "50%"],
                ["2", "New KPI", "0", "", "5", "", "", "50%"],
                ["", "TOTAL", "", "", "", "", "", "100%"],
            ],
        }

    def list_worksheets(self, spreadsheet_id: str) -> list[tuple[str, int]]:
        return self._tabs.get(spreadsheet_id, [])

    def read_rows(self, spreadsheet_id: str, sheet_title: str) -> list[list[str]]:
        return self._rows.get((spreadsheet_id, sheet_title), [])


def test_dashboard_page_refresh_progress_bars_and_verify_criteria_change(monkeypatch) -> None:
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD", "MyAdminSecret99!")
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setenv("TPTS_GOOGLE_DRIVE_FOLDER_ID", "folder-1")
    monkeypatch.setenv("TPTS_REGISTRY_SPREADSHEET_ID", "registry-1")

    source_repo = InMemorySourceRegistryRepository(
        [
            SourceFileRegistryRecord(
                file_id="f-nov",
                file_name="KFP 2026 Nov",
                confirmed_classification=FileClassification.MONTHLY_FILE,
                confirmed_month="2026-11",
                verification_status=VerificationStatus.VERIFIED,
                verified_by="admin",
            ),
            SourceFileRegistryRecord(
                file_id="f-dec",
                file_name="KFP 2026 Dec",
                confirmed_classification=FileClassification.MONTHLY_FILE,
                confirmed_month="2026-12",
                verification_status=VerificationStatus.VERIFIED,
                verified_by="admin",
            ),
        ]
    )
    mapping_repo = InMemoryWorksheetMappingRepository(
        [
            WorksheetMappingRecord(
                file_id="f-nov",
                file_name="KFP 2026 Nov",
                reporting_month="2026-11",
                worksheet_name="Production - Processing",
                worksheet_gid=20,
                confirmed_unit="Production",
                confirmed_club="Processing",
                confirmed_teams=["Peeling BC"],
                column_mapping=ColumnMapping(),
                verification_status=MappingVerificationStatus.CONFIRMED,
                confirmed_by="admin",
            ),
            WorksheetMappingRecord(
                file_id="f-dec",
                file_name="KFP 2026 Dec",
                reporting_month="2026-12",
                worksheet_name="Production - Processing",
                worksheet_gid=20,
                confirmed_unit="Production",
                confirmed_club="Processing",
                confirmed_teams=["Peeling BC"],
                column_mapping=ColumnMapping(),
                annotations=[
                    TeamRangeAnnotation(team_name_row=2, criteria_start_row=3, criteria_end_row=4)
                ],
                verification_status=MappingVerificationStatus.CONFIRMED,
                confirmed_by="admin",
            )
        ]
    )
    change_repo = InMemoryCriteriaChangeRepository()
    dashboard_service = KPIDashboardService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        criteria_change_repository=change_repo,
        sheets_reader=_FakeSheetsReader(),
    )

    at = AppTest.from_file(APP_PATH)
    at.session_state["kpi_dashboard_service_factory"] = lambda _settings: dashboard_service
    at.run()

    # Sign in as Admin
    at.text_input[0].input("MyAdminSecret99!")
    at.form_submit_button[0].click().run()
    assert len(at.error) == 0

    # Switch to Step 3: Team KPI Completion Dashboard
    at.sidebar.radio[0].set_value("3. Team KPI Completion Dashboard").run()
    assert len(at.error) == 0

    # Click Refresh Data
    refresh_btn = [b for b in at.button if b.label == "Refresh Data"][0]
    refresh_btn.click().run()

    assert len(at.error) == 0
    assert any("Peeling BC" in m.value for m in at.markdown)
    assert any("KPI Setup Completion" in m.value for m in at.markdown)
    assert any("KPI Actual Completion" in m.value for m in at.markdown)

    # Verify the flagged criteria change
    verify_btn = [b for b in at.button if b.label == "Verify Change as Valid"][0]
    verify_btn.click().run()

    assert len(at.error) == 0
    saved_changes = change_repo.list_all()
    assert len(saved_changes) == 1
    assert saved_changes[0].status == CriteriaChangeStatus.VERIFIED_VALID
