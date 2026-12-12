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

    def resolve_sheet_title_by_gid(self, spreadsheet_id: str, gid: int) -> str:
        """Resolve a worksheet title from its numeric `gid` (`sheetId`)."""
        meta = (
            self._service.spreadsheets()
            .get(spreadsheetId=spreadsheet_id, fields="sheets(properties(sheetId,title))")
            .execute()
        )
        for sheet in meta.get("sheets", []):
            props = sheet.get("properties", {})
            if props.get("sheetId") == gid:
                return str(props["title"])
        raise ValueError(f"Worksheet with gid={gid} not found in spreadsheet {spreadsheet_id}.")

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
                valueInputOption="USER_ENTERED",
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
                valueInputOption="USER_ENTERED",
                insertDataOption="INSERT_ROWS",
                body={"values": rows},
            )
            .execute()
        )
