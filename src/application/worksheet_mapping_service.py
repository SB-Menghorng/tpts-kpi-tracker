"""Application service for Worksheet Mapping Confirmation and User-Guided Annotation."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Protocol

from src.infrastructure.kfp_worksheet_parser import (
    detect_default_column_mapping,
    extract_from_annotations,
    extract_teams_from_kpi_worksheet,
    is_kpi_worksheet,
    parse_unit_and_club_from_worksheet_name,
    suggest_team_blocks,
)
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.models.worksheet_mapping import (
    ColumnMapping,
    ExtractedTeamCriteriaGroup,
    MappingVerificationStatus,
    TeamRangeAnnotation,
    WorksheetMappingConfirmationRequest,
    WorksheetMappingRecord,
)
from src.repositories.source_registry_repository import SourceRegistryRepository
from src.repositories.worksheet_mapping_repository import WorksheetMappingRepository

logger = logging.getLogger(__name__)


class WorksheetReader(Protocol):
    """Protocol for read-only Google Sheet worksheet listing and reading."""

    def list_worksheets(self, spreadsheet_id: str) -> list[tuple[str, int]]:
        """Return `(title, gid)` pairs for all worksheets in `spreadsheet_id`."""

    def read_rows(self, spreadsheet_id: str, sheet_title: str) -> list[list[str]]:
        """Read all rows from `sheet_title` in `spreadsheet_id`."""


class WorksheetMappingService:
    """Orchestrates read-only worksheet preview, user-guided annotation, and confirmation."""

    def __init__(
        self,
        source_registry_repository: SourceRegistryRepository,
        mapping_repository: WorksheetMappingRepository,
        sheets_reader: WorksheetReader,
    ) -> None:
        self._source_repo = source_registry_repository
        self._mapping_repo = mapping_repository
        self._sheets = sheets_reader

    def list_verified_monthly_files(self) -> list[SourceFileRegistryRecord]:
        """Return only source files verified as Monthly KPI files."""
        all_files = self._source_repo.list_all()
        eligible = [
            record
            for record in all_files
            if record.verification_status == VerificationStatus.VERIFIED
            and record.confirmed_classification == FileClassification.MONTHLY_FILE
        ]
        return sorted(
            eligible,
            key=lambda r: (r.confirmed_month or "", r.file_name.lower()),
            reverse=True,
        )

    def load_persisted_mappings(
        self, file_id: str | None = None
    ) -> list[WorksheetMappingRecord]:
        """Load persisted worksheet mappings, optionally filtered by `file_id`."""
        records = self._mapping_repo.list_all()
        if file_id is not None:
            records = [r for r in records if r.file_id == file_id]
        return sorted(records, key=lambda r: (r.file_name.lower(), r.worksheet_name.lower()))

    def get_target_worksheet_name(self) -> str | None:
        """Return the resolved target worksheet name where mappings are stored."""
        return self._mapping_repo.get_target_worksheet_name()

    def get_target_sheet_gid(self) -> int | None:
        """Return the resolved target worksheet GID where mappings are stored."""
        return self._mapping_repo.get_target_sheet_gid()

    def preview_worksheet_rows(self, file_id: str, worksheet_name: str) -> list[list[str]]:
        """Read all rows of a worksheet in read-only mode for user inspection."""
        return self._sheets.read_rows(file_id, worksheet_name)

    @staticmethod
    def extract_annotated_data(
        rows: list[list[str]],
        annotations: list[TeamRangeAnnotation],
        column_mapping: ColumnMapping,
    ) -> list[ExtractedTeamCriteriaGroup]:
        """Extract teams and their KPI criteria from user-annotated rows and columns."""
        return extract_from_annotations(rows, annotations, column_mapping)

    def analyze_monthly_file(
        self,
        file_record: SourceFileRegistryRecord,
        now: datetime | None = None,
    ) -> list[WorksheetMappingRecord]:
        """Inspect KPI worksheets of a verified monthly file and extract <Unit> - <Club>."""
        if (
            file_record.verification_status != VerificationStatus.VERIFIED
            or file_record.confirmed_classification != FileClassification.MONTHLY_FILE
        ):
            raise ValueError(
                "Worksheet Mapping Confirmation only supports files verified as Monthly File."
            )

        current_time = now or datetime.now(UTC)
        worksheets = self._sheets.list_worksheets(file_record.file_id)
        existing_by_key = {
            r.mapping_key: r
            for r in self._mapping_repo.list_all()
            if r.file_id == file_record.file_id
        }

        results: list[WorksheetMappingRecord] = []
        for title, gid in worksheets:
            if title.strip().lower() in {"setting", "settings"}:
                continue

            rows = self._sheets.read_rows(file_record.file_id, title)
            if not is_kpi_worksheet(rows):
                continue

            rec_unit, rec_club = parse_unit_and_club_from_worksheet_name(title)
            default_col_map = detect_default_column_mapping(rows)
            suggested_blocks = suggest_team_blocks(rows)
            auto_groups: list[ExtractedTeamCriteriaGroup] = []
            if suggested_blocks:
                try:
                    auto_groups = extract_from_annotations(rows, suggested_blocks, default_col_map)
                except Exception as exc:
                    logger.warning("Auto-extraction skipped for %s: %s", title, exc)

            extracted_teams = (
                [g.team_name for g in auto_groups]
                if auto_groups
                else extract_teams_from_kpi_worksheet(rows)
            )
            worksheet_url = (
                f"https://docs.google.com/spreadsheets/d/{file_record.file_id}/edit#gid={gid}"
            )
            existing = existing_by_key.get((file_record.file_id, title))

            if existing is not None:
                results.append(
                    existing.model_copy(
                        update={
                            "file_name": file_record.file_name,
                            "reporting_month": file_record.confirmed_month,
                            "worksheet_gid": gid,
                            "worksheet_url": worksheet_url,
                            "recommended_unit": rec_unit,
                            "recommended_club": rec_club,
                            "extracted_teams": existing.extracted_teams or extracted_teams,
                            "annotations": existing.annotations or suggested_blocks,
                            "extracted_groups": existing.extracted_groups or auto_groups,
                            "updated_at": current_time,
                        }
                    )
                )
            else:
                results.append(
                    WorksheetMappingRecord(
                        file_id=file_record.file_id,
                        file_name=file_record.file_name,
                        reporting_month=file_record.confirmed_month,
                        worksheet_name=title,
                        worksheet_gid=gid,
                        worksheet_url=worksheet_url,
                        recommended_unit=rec_unit,
                        recommended_club=rec_club,
                        extracted_teams=extracted_teams,
                        confirmed_unit=rec_unit,
                        confirmed_club=rec_club,
                        confirmed_teams=list(extracted_teams),
                        column_mapping=default_col_map,
                        annotations=suggested_blocks,
                        extracted_groups=auto_groups,
                        verification_status=MappingVerificationStatus.PENDING,
                        updated_at=current_time,
                    )
                )

        return results

    def confirm_mappings(
        self,
        current_records: list[WorksheetMappingRecord],
        confirmations: list[WorksheetMappingConfirmationRequest],
        actor: str = "admin",
        now: datetime | None = None,
    ) -> list[WorksheetMappingRecord]:
        """Validate Admin confirmations and persist approved worksheet mappings."""
        current_time = now or datetime.now(UTC)
        records_by_key = {r.mapping_key: r for r in current_records}
        to_persist: list[WorksheetMappingRecord] = []

        for req in confirmations:
            if not req.confirm:
                continue
            base = records_by_key.get((req.file_id, req.worksheet_name))
            if base is None:
                raise ValueError(
                    f"Unknown worksheet mapping key: ({req.file_id}, {req.worksheet_name})"
                )

            groups = (
                req.extracted_groups if req.extracted_groups is not None else base.extracted_groups
            )
            teams = list(req.confirmed_teams)
            if not teams and groups:
                teams = [g.team_name for g in groups]

            confirmed_record = WorksheetMappingRecord(
                file_id=base.file_id,
                file_name=base.file_name,
                reporting_month=base.reporting_month,
                worksheet_name=base.worksheet_name,
                worksheet_gid=base.worksheet_gid,
                worksheet_url=base.worksheet_url,
                recommended_unit=base.recommended_unit,
                recommended_club=base.recommended_club,
                extracted_teams=list(base.extracted_teams) or list(teams),
                confirmed_unit=req.confirmed_unit,
                confirmed_club=req.confirmed_club,
                confirmed_teams=teams,
                column_mapping=req.column_mapping or base.column_mapping,
                annotations=(
                    req.annotations if req.annotations is not None else base.annotations
                ),
                extracted_groups=groups,
                verification_status=MappingVerificationStatus.CONFIRMED,
                confirmed_by=actor,
                confirmed_at=current_time,
                notes=req.notes.strip(),
                updated_at=current_time,
            )
            to_persist.append(confirmed_record)

        if not to_persist:
            return []

        return self._mapping_repo.upsert_many(to_persist)
