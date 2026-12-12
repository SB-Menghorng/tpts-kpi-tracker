"""Repository for persisting Admin verification of monthly KPI criteria changes."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime

from src.infrastructure.sheets_client import GoogleSheetsClient
from src.models.kpi_dashboard import CriteriaChangeAlert, CriteriaChangeStatus

logger = logging.getLogger(__name__)

CRITERIA_CHANGE_COLUMNS = [
    "team_name",
    "unit",
    "club",
    "from_month",
    "to_month",
    "added_criteria_json",
    "removed_criteria_json",
    "status",
    "verified_by",
    "verified_at",
    "notes",
]


def _parse_dt(value: str) -> datetime | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return datetime.fromisoformat(cleaned)
    except ValueError:
        return None


def _parse_list(raw: str) -> list[str]:
    cleaned = raw.strip()
    if not cleaned:
        return []
    if cleaned.startswith("["):
        try:
            loaded = json.loads(cleaned)
            if isinstance(loaded, list):
                return [str(x).strip() for x in loaded if str(x).strip()]
        except json.JSONDecodeError:
            pass
    return [part.strip() for part in cleaned.split(",") if part.strip()]


def change_to_row(alert: CriteriaChangeAlert, headers: list[str] | None = None) -> list[str]:
    """Serialize a `CriteriaChangeAlert` aligned to `headers`."""
    field_map = {
        "team_name": alert.team_name,
        "unit": alert.unit,
        "club": alert.club,
        "from_month": alert.from_month,
        "to_month": alert.to_month,
        "added_criteria_json": json.dumps(alert.added_criteria, ensure_ascii=False),
        "removed_criteria_json": json.dumps(alert.removed_criteria, ensure_ascii=False),
        "status": alert.status.value,
        "verified_by": alert.verified_by or "",
        "verified_at": alert.verified_at.isoformat() if alert.verified_at else "",
        "notes": alert.notes,
    }
    target_headers = headers or CRITERIA_CHANGE_COLUMNS
    return [field_map.get(col, "") for col in target_headers]


def row_to_change(headers: list[str], row: list[str]) -> CriteriaChangeAlert:
    """Deserialize a spreadsheet row into a `CriteriaChangeAlert`."""
    data = {
        headers[idx]: (row[idx] if idx < len(row) else "")
        for idx in range(len(headers))
    }
    team_name = data.get("team_name", "").strip()
    from_month = data.get("from_month", "").strip()
    to_month = data.get("to_month", "").strip()
    if not team_name or not from_month or not to_month:
        raise ValueError("Criteria change row missing team_name, from_month, or to_month.")

    status_raw = data.get("status", "").strip()
    try:
        status = (
            CriteriaChangeStatus(status_raw)
            if status_raw
            else CriteriaChangeStatus.PENDING_REVIEW
        )
    except ValueError:
        status = CriteriaChangeStatus.PENDING_REVIEW

    return CriteriaChangeAlert(
        team_name=team_name,
        unit=data.get("unit", "").strip(),
        club=data.get("club", "").strip(),
        from_month=from_month,
        to_month=to_month,
        added_criteria=_parse_list(data.get("added_criteria_json", "")),
        removed_criteria=_parse_list(data.get("removed_criteria_json", "")),
        status=status,
        verified_by=data.get("verified_by", "").strip() or None,
        verified_at=_parse_dt(data.get("verified_at", "")),
        notes=data.get("notes", "").strip(),
    )


class CriteriaChangeRepository(ABC):
    """Persistence contract for cross-month KPI criteria change verifications."""

    @abstractmethod
    def list_all(self) -> list[CriteriaChangeAlert]:
        """Return all persisted criteria change verification records."""

    @abstractmethod
    def upsert(self, alert: CriteriaChangeAlert) -> CriteriaChangeAlert:
        """Insert or update a criteria change verification keyed by `(team, from, to)`."""


class InMemoryCriteriaChangeRepository(CriteriaChangeRepository):
    """In-memory repository used for unit tests and offline verification."""

    def __init__(self, initial: list[CriteriaChangeAlert] | None = None) -> None:
        self._records: dict[tuple[str, str, str], CriteriaChangeAlert] = {
            r.change_key: r.model_copy(deep=True) for r in (initial or [])
        }

    def list_all(self) -> list[CriteriaChangeAlert]:
        return [r.model_copy(deep=True) for r in self._records.values()]

    def upsert(self, alert: CriteriaChangeAlert) -> CriteriaChangeAlert:
        self._records[alert.change_key] = alert.model_copy(deep=True)
        return alert.model_copy(deep=True)


class GoogleSheetsCriteriaChangeRepository(CriteriaChangeRepository):
    """Google Sheets repository persisting criteria change verifications."""

    def __init__(
        self,
        sheets_client: GoogleSheetsClient,
        spreadsheet_id: str,
        sheet_name: str = "criteria_change_verifications",
    ) -> None:
        self._client = sheets_client
        self._spreadsheet_id = spreadsheet_id
        self._sheet_name = sheet_name
        self._resolved_title: str | None = None

    def _get_title(self) -> str:
        if self._resolved_title is None:
            title, _ = self._client.resolve_or_create_worksheet(
                self._spreadsheet_id,
                preferred_title=self._sheet_name,
                fallback_gid=None,
                headers=CRITERIA_CHANGE_COLUMNS,
            )
            self._resolved_title = title
        return self._resolved_title

    def list_all(self) -> list[CriteriaChangeAlert]:
        title = self._get_title()
        rows = self._client.read_rows(self._spreadsheet_id, title)
        if not rows:
            return []
        headers = [h.strip() for h in rows[0]]
        if "team_name" not in headers:
            return []
        records: list[CriteriaChangeAlert] = []
        for row_num, row in enumerate(rows[1:], start=2):
            if not any(c.strip() for c in row):
                continue
            try:
                records.append(row_to_change(headers, row))
            except Exception as exc:
                logger.warning("Skipping invalid criteria change row %d: %s", row_num, exc)
        return records

    def upsert(self, alert: CriteriaChangeAlert) -> CriteriaChangeAlert:
        title = self._get_title()
        rows = self._client.read_rows(self._spreadsheet_id, title)
        if not rows:
            self._client.write_rows(self._spreadsheet_id, title, 1, [CRITERIA_CHANGE_COLUMNS])
            headers = CRITERIA_CHANGE_COLUMNS
            row_index_by_key: dict[tuple[str, str, str], int] = {}
        else:
            headers = [h.strip() for h in rows[0]]
            t_col = headers.index("team_name")
            f_col = headers.index("from_month")
            to_col = headers.index("to_month")
            row_index_by_key = {}
            for idx, row in enumerate(rows[1:]):
                t_val = row[t_col].strip().lower() if t_col < len(row) else ""
                f_val = row[f_col].strip() if f_col < len(row) else ""
                to_val = row[to_col].strip() if to_col < len(row) else ""
                if t_val and f_val and to_val:
                    row_index_by_key[(t_val, f_val, to_val)] = idx + 2

        serialized = change_to_row(alert, headers=headers)
        existing_row = row_index_by_key.get(alert.change_key)
        if existing_row is not None:
            self._client.write_rows(self._spreadsheet_id, title, existing_row, [serialized])
        else:
            self._client.append_rows(self._spreadsheet_id, title, [serialized])
        return alert.model_copy(deep=True)
