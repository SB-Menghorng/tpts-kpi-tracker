"""Streamlit AppTest UI tests for Automatic Team Recommendation & Annotation."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.application.worksheet_mapping_service import WorksheetMappingService
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.models.worksheet_mapping import MappingVerificationStatus
from src.repositories.source_registry_repository import InMemorySourceRegistryRepository
from src.repositories.worksheet_mapping_repository import InMemoryWorksheetMappingRepository

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class _FakeSheetsReader:
    def __init__(self) -> None:
        self._tabs = {
            "kpi-nov": [("Setting", 10), ("Production - Processing", 20)],
        }
        self._rows = {
            ("kpi-nov", "Setting"): [
                ["Unit", "Club", "Team"],
                ["Production", "Processing", "Team A"],
                ["Production", "Processing", "Team B"],
            ],
            ("kpi-nov", "Production - Processing"): [
                [
                    "Item",
                    "Criteria",
                    "Target",
                    "Actual",
                    "Target Score",
                    "Actual Score",
                    "%",
                    "Weight",
                    "T",
                    "Max",
                ],
                ["", "Team A", "", "", "", "", "", "", "", ""],
                ["1", "KPI 1", "95%", "96%", "5", "5", "", "100%", "", "5.0"],
                ["", "TOTAL", "", "", "", "", "", "100%", "", "5.0"],
                ["", "Team B", "", "", "", "", "", "", "", ""],
                ["1", "KPI 2", "98%", "90%", "5", "4", "", "100%", "", "5.0"],
                ["", "TOTAL", "", "", "", "", "", "100%", "", "5.0"],
            ],
        }

    def list_worksheets(self, spreadsheet_id: str) -> list[tuple[str, int]]:
        return self._tabs.get(spreadsheet_id, [])

    def read_rows(self, spreadsheet_id: str, sheet_title: str) -> list[list[str]]:
        return self._rows.get((spreadsheet_id, sheet_title), [])


def test_worksheet_mapping_page_auto_recommends_teams_and_confirms(monkeypatch) -> None:
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD", "MyAdminSecret99!")
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setenv("TPTS_GOOGLE_DRIVE_FOLDER_ID", "folder-1")
    monkeypatch.setenv("TPTS_REGISTRY_SPREADSHEET_ID", "registry-1")

    source_repo = InMemorySourceRegistryRepository(
        [
            SourceFileRegistryRecord(
                file_id="kpi-nov",
                file_name="KFP 2026 Nov",
                confirmed_classification=FileClassification.MONTHLY_FILE,
                confirmed_month="2026-11",
                verification_status=VerificationStatus.VERIFIED,
                verified_by="admin",
            ),
        ]
    )
    mapping_repo = InMemoryWorksheetMappingRepository()
    mapping_service = WorksheetMappingService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        sheets_reader=_FakeSheetsReader(),
    )

    at = AppTest.from_file(APP_PATH)
    at.session_state["worksheet_mapping_service_factory"] = lambda _settings: mapping_service
    at.run()

    # Sign in as Admin
    at.text_input[0].input("MyAdminSecret99!")
    at.form_submit_button[0].click().run()
    assert len(at.error) == 0

    # Switch to Step 2
    at.sidebar.radio[0].set_value("2. Worksheet Mapping Confirmation").run()
    assert len(at.error) == 0

    # Click Analyze Worksheets -> should auto-recommend 2 teams without manual "+ Add Team Block"
    analyze_btn = [b for b in at.button if b.label == "Analyze Worksheets"][0]
    analyze_btn.click().run()
    assert len(at.error) == 0
    assert any("2 team(s) auto-detected" in info.value for info in at.info)
    assert any("Team: Team A" in m.value for m in at.markdown)
    assert any("Team: Team B" in m.value for m in at.markdown)

    # Confirm & Save directly
    confirm_btn = [b for b in at.button if b.label == "Confirm & Save Worksheet Mapping"][0]
    confirm_btn.click().run()

    assert len(at.error) == 0
    assert any("Confirmed mapping for" in s.value for s in at.success)
    saved = mapping_repo.list_all()
    assert len(saved) == 1
    assert saved[0].verification_status == MappingVerificationStatus.CONFIRMED
    assert saved[0].confirmed_unit == "Production"
    assert saved[0].confirmed_club == "Processing"
    assert saved[0].confirmed_teams == ["Team A", "Team B"]
    assert len(saved[0].extracted_groups) == 2
    assert saved[0].extracted_groups[0].criteria[0].pct_achieve == 100.0
    assert saved[0].extracted_groups[1].criteria[0].pct_achieve == 80.0
    assert saved[0].extracted_groups[1].criteria[0].total_weighted_score == 4.0


def test_worksheet_mapping_page_bulk_confirms_all_worksheets(monkeypatch) -> None:
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD", "MyAdminSecret99!")
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setenv("TPTS_GOOGLE_DRIVE_FOLDER_ID", "folder-1")
    monkeypatch.setenv("TPTS_REGISTRY_SPREADSHEET_ID", "registry-1")

    source_repo = InMemorySourceRegistryRepository(
        [
            SourceFileRegistryRecord(
                file_id="kpi-nov",
                file_name="KFP 2026 Nov",
                confirmed_classification=FileClassification.MONTHLY_FILE,
                confirmed_month="2026-11",
                verification_status=VerificationStatus.VERIFIED,
                verified_by="admin",
            ),
        ]
    )
    mapping_repo = InMemoryWorksheetMappingRepository()
    mapping_service = WorksheetMappingService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        sheets_reader=_FakeSheetsReader(),
    )

    at = AppTest.from_file(APP_PATH)
    at.session_state["worksheet_mapping_service_factory"] = lambda _settings: mapping_service
    at.run()

    at.text_input[0].input("MyAdminSecret99!")
    at.form_submit_button[0].click().run()
    at.sidebar.radio[0].set_value("2. Worksheet Mapping Confirmation").run()

    analyze_btn = [b for b in at.button if b.label == "Analyze Worksheets"][0]
    analyze_btn.click().run()

    bulk_btn = [b for b in at.button if b.label == "Confirm & Save All Worksheets"][0]
    bulk_btn.click().run()

    assert len(at.error) == 0
    assert any("Confirmed mapping for" in s.value for s in at.success)
    saved = mapping_repo.list_all()
    assert len(saved) == 1
    assert saved[0].verification_status == MappingVerificationStatus.CONFIRMED
