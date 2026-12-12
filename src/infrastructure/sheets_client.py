"""Google Sheets client for read-only tab inspection and registry persistence."""

from __future__ import annotations

from typing import Any

from googleapiclient.discovery import build

from config.settings import AppSettings
from src.infrastructure.google_credentials import load_service_account_credentials

SHEETS_READWRITE_SCOPE = "https://www.googleapis.com/auth/spreadsheets"


class GoogleSheetsClient:
    """Thin Google Sheets API v4 wrapper for GID resolution, reading, and row updates."""

    SCOPES = (SHEETS_READWRITE_SCOPE,)

    def __init__(self, service: Any) -> None:
        self._service = service

    @classmethod
    def from_settings(cls, settings: AppSettings) -> GoogleSheetsClient:
        """Build a GoogleSheetsClient using configured service-account credentials."""
        creds = load_service_account_credentials(settings, cls.SCOPES)
        service = build("sheets", "v4", credentials=creds, cache_discovery=False)
        return cls(service)

    def get_sheet_titles(self, spreadsheet_id: str) -> list[str]:
        """Return worksheet titles of a spreadsheet in read-only metadata mode."""
        meta = (
            self._service.spreadsheets()
            .get(spreadsheetId=spreadsheet_id, fields="sheets(properties(title))")
            .execute()
        )
        return [
            sheet["properties"]["title"]
            for sheet in meta.get("sheets", [])
            if sheet.get("properties", {}).get("title")
        ]

    def list_worksheets(self, spreadsheet_id: str) -> list[tuple[str, int]]:
        """Return `(title, sheetId)` pairs for all worksheets in `spreadsheet_id`."""
        meta = (
            self._service.spreadsheets()
            .get(spreadsheetId=spreadsheet_id, fields="sheets(properties(sheetId,title))")
            .execute()
        )
        return [
            (str(props["title"]), int(props["sheetId"]))
            for sheet in meta.get("sheets", [])
            if (props := sheet.get("properties", {})).get("title") is not None
            and props.get("sheetId") is not None
        ]

    def resolve_sheet_title_by_gid(self, spreadsheet_id: str, gid: int) -> str:
        """Resolve a worksheet title from its numeric `gid` (`sheetId`)."""
        worksheets = self.list_worksheets(spreadsheet_id)
        for title, sheet_id in worksheets:
            if sheet_id == gid:
                return title
        available = ", ".join(f"{t} (gid={sid})" for t, sid in worksheets) or "none"
        raise ValueError(
            f"Worksheet with gid={gid} not found in spreadsheet {spreadsheet_id}. "
            f"Available worksheets: {available}"
        )

    def resolve_or_create_worksheet(
        self,
        spreadsheet_id: str,
        preferred_title: str,
        fallback_gid: int | None = None,
        headers: list[str] | None = None,
    ) -> tuple[str, int]:
        """Resolve a worksheet by title first, then optional GID, or create it with headers."""
        worksheets = self.list_worksheets(spreadsheet_id)
        cleaned_title = preferred_title.strip()
        if cleaned_title:
            for title, sheet_id in worksheets:
                if title == cleaned_title:
                    return title, sheet_id

        if fallback_gid is not None and fallback_gid > 0:
            for title, sheet_id in worksheets:
                if sheet_id == fallback_gid:
                    return title, sheet_id

        if not cleaned_title:
            available = ", ".join(f"{t} (gid={sid})" for t, sid in worksheets) or "none"
            raise ValueError(
                f"Target worksheet not found in spreadsheet {spreadsheet_id}. "
                f"Available worksheets: {available}"
            )

        resp = (
            self._service.spreadsheets()
            .batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={"requests": [{"addSheet": {"properties": {"title": cleaned_title}}}]},
            )
            .execute()
        )
        new_gid = int(resp["replies"][0]["addSheet"]["properties"]["sheetId"])
        if headers:
            self.write_rows(spreadsheet_id, cleaned_title, 1, [headers])
        return cleaned_title, new_gid

    def read_rows(self, spreadsheet_id: str, sheet_title: str) -> list[list[str]]:
        """Read all non-empty rows from `sheet_title`."""
        range_name = f"'{sheet_title}'!A:Z"
        result = (
            self._service.spreadsheets()
            .values()
            .get(spreadsheetId=spreadsheet_id, range=range_name)
            .execute()
        )
        return [[str(cell) for cell in row] for row in result.get("values", [])]

    def write_rows(
        self, spreadsheet_id: str, sheet_title: str, start_row: int, rows: list[list[str]]
    ) -> None:
        """Write `rows` starting at 1-based `start_row` in `sheet_title`."""
        if not rows:
            return
        range_name = f"'{sheet_title}'!A{start_row}"
        (
            self._service.spreadsheets()
            .values()
            .update(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                valueInputOption="RAW",
                body={"values": rows},
            )
            .execute()
        )

    def append_rows(
        self, spreadsheet_id: str, sheet_title: str, rows: list[list[str]]
    ) -> None:
        """Append `rows` to `sheet_title`."""
        if not rows:
            return
        range_name = f"'{sheet_title}'!A:Z"
        (
            self._service.spreadsheets()
            .values()
            .append(
                spreadsheetId=spreadsheet_id,
                range=range_name,
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": rows},
            )
            .execute()
        )
