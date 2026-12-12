"""Repository abstraction and implementations for the Source File Registry."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime
from enum import StrEnum
from typing import TypeVar

from src.infrastructure.sheets_client import GoogleSheetsClient
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)

logger = logging.getLogger(__name__)

_EnumT = TypeVar("_EnumT", bound=StrEnum)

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
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        logger.warning("Invalid ISO timestamp in registry row: %r", cleaned)
        return None


def _format_dt(value: datetime | None) -> str:
    return value.isoformat() if value is not None else ""


def _normalize_month_cell(raw_value: str) -> str | None:
    """Normalize YYYY-MM or Google Sheets auto-formatted date strings (e.g. 12/1/2026)."""
    cleaned = raw_value.strip()
    if not cleaned:
        return None
    for fmt in ("%Y-%m", "%m/%d/%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(cleaned, fmt)
            return f"{parsed.year:04d}-{parsed.month:02d}"
        except ValueError:
            continue
    return cleaned


def _parse_enum(
    enum_cls: type[_EnumT],
    raw_value: str,
    default: _EnumT | None,
    field_name: str,
) -> _EnumT | None:
    cleaned = raw_value.strip()
    if not cleaned:
        return default
    try:
        return enum_cls(cleaned)
    except ValueError:
        logger.warning(
            "Invalid %s value %r in registry row; falling back to %r.",
            field_name,
            cleaned,
            default,
        )
        return default


def record_to_row(
    record: SourceFileRegistryRecord,
    headers: list[str] | None = None,
) -> list[str]:
    """Serialize a `SourceFileRegistryRecord` aligned to `headers` (or `REGISTRY_COLUMNS`)."""
    field_map = {
        "file_id": record.file_id,
        "file_name": record.file_name,
        "mime_type": record.mime_type,
        "drive_url": record.drive_url,
        "folder_id": record.folder_id,
        "suggested_classification": record.suggested_classification.value,
        "suggested_month": record.suggested_month or "",
        "detection_reason": record.detection_reason,
        "confirmed_classification": (
            record.confirmed_classification.value if record.confirmed_classification else ""
        ),
        "confirmed_month": record.confirmed_month or "",
        "verification_status": record.verification_status.value,
        "verified_by": record.verified_by or "",
        "verified_at": _format_dt(record.verified_at),
        "notes": record.notes,
        "discovered_at": _format_dt(record.discovered_at),
        "updated_at": _format_dt(record.updated_at),
    }
    target_headers = headers or REGISTRY_COLUMNS
    return [field_map.get(col, "") for col in target_headers]


def row_to_record(headers: list[str], row: list[str]) -> SourceFileRegistryRecord:
    """Deserialize a spreadsheet row into a `SourceFileRegistryRecord` defensively."""
    data = {
        headers[idx]: (row[idx] if idx < len(row) else "")
        for idx in range(len(headers))
    }
    file_id = data.get("file_id", "").strip()
    file_name = data.get("file_name", "").strip()
    if not file_id or not file_name:
        raise ValueError("Registry row missing required file_id or file_name.")

    suggested_cls = _parse_enum(
        FileClassification,
        data.get("suggested_classification", ""),
        FileClassification.OTHER_UNKNOWN,
        "suggested_classification",
    )
    confirmed_cls = _parse_enum(
        FileClassification,
        data.get("confirmed_classification", ""),
        None,
        "confirmed_classification",
    )
    status = _parse_enum(
        VerificationStatus,
        data.get("verification_status", ""),
        VerificationStatus.PENDING,
        "verification_status",
    )
    if status == VerificationStatus.VERIFIED and confirmed_cls is None:
        logger.warning(
            "Registry row %s marked VERIFIED without valid confirmed_classification; "
            "downgrading to PENDING.",
            file_id,
        )
        status = VerificationStatus.PENDING

    return SourceFileRegistryRecord(
        file_id=file_id,
        file_name=file_name,
        mime_type=data.get("mime_type", "").strip(),
        drive_url=data.get("drive_url", "").strip(),
        folder_id=data.get("folder_id", "").strip(),
        suggested_classification=suggested_cls or FileClassification.OTHER_UNKNOWN,
        suggested_month=_normalize_month_cell(data.get("suggested_month", "")),
        detection_reason=data.get("detection_reason", "").strip(),
        confirmed_classification=confirmed_cls,
        confirmed_month=_normalize_month_cell(data.get("confirmed_month", "")),
        verification_status=status or VerificationStatus.PENDING,
        verified_by=data.get("verified_by", "").strip() or None,
        verified_at=_parse_dt(data.get("verified_at", "")),
        notes=data.get("notes", "").strip(),
        discovered_at=_parse_dt(data.get("discovered_at", "")),
        updated_at=_parse_dt(data.get("updated_at", "")),
    )


class SourceRegistryRepository(ABC):
    """Persistence contract for verified and pending source file registry records."""

    def get_target_worksheet_name(self) -> str | None:
        """Return the target worksheet name if backed by a spreadsheet."""
        return None

    def get_target_sheet_gid(self) -> int | None:
        """Return the resolved target worksheet GID if backed by a spreadsheet."""
        return None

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

    def get_target_worksheet_name(self) -> str | None:
        return "In-Memory Registry"

    def list_all(self) -> list[SourceFileRegistryRecord]:
        return [r.model_copy(deep=True) for r in self._records.values()]

    def upsert_many(
        self, records: list[SourceFileRegistryRecord]
    ) -> list[SourceFileRegistryRecord]:
        for record in records:
            self._records[record.file_id] = record.model_copy(deep=True)
        return [r.model_copy(deep=True) for r in records]


class GoogleSheetsSourceRegistryRepository(SourceRegistryRepository):
    """Google Sheets repository targeting a worksheet by title with optional GID fallback."""

    def __init__(
        self,
        sheets_client: GoogleSheetsClient,
        spreadsheet_id: str,
        sheet_gid: int = 0,
        sheet_name: str = "source_file_registry",
    ) -> None:
        self._client = sheets_client
        self._spreadsheet_id = spreadsheet_id
        self._sheet_gid = sheet_gid
        self._sheet_name = sheet_name
        self._resolved_title: str | None = None
        self._resolved_gid: int | None = None

    def _resolve_worksheet(self) -> tuple[str, int]:
        if self._resolved_title is None or self._resolved_gid is None:
            title, gid = self._client.resolve_or_create_worksheet(
                self._spreadsheet_id,
                preferred_title=self._sheet_name,
                fallback_gid=self._sheet_gid,
                headers=REGISTRY_COLUMNS,
            )
            self._resolved_title = title
            self._resolved_gid = gid
        return self._resolved_title, self._resolved_gid

    def _get_sheet_title(self) -> str:
        title, _ = self._resolve_worksheet()
        return title

    def get_target_worksheet_name(self) -> str | None:
        title, _ = self._resolve_worksheet()
        return title

    def get_target_sheet_gid(self) -> int | None:
        _, gid = self._resolve_worksheet()
        return gid

    def list_all(self) -> list[SourceFileRegistryRecord]:
        title = self._get_sheet_title()
        rows = self._client.read_rows(self._spreadsheet_id, title)
        if not rows:
            return []
        headers = [h.strip() for h in rows[0]]
        if "file_id" not in headers:
            logger.warning(
                "Worksheet %r does not contain 'file_id' header; returning empty registry.",
                title,
            )
            return []
        records: list[SourceFileRegistryRecord] = []
        for row_num, row in enumerate(rows[1:], start=2):
            if not any(cell.strip() for cell in row):
                continue
            try:
                records.append(row_to_record(headers, row))
            except Exception as exc:
                logger.warning(
                    "Skipping invalid or legacy row %d in worksheet %r: %s",
                    row_num,
                    title,
                    exc,
                )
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
            serialized = record_to_row(record, headers=headers)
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
