"""Streamlit AppTest UI tests for the Data Exploration & Verification page."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.application.exploration_service import DataExplorationService
from src.application.file_classifier import FileClassifier
from src.models.source_file import (
    DiscoveredDriveFile,
    FileClassification,
    VerificationStatus,
)
from src.repositories.source_registry_repository import InMemorySourceRegistryRepository

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class _FakeDrive:
    def __init__(self, files: list[DiscoveredDriveFile]) -> None:
        self._files = files

    def list_folder_files(self, folder_id: str) -> list[DiscoveredDriveFile]:
        return list(self._files)


def test_exploration_page_scan_review_and_confirm_workflow(monkeypatch) -> None:
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD", "MyAdminSecret99!")
    monkeypatch.setenv("TPTS_ADMIN_PASSWORD_HASH", "")
    monkeypatch.setenv("TPTS_GOOGLE_DRIVE_FOLDER_ID", "folder-1")
    monkeypatch.setenv("TPTS_REGISTRY_SPREADSHEET_ID", "registry-1")
    monkeypatch.setenv("TPTS_REGISTRY_SHEET_GID", "0")

    repo = InMemorySourceRegistryRepository()
    fake_drive = _FakeDrive(
        [
            DiscoveredDriveFile(
                file_id="drive-1",
                file_name="KFP Executive KPI Dashboard 2026 November",
                drive_url="https://docs.google.com/spreadsheets/d/drive-1/edit",
                folder_id="folder-1",
            ),
            DiscoveredDriveFile(
                file_id="drive-2",
                file_name="360_v2",
                drive_url="https://docs.google.com/spreadsheets/d/drive-2/edit",
                folder_id="folder-1",
            ),
        ]
    )
    fake_service = DataExplorationService(
        drive_client=fake_drive,
        registry_repository=repo,
        classifier=FileClassifier(),
    )

    at = AppTest.from_file(APP_PATH)
    at.session_state["exploration_service_factory"] = lambda _settings: fake_service
    at.run()

    # Sign in as single admin
    at.text_input[0].input("MyAdminSecret99!")
    at.form_submit_button[0].click().run()
    assert len(at.error) == 0

    # Click Scan Drive Folder
    scan_btn = [b for b in at.button if b.label == "Scan Drive Folder"][0]
    scan_btn.click().run()

    assert len(at.error) == 0
    assert any("KFP Executive KPI Dashboard 2026 November" in m.value for m in at.markdown)
    assert any("360_v2" in m.value for m in at.markdown)
    # New files must remain PENDING until Admin confirms
    assert repo.list_all() == []

    # Admin confirms both files (correcting drive-1 month to 2026-09)
    month_inputs = [ti for ti in at.text_input if "Month" in ti.label]
    month_inputs[0].input("2026-09")
    for cb in at.checkbox:
        cb.check()
    at.form_submit_button[0].click().run()

    assert len(at.error) == 0
    assert len(at.success) >= 1
    assert any("Verification saved:" in s.value for s in at.success)
    assert any("In-Memory Registry" in s.value for s in at.success)
    assert any("VERIFIED" in m.value for m in at.markdown)
    assert not any("PENDING" in m.value for m in at.markdown)
    saved = {r.file_id: r for r in repo.list_all()}
    assert len(saved) == 2
    assert saved["drive-1"].verification_status == VerificationStatus.VERIFIED
    assert saved["drive-1"].confirmed_classification == FileClassification.MONTHLY_FILE
    assert saved["drive-1"].confirmed_month == "2026-09"
    assert saved["drive-2"].verification_status == VerificationStatus.VERIFIED
    assert saved["drive-2"].confirmed_classification == FileClassification.METADATA_FILE
    assert saved["drive-2"].confirmed_month is None
