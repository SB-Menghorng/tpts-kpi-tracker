"""Strictly read-only Google Drive folder scanner."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from googleapiclient.discovery import build

from config.settings import AppSettings
from src.infrastructure.google_credentials import load_service_account_credentials
from src.models.source_file import DiscoveredDriveFile

DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
GOOGLE_SHEET_MIME_TYPE = "application/vnd.google-apps.spreadsheet"


class DriveClient:
    """Read-only Google Drive client for discovering files inside a target folder."""

    SCOPES = (DRIVE_READONLY_SCOPE,)

    def __init__(self, service: Any) -> None:
        self._service = service

    @classmethod
    def from_settings(cls, settings: AppSettings) -> DriveClient:
        """Build a read-only DriveClient using configured service-account credentials."""
        creds = load_service_account_credentials(settings, cls.SCOPES)
        service = build("drive", "v3", credentials=creds, cache_discovery=False)
        return cls(service)

    def list_folder_files(self, folder_id: str) -> list[DiscoveredDriveFile]:
        """List all non-trashed files inside `folder_id` without modifying any source file."""
        if not folder_id.strip():
            raise ValueError("folder_id must not be empty.")

        query = f"'{folder_id}' in parents and trashed = false"
        files: list[DiscoveredDriveFile] = []
        page_token: str | None = None

        while True:
            response = (
                self._service.files()
                .list(
                    q=query,
                    fields="nextPageToken, files(id, name, mimeType, webViewLink, modifiedTime)",
                    pageSize=200,
                    pageToken=page_token,
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )
            for item in response.get("files", []):
                modified_raw = item.get("modifiedTime")
                modified_dt = (
                    datetime.fromisoformat(modified_raw.replace("Z", "+00:00"))
                    if isinstance(modified_raw, str) and modified_raw
                    else None
                )
                files.append(
                    DiscoveredDriveFile(
                        file_id=item["id"],
                        file_name=item["name"],
                        mime_type=item.get("mimeType", ""),
                        drive_url=item.get(
                            "webViewLink",
                            f"https://drive.google.com/file/d/{item['id']}/view",
                        ),
                        folder_id=folder_id,
                        modified_time=modified_dt,
                    )
                )

            page_token = response.get("nextPageToken")
            if not page_token:
                break

        return sorted(files, key=lambda f: f.file_name.lower())
