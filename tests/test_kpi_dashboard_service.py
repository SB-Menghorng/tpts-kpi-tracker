"""Unit and integration tests for KPIDashboardService."""

from __future__ import annotations

from src.application.kpi_dashboard_service import KPIDashboardService
from src.models.kpi_dashboard import (
    CriteriaChangeStatus,
    IssueCategory,
    IssueType,
)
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


def _monthly_file(file_id: str, name: str, month: str) -> SourceFileRegistryRecord:
    return SourceFileRegistryRecord(
        file_id=file_id,
        file_name=name,
        confirmed_classification=FileClassification.MONTHLY_FILE,
        confirmed_month=month,
        verification_status=VerificationStatus.VERIFIED,
        verified_by="admin",
    )


def _confirmed_mapping(file_id: str, file_name: str, month: str) -> WorksheetMappingRecord:
    return WorksheetMappingRecord(
        file_id=file_id,
        file_name=file_name,
        reporting_month=month,
        worksheet_name="Production - Processing",
        worksheet_gid=20,
        recommended_unit="Production",
        recommended_club="Processing",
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


def test_dashboard_computes_setup_vs_actual_completion_and_separates_issues() -> None:
    source_repo = InMemorySourceRegistryRepository(
        [_monthly_file("f-dec", "KFP 2026 Dec", "2026-12")]
    )
    mapping_repo = InMemoryWorksheetMappingRepository(
        [_confirmed_mapping("f-dec", "KFP 2026 Dec", "2026-12")]
    )
    sheets = _FakeSheetsReader(
        worksheets_by_file={"f-dec": [("Production - Processing", 20)]},
        rows_by_tab={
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
                # Row 3: Setup complete (Target Score=5, Weight=60%), Actual Score complete (4)
                ["1", "Yield Rate", "95%", "96%", "5", "4", "", "60%"],
                # Row 4: Missing Weight & Missing Actual Score; Target Score=5
                ["2", "Safety", "0", "", "5", "", "", ""],
                ["", "TOTAL", "", "", "", "", "", "60%"],
            ]
        },
    )
    service = KPIDashboardService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        criteria_change_repository=InMemoryCriteriaChangeRepository(),
        sheets_reader=sheets,
    )

    snapshot = service.refresh_dashboard_data()

    assert len(snapshot.monthly_completions) == 1
    mc = snapshot.monthly_completions[0]
    assert mc.team_name == "Peeling BC"
    assert mc.total_criteria == 2
    assert mc.setup_completed_count == 1
    assert mc.actual_completed_count == 1
    assert mc.setup_completion_pct == 50.0
    assert mc.actual_completion_pct == 50.0
    assert mc.missing_setup_criteria == ["Safety"]
    assert mc.missing_actual_criteria == ["Safety"]

    incomplete = [i for i in snapshot.issues if i.issue_category == IssueCategory.INCOMPLETE_DATA]
    validation = [i for i in snapshot.issues if i.issue_category == IssueCategory.VALIDATION_ISSUE]
    assert {i.issue_type for i in incomplete} == {
        IssueType.MISSING_WEIGHT,
        IssueType.MISSING_ACTUAL_SCORE,
    }
    assert {i.issue_type for i in validation} == {IssueType.WEIGHT_SUM_NOT_100}


def test_dashboard_detects_monthly_criteria_changes_and_allows_admin_verification() -> None:
    source_repo = InMemorySourceRegistryRepository(
        [
            _monthly_file("f-nov", "KFP 2026 Nov", "2026-11"),
            _monthly_file("f-dec", "KFP 2026 Dec", "2026-12"),
        ]
    )
    # Both Nov and Dec must have explicitly confirmed mappings (no template reuse)
    mapping_repo = InMemoryWorksheetMappingRepository(
        [
            _confirmed_mapping("f-nov", "KFP 2026 Nov", "2026-11"),
            _confirmed_mapping("f-dec", "KFP 2026 Dec", "2026-12"),
        ]
    )
    sheets = _FakeSheetsReader(
        worksheets_by_file={
            "f-nov": [("Production - Processing", 20)],
            "f-dec": [("Production - Processing", 20)],
        },
        rows_by_tab={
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
                ["2", "New KPI", "0", "0", "5", "4", "", "50%"],
                ["", "TOTAL", "", "", "", "", "", "100%"],
            ],
        },
    )
    change_repo = InMemoryCriteriaChangeRepository()
    service = KPIDashboardService(
        source_registry_repository=source_repo,
        mapping_repository=mapping_repo,
        criteria_change_repository=change_repo,
        sheets_reader=sheets,
    )

    snapshot = service.refresh_dashboard_data()

    # Yearly rollup aggregates both months while preserving per-month snapshots
    assert len(snapshot.yearly_completions) == 1
    yc = snapshot.yearly_completions[0]
    assert yc.year == "2026"
    assert yc.months_tracked == 2
    assert yc.total_criteria == 4
    assert yc.setup_completion_pct == 100.0
    assert len(yc.monthly_records) == 2

    # Criteria change detected between 2026-11 and 2026-12
    assert len(snapshot.criteria_change_alerts) == 1
    alert = snapshot.criteria_change_alerts[0]
    assert alert.from_month == "2026-11"
    assert alert.to_month == "2026-12"
    assert alert.added_criteria == ["New KPI"]
    assert alert.removed_criteria == ["Old KPI"]
    assert alert.status == CriteriaChangeStatus.PENDING_REVIEW

    # Verify change as valid and confirm persistence + non-destructive refresh
    verified_alert = service.verify_criteria_change(alert, actor="admin", notes="Approved update")
    assert verified_alert.status == CriteriaChangeStatus.VERIFIED_VALID

    refreshed = service.refresh_dashboard_data()
    assert refreshed.criteria_change_alerts[0].status == CriteriaChangeStatus.VERIFIED_VALID
    # Step 1 and Step 2 confirmations remain untouched
    assert len(source_repo.list_all()) == 2
    assert len(mapping_repo.list_all()) == 2
