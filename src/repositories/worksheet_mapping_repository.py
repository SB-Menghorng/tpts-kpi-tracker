"""Repository abstraction and implementations for Worksheet Mapping Confirmation."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime

from src.infrastructure.sheets_client import GoogleSheetsClient
from src.models.worksheet_mapping import (
    ColumnMapping,
    ExtractedTeamCriteriaGroup,
    MappingVerificationStatus,
    TeamRangeAnnotation,
    WorksheetMappingRecord,
)

logger = logging.getLogger(__name__)

MAPPING_COLUMNS = [
    "file_id",
    "file_name",
    "reporting_month",
    "worksheet_name",
    "worksheet_gid",
    "worksheet_url",
    "recommended_unit",
    "recommended_club",
    "extracted_teams",
    "confirmed_unit",
    "confirmed_club",
    "confirmed_teams",
    "column_mapping_json",
    "annotations_json",
    "extracted_criteria_json",
    "verification_status",
    "confirmed_by",
    "confirmed_at",
    "notes",
    "updated_at",
]


def _parse_dt(value: str) -> datetime | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        logger.warning("Invalid ISO timestamp in worksheet mapping row: %r", cleaned)
        return None


def _format_dt(value: datetime | None) -> str:
    return value.isoformat() if value is not None else ""


def _parse_teams(raw: str) -> list[str]:
    cleaned = raw.strip()
    if not cleaned:
        return []
    if cleaned.startswith("["):
        try:
            loaded = json.loads(cleaned)
            if isinstance(loaded, list):
                return [str(item).strip() for item in loaded if str(item).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in cleaned.split(",") if part.strip()]


def mapping_to_row(
    record: WorksheetMappingRecord,
    headers: list[str] | None = None,
) -> list[str]:
    """Serialize a `WorksheetMappingRecord` aligned to `headers` (or `MAPPING_COLUMNS`)."""
    field_map = {
        "file_id": record.file_id,
        "file_name": record.file_name,
        "reporting_month": record.reporting_month or "",
        "worksheet_name": record.worksheet_name,
        "worksheet_gid": str(record.worksheet_gid),
        "worksheet_url": record.worksheet_url,
        "recommended_unit": record.recommended_unit,
        "recommended_club": record.recommended_club,
        "extracted_teams": json.dumps(record.extracted_teams, ensure_ascii=False),
        "confirmed_unit": record.confirmed_unit,
        "confirmed_club": record.confirmed_club,
        "confirmed_teams": json.dumps(record.confirmed_teams, ensure_ascii=False),
        "column_mapping_json": record.column_mapping.model_dump_json(),
        "annotations_json": json.dumps(
            [a.model_dump() for a in record.annotations], ensure_ascii=False
        ),
        "extracted_criteria_json": json.dumps(
            [g.model_dump() for g in record.extracted_groups], ensure_ascii=False
        ),
        "verification_status": record.verification_status.value,
        "confirmed_by": record.confirmed_by or "",
        "confirmed_at": _format_dt(record.confirmed_at),
        "notes": record.notes,
        "updated_at": _format_dt(record.updated_at),
    }
    target_headers = headers or MAPPING_COLUMNS
    return [field_map.get(col, "") for col in target_headers]


def row_to_mapping(headers: list[str], row: list[str]) -> WorksheetMappingRecord:
    """Deserialize a spreadsheet row into a `WorksheetMappingRecord`."""
    data = {
        headers[idx]: (row[idx] if idx < len(row) else "")
        for idx in range(len(headers))
    }
    file_id = data.get("file_id", "").strip()
    file_name = data.get("file_name", "").strip()
    worksheet_name = data.get("worksheet_name", "").strip()
    if not file_id or not file_name or not worksheet_name:
        raise ValueError("Worksheet mapping row missing required file_id, file_name, or worksheet.")

    gid_raw = data.get("worksheet_gid", "").strip()
    try:
        worksheet_gid = max(0, int(gid_raw)) if gid_raw else 0
    except ValueError:
        worksheet_gid = 0

    status_raw = data.get("verification_status", "").strip()
    try:
        status = (
            MappingVerificationStatus(status_raw)
            if status_raw
            else MappingVerificationStatus.PENDING
        )
    except ValueError:
        status = MappingVerificationStatus.PENDING

    col_map_raw = data.get("column_mapping_json", "").strip()
    column_mapping = (
        ColumnMapping.model_validate_json(col_map_raw) if col_map_raw else ColumnMapping()
    )
    ann_raw = data.get("annotations_json", "").strip()
    annotations = (
        [TeamRangeAnnotation.model_validate(item) for item in json.loads(ann_raw)]
        if ann_raw
        else []
    )
    groups_raw = data.get("extracted_criteria_json", "").strip()
    extracted_groups = (
        [ExtractedTeamCriteriaGroup.model_validate(item) for item in json.loads(groups_raw)]
        if groups_raw
        else []
    )

    return WorksheetMappingRecord(
        file_id=file_id,
        file_name=file_name,
        reporting_month=data.get("reporting_month", "").strip() or None,
        worksheet_name=worksheet_name,
        worksheet_gid=worksheet_gid,
        worksheet_url=data.get("worksheet_url", "").strip(),
        recommended_unit=data.get("recommended_unit", "").strip(),
        recommended_club=data.get("recommended_club", "").strip(),
        extracted_teams=_parse_teams(data.get("extracted_teams", "")),
        confirmed_unit=data.get("confirmed_unit", "").strip(),
        confirmed_club=data.get("confirmed_club", "").strip(),
        confirmed_teams=_parse_teams(data.get("confirmed_teams", "")),
        column_mapping=column_mapping,
        annotations=annotations,
        extracted_groups=extracted_groups,
        verification_status=status,
        confirmed_by=data.get("confirmed_by", "").strip() or None,
        confirmed_at=_parse_dt(data.get("confirmed_at", "")),
        notes=data.get("notes", "").strip(),
        updated_at=_parse_dt(data.get("updated_at", "")),
    )


class WorksheetMappingRepository(ABC):
    """Persistence contract for confirmed worksheet organizational mappings."""

    def get_target_worksheet_name(self) -> str | None:
        """Return the target worksheet name where mappings are persisted."""
        return None

    def get_target_sheet_gid(self) -> int | None:
        """Return the target worksheet GID where mappings are persisted."""
        return None

    @abstractmethod
    def list_all(self) -> list[WorksheetMappingRecord]:
        """Return all persisted worksheet mapping records."""

    @abstractmethod
    def upsert_many(
        self, records: list[WorksheetMappingRecord]
    ) -> list[WorksheetMappingRecord]:
        """Insert or update mapping records keyed by `(file_id, worksheet_name)`."""


class InMemoryWorksheetMappingRepository(WorksheetMappingRepository):
    """In-memory repository used for unit tests and offline verification."""

    def __init__(self, initial: list[WorksheetMappingRecord] | None = None) -> None:
        self._records: dict[tuple[str, str], WorksheetMappingRecord] = {
            r.mapping_key: r.model_copy(deep=True) for r in (initial or [])
        }

    def get_target_worksheet_name(self) -> str | None:
        return "In-Memory Worksheet Mappings"

    def list_all(self) -> list[WorksheetMappingRecord]:
        return [r.model_copy(deep=True) for r in self._records.values()]

    def upsert_many(
        self, records: list[WorksheetMappingRecord]
    ) -> list[WorksheetMappingRecord]:
        for record in records:
            self._records[record.mapping_key] = record.model_copy(deep=True)
        return [r.model_copy(deep=True) for r in records]


class GoogleSheetsWorksheetMappingRepository(WorksheetMappingRepository):
    """Google Sheets repository persisting worksheet mappings to a dedicated tab."""

    def __init__(
        self,
        sheets_client: GoogleSheetsClient,
        spreadsheet_id: str,
        sheet_name: str = "worksheet_mapping_registry",
    ) -> None:
        self._client = sheets_client
        self._spreadsheet_id = spreadsheet_id
        self._sheet_name = sheet_name
        self._resolved_title: str | None = None
        self._resolved_gid: int | None = None

    def _resolve_worksheet(self) -> tuple[str, int]:
        if self._resolved_title is None or self._resolved_gid is None:
            title, gid = self._client.resolve_or_create_worksheet(
                self._spreadsheet_id,
                preferred_title=self._sheet_name,
                fallback_gid=None,
                headers=MAPPING_COLUMNS,
            )
            self._resolved_title = title
            self._resolved_gid = gid
        return self._resolved_title, self._resolved_gid

    def get_target_worksheet_name(self) -> str | None:
        title, _ = self._resolve_worksheet()
        return title

    def get_target_sheet_gid(self) -> int | None:
        _, gid = self._resolve_worksheet()
        return gid

    def list_all(self) -> list[WorksheetMappingRecord]:
        title, _ = self._resolve_worksheet()
        rows = self._client.read_rows(self._spreadsheet_id, title)
        if not rows:
            return []
        headers = [h.strip() for h in rows[0]]
        if "file_id" not in headers or "worksheet_name" not in headers:
            return []

        records: list[WorksheetMappingRecord] = []
        for row_num, row in enumerate(rows[1:], start=2):
            if not any(cell.strip() for cell in row):
                continue
            try:
                records.append(row_to_mapping(headers, row))
            except Exception as exc:
                logger.warning(
                    "Skipping invalid row %d in worksheet %r: %s",
                    row_num,
                    title,
                    exc,
                )
        return records

    def upsert_many(
        self, records: list[WorksheetMappingRecord]
    ) -> list[WorksheetMappingRecord]:
        if not records:
            return []
        title, _ = self._resolve_worksheet()
        existing_rows = self._client.read_rows(self._spreadsheet_id, title)

        if not existing_rows:
            self._client.write_rows(self._spreadsheet_id, title, 1, [MAPPING_COLUMNS])
            headers = MAPPING_COLUMNS
            row_index_by_key: dict[tuple[str, str], int] = {}
        else:
            headers = [h.strip() for h in existing_rows[0]]
            if "file_id" not in headers or "worksheet_name" not in headers:
                self._client.write_rows(self._spreadsheet_id, title, 1, [MAPPING_COLUMNS])
                headers = MAPPING_COLUMNS
                row_index_by_key = {}
            else:
                file_id_col = headers.index("file_id")
                ws_col = headers.index("worksheet_name")
                row_index_by_key = {}
                for idx, row in enumerate(existing_rows[1:]):
                    fid = row[file_id_col].strip() if file_id_col < len(row) else ""
                    wname = row[ws_col].strip() if ws_col < len(row) else ""
                    if fid and wname:
                        row_index_by_key[(fid, wname)] = idx + 2

        rows_to_append: list[list[str]] = []
        for record in records:
            serialized = mapping_to_row(record, headers=headers)
            existing_row_num = row_index_by_key.get(record.mapping_key)
            if existing_row_num is not None:
                self._client.write_rows(
                    self._spreadsheet_id, title, existing_row_num, [serialized]
                )
            else:
                rows_to_append.append(serialized)

        if rows_to_append:
            self._client.append_rows(self._spreadsheet_id, title, rows_to_append)

        return [r.model_copy(deep=True) for r in records]
