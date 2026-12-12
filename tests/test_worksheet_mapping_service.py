"""Unit and integration tests for WorksheetMappingService."""

from __future__ import annotations

import pytest

from src.application.worksheet_mapping_service import WorksheetMappingService
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.models.worksheet_mapping import (
    MappingVerificationStatus,
    WorksheetMappingConfirmationRequest,
)
from src.repositories.source_registry_repository import InMemorySourceRegistryRepository
from src.repositories.worksheet_mapping_repository import InMemoryWorksheetMappingRepository


class _FakeSheetsReader:
    def __init__(
        self,
        worksheets_by_file: dict[str, list[tuple[str, int]]],
        rows_by_tab: dict[tuple[str, str], list[list[str]]],
    ) -> None:
        self._worksheets_by_file = worksheets_by_file
        self._rows_by_tab = rows_by_tab

    def list_worksheets(self, spreadsheet_id: str) -> list[tuple[str, int]]:
        return self._worksheets_by_file.get(spreadsheet_id, [])

    def read_rows(self, spreadsheet_id: str, sheet_title: str) -> list[list[str]]:
        return self._rows_by_tab.get((spreadsheet_id, sheet_title), [])


def _make_monthly_record(
    file_id: str = "kpi-nov", name: str = "KFP 2026 Nov"
) -> SourceFileRegistryRecord:
    return SourceFileRegistryRecord(
        file_id=file_id,
        file_name=name,
        suggested_classification=FileClassification.MONTHLY_FILE,
        suggested_month="2026-11",
        confirmed_classification=FileClassification.MONTHLY_FILE,
        confirmed_month="2026-11",
        verification_status=VerificationStatus.VERIFIED,
        verified_by="admin",
    )


def test_list_verified_monthly_files_excludes_pending_and_non_monthly() -> None:
    source_repo = InMemorySourceRegistryRepository(
        [
            _make_monthly_record("monthly-verified", "KFP 2026 Nov"),
            SourceFileRegistryRecord(
                file_id="monthly-pending",
                file_name="KFP 2026 Dec",
                suggested_classification=FileClassification.MONTHLY_FILE,
                suggested_month="2026-12",
                verification_status=VerificationStatus.PENDING,
            ),
            SourceFileRegistryRecord(
                file_id="meta-verified",
                file_name="360_v2",
                confirmed_classification=FileClassification.METADATA_FILE,
                verification_status=VerificationStatus.VERIFIED,
                verified_by="admin",
            ),
            SourceFileRegistryRecord(
                file_id="other-verified",
                file_name="Backup File",
                confirmed_classification=FileClassification.OTHER_UNKNOWN,
                verification_status=VerificationStatus.VERIFIED,
                verified_by="admin",
            ),
        ]
    )
    service = WorksheetMappingService(
        source_registry_repository=source_repo,
        mapping_repository=InMemoryWorksheetMappingRepository(),
        sheets_reader=_FakeSheetsReader({}, {}),
    )

    eligible = service.list_verified_monthly_files()

    assert [f.file_id for f in eligible] == ["monthly-verified"]


def test_analyze_monthly_file_groups_multiple_teams_per_worksheet_and_never_auto_confirms() -> None:
    file_rec = _make_monthly_record("kpi-nov", "KFP 2026 Nov")
    source_repo = InMemorySourceRegistryRepository([file_rec])
    sheets = _FakeSheetsReader(
        worksheets_by_file={
            "kpi-nov": [
                ("Setting", 10),
                ("Production - Processing", 20),
                ("Overall Company KFP", 30),
            ]
        },
        rows_by_tab={
            ("kpi-nov", "Setting"): [
                ["Unit", "Club", "Team"],
                ["Operations", "Processing", "Peeling BC"],
                ["Operations", "Processing", "Soaking BC"],
            ],
            ("kpi-nov", "Production - Processing"): [
                [
                    "Item",
                    "Criteria",
                    "Target",
                    "Actual",
                    "Target Score",
                    "Actual Score",
                    "% Achieve",
                    "Weight",
                ],
                ["Peeling BC", "", "", "", "", "", "", ""],
                ["1", "Yield", "95%", "96%", "100", "100", "100%", "100%"],
                ["Soaking BC", "", "", "", "", "", "", ""],
                ["1", "Quality", "100%", "95%", "100", "95", "95%", "100%"],
            ],
            ("kpi-nov", "Overall Company KFP"): [
                ["No", "Date", "Product"],
                ["1", "2026-11-01", "Mango"],
            ],
        },
    )
    service = WorksheetMappingService(
        source_registry_repository=source_repo,
        mapping_repository=InMemoryWorksheetMappingRepository(),
        sheets_reader=sheets,
    )

    mappings = service.analyze_monthly_file(file_rec)

    assert len(mappings) == 1
    m = mappings[0]
    assert m.worksheet_name == "Production - Processing"
    assert m.worksheet_gid == 20
    assert m.recommended_unit == "Production"
    assert m.recommended_club == "Processing"
    assert m.extracted_teams == ["Peeling BC", "Soaking BC"]
    assert m.verification_status == MappingVerificationStatus.PENDING


def test_confirm_mappings_allows_correction_preserves_originals_and_persists_idempotently() -> None:
    file_rec = _make_monthly_record("kpi-nov", "KFP 2026 Nov")
    source_repo = InMemorySourceRegistryRepository([file_rec])
    mapping_repo = InMemoryWorksheetMappingRepository()
    sheets = _FakeSheetsReader(
        worksheets_by_file={"kpi-nov": [("Setting", 10), ("Production - Processing", 20)]},
        rows_by_tab={
            ("kpi-nov", "Setting"): [["Unit", "Club", "Team"], ["Ops", "Proc", "Team A"]],
            ("kpi-nov", "Production - Processing"): [
                ["Item", "Criteria", "Weight"],
                ["Team A", "", ""],
                ["1", "KPI 1", "100%"],
                ["Team B", "", ""],
                ["1", "KPI 2", "100%"],
            ],
        },
    )
    service = WorksheetMappingService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        sheets_reader=sheets,
    )
    analyzed = service.analyze_monthly_file(file_rec)

    with pytest.raises(ValueError, match="confirmed_unit"):
        service.confirm_mappings(
            analyzed,
            [
                WorksheetMappingConfirmationRequest(
                    file_id="kpi-nov",
                    worksheet_name="Production - Processing",
                    confirmed_unit="",
                    confirmed_club="Proc",
                    confirmed_teams=["Team A", "Team B"],
                    confirm=True,
                )
            ],
        )

    saved = service.confirm_mappings(
        analyzed,
        [
            WorksheetMappingConfirmationRequest(
                file_id="kpi-nov",
                worksheet_name="Production - Processing",
                confirmed_unit="Production",
                confirmed_club="Processing",
                confirmed_teams=["Team A", "Team B"],
                notes="Corrected unit/club",
                confirm=True,
            )
        ],
    )

    assert len(saved) == 1
    rec = saved[0]
    assert rec.verification_status == MappingVerificationStatus.CONFIRMED
    # Original extracted/recommended values preserved for audit
    assert rec.recommended_unit == "Production"
    assert rec.recommended_club == "Processing"
    assert rec.extracted_teams == ["Team A", "Team B"]
    # Admin-corrected values persisted
    assert rec.confirmed_unit == "Production"
    assert rec.confirmed_club == "Processing"
    assert rec.confirmed_teams == ["Team A", "Team B"]
    assert len(mapping_repo.list_all()) == 1
