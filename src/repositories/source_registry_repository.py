"""Repository abstraction and implementations for the Source File Registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from src.infrastructure.sheets_client import GoogleSheetsClient
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)

REGISTRY_COLUMNS = [
    "file_id",
    "file_name",
    "mime_type",
    "drive_url",
    "folder_id",
    "suggested_classification",
    "suggested_month",
    "detection_reason",
    "confirmed_classification",
    "confirmed_month",
    "verification_status",
    "verified_by",
    "verified_at",
    "notes",
    "discovered_at",
    "updated_at",
]


def _parse_dt(value: str) -> datetime | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    return datetime.fromisoformat(cleaned)


def _format_dt(value: datetime | None) -> str:
    return value.isoformat() if value is not None else ""


def record_to_row(record: SourceFileRegistryRecord) -> list[str]:
    """Serialize a `SourceFileRegistryRecord` to an ordered spreadsheet row."""
    return [
        record.file_id,
        record.file_name,
        record.mime_type,
        record.drive_url,
        record.folder_id,
        record.suggested_classification.value,
        record.suggested_month or "",
        record.detection_reason,
        record.confirmed_classification.value if record.confirmed_classification else "",
        record.confirmed_month or "",
        record.verification_status.value,
        record.verified_by or "",
        _format_dt(record.verified_at),
        record.notes,
        _format_dt(record.discovered_at),
        _format_dt(record.updated_at),
    ]


def row_to_record(headers: list[str], row: list[str]) -> SourceFileRegistryRecord:
    """Deserialize a spreadsheet row into a `SourceFileRegistryRecord`."""
    data = {
        headers[idx]: (row[idx] if idx < len(row) else "")
        for idx in range(len(headers))
    }
    confirmed_cls_raw = data.get("confirmed_classification", "").strip()
    suggested_cls_raw = data.get("suggested_classification", "").strip()
    status_raw = data.get("verification_status", "").strip()

    return SourceFileRegistryRecord(
        file_id=data["file_id"].strip(),
        file_name=data["file_name"].strip(),
        mime_type=data.get("mime_type", "").strip(),
        drive_url=data.get("drive_url", "").strip(),
        folder_id=data.get("folder_id", "").strip(),
        suggested_classification=(
            FileClassification(suggested_cls_raw)
            if suggested_cls_raw
            else FileClassification.OTHER_UNKNOWN
        ),
        suggested_month=data.get("suggested_month", "").strip() or None,
        detection_reason=data.get("detection_reason", "").strip(),
        confirmed_classification=(
            FileClassification(confirmed_cls_raw) if confirmed_cls_raw else None
        ),
        confirmed_month=data.get("confirmed_month", "").strip() or None,
        verification_status=(
            VerificationStatus(status_raw) if status_raw else VerificationStatus.PENDING
        ),
        verified_by=data.get("verified_by", "").strip() or None,
        verified_at=_parse_dt(data.get("verified_at", "")),
        notes=data.get("notes", "").strip(),
        discovered_at=_parse_dt(data.get("discovered_at", "")),
        updated_at=_parse_dt(data.get("updated_at", "")),
    )


class SourceRegistryRepository(ABC):
    """Persistence contract for verified and pending source file registry records."""

    @abstractmethod
    def list_all(self) -> list[SourceFileRegistryRecord]:
        """Return all persisted source file registry records."""

    @abstractmethod
    def upsert_many(
        self, records: list[SourceFileRegistryRecord]
    ) -> list[SourceFileRegistryRecord]:
        """Insert or update records keyed by `file_id`."""


class InMemorySourceRegistryRepository(SourceRegistryRepository):
    """In-memory repository used for unit tests and offline verification."""

    def __init__(self, initial: list[SourceFileRegistryRecord] | None = None) -> None:
        self._records: dict[str, SourceFileRegistryRecord] = {
            r.file_id: r.model_copy(deep=True) for r in (initial or [])
        }

    def list_all(self) -> list[SourceFileRegistryRecord]:
        return [r.model_copy(deep=True) for r in self._records.values()]

    def upsert_many(
        self, records: list[SourceFileRegistryRecord]
    ) -> list[SourceFileRegistryRecord]:
        for record in records:
            self._records[record.file_id] = record.model_copy(deep=True)
        return [r.model_copy(deep=True) for r in records]


class GoogleSheetsSourceRegistryRepository(SourceRegistryRepository):
    """Google Sheets-backed repository targeting a specific spreadsheet and GID."""

    def __init__(
        self,
        sheets_client: GoogleSheetsClient,
        spreadsheet_id: str,
        sheet_gid: int,
    ) -> None:
        self._client = sheets_client
        self._spreadsheet_id = spreadsheet_id
        self._sheet_gid = sheet_gid
        self._sheet_title: str | None = None

    def _get_sheet_title(self) -> str:
        if self._sheet_title is None:
            self._sheet_title = self._client.resolve_sheet_title_by_gid(
                self._spreadsheet_id, self._sheet_gid
            )
        return self._sheet_title

    def list_all(self) -> list[SourceFileRegistryRecord]:
        title = self._get_sheet_title()
        rows = self._client.read_rows(self._spreadsheet_id, title)
        if not rows:
            return []
        headers = [h.strip() for h in rows[0]]
        if "file_id" not in headers:
            return []
        records: list[SourceFileRegistryRecord] = []
        for row in rows[1:]:
            if not any(cell.strip() for cell in row):
                continue
            records.append(row_to_record(headers, row))
        return records

    def upsert_many(
        self, records: list[SourceFileRegistryRecord]
    ) -> list[SourceFileRegistryRecord]:
        if not records:
            return []
        title = self._get_sheet_title()
        existing_rows = self._client.read_rows(self._spreadsheet_id, title)

        if not existing_rows:
            self._client.write_rows(self._spreadsheet_id, title, 1, [REGISTRY_COLUMNS])
            headers = REGISTRY_COLUMNS
            row_index_by_id: dict[str, int] = {}
        else:
            headers = [h.strip() for h in existing_rows[0]]
            if "file_id" not in headers:
                self._client.write_rows(self._spreadsheet_id, title, 1, [REGISTRY_COLUMNS])
                headers = REGISTRY_COLUMNS
                row_index_by_id = {}
            else:
                file_id_col = headers.index("file_id")
                row_index_by_id = {
                    row[file_id_col].strip(): idx + 2
                    for idx, row in enumerate(existing_rows[1:])
                    if file_id_col < len(row) and row[file_id_col].strip()
                }

        rows_to_append: list[list[str]] = []
        for record in records:
            serialized = record_to_row(record)
            existing_row_num = row_index_by_id.get(record.file_id)
            if existing_row_num is not None:
                self._client.write_rows(
                    self._spreadsheet_id, title, existing_row_num, [serialized]
                )
            else:
                rows_to_append.append(serialized)

        if rows_to_append:
            self._client.append_rows(self._spreadsheet_id, title, rows_to_append)

        return [r.model_copy(deep=True) for r in records]
