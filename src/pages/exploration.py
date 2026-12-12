"""Data Exploration and Verification page for single-admin source governance."""

from __future__ import annotations

from collections.abc import Callable

import streamlit as st

from config.settings import AppSettings
from src.application.exploration_service import DataExplorationService
from src.models.source_file import (
    FileClassification,
    FileConfirmationRequest,
    SourceFileRegistryRecord,
    VerificationStatus,
)

_EXPLORATION_RECORDS_KEY = "exploration_records"
_CLASSIFICATION_OPTIONS = [
    FileClassification.MONTHLY_FILE,
    FileClassification.METADATA_FILE,
    FileClassification.OTHER_UNKNOWN,
]


def _render_summary_metrics(records: list[SourceFileRegistryRecord]) -> None:
    total = len(records)
    verified = sum(1 for r in records if r.verification_status == VerificationStatus.VERIFIED)
    pending = total - verified
    monthly = sum(
        1
        for r in records
        if (r.confirmed_classification or r.suggested_classification)
        == FileClassification.MONTHLY_FILE
    )
    metadata = sum(
        1
        for r in records
        if (r.confirmed_classification or r.suggested_classification)
        == FileClassification.METADATA_FILE
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Discovered Files", total)
    c2.metric("Pending Verification", pending)
    c3.metric("Verified", verified)
    c4.metric("Monthly Files", monthly)
    c5.metric("Metadata Files", metadata)


def render_exploration_page(
    settings: AppSettings,
    service_factory: Callable[[AppSettings], DataExplorationService],
) -> None:
    """Render the Data Exploration and Verification workflow for the authenticated Admin."""
    st.title("Data Exploration & Verification")
    st.caption(
        "Read-only discovery and classification of source files. "
        "Original Google Drive files are never modified or moved."
    )

    if settings.google_drive_folder_id and settings.registry_spreadsheet_id:
        drive_url = f"https://drive.google.com/drive/folders/{settings.google_drive_folder_id}"
        registry_url = (
            f"https://docs.google.com/spreadsheets/d/{settings.registry_spreadsheet_id}"
            f"/edit?gid={settings.registry_sheet_gid}#gid={settings.registry_sheet_gid}"
        )
        st.markdown(
            f"**Source Drive Folder:** [{settings.google_drive_folder_id}]({drive_url})  \n"
            f"**Target Registry Sheet:** "
            f"[{settings.registry_spreadsheet_id} (gid={settings.registry_sheet_gid})]"
            f"({registry_url})"
        )
    else:
        st.warning(
            "Google Drive Folder ID or Registry Spreadsheet ID is not configured. "
            "Set `TPTS_GOOGLE_DRIVE_FOLDER_ID` and `TPTS_REGISTRY_SPREADSHEET_ID` in `.env` "
            "or Streamlit secrets."
        )

    col_scan, col_load = st.columns(2)
    scan_clicked = col_scan.button("Scan Drive Folder", type="primary", use_container_width=True)
    load_clicked = col_load.button("Load Saved Registry", use_container_width=True)

    if scan_clicked:
        try:
            service = service_factory(settings)
            st.session_state[_EXPLORATION_RECORDS_KEY] = service.scan_and_classify(
                settings.google_drive_folder_id
            )
            st.success("Drive folder scanned in read-only mode. Review and confirm below.")
        except Exception as exc:
            st.error(f"Failed to scan Google Drive folder: {exc}")

    if load_clicked:
        try:
            service = service_factory(settings)
            st.session_state[_EXPLORATION_RECORDS_KEY] = service.load_persisted_records()
            st.info("Loaded saved registry records from Google Sheets.")
        except Exception as exc:
            st.error(f"Failed to load saved registry: {exc}")

    records: list[SourceFileRegistryRecord] = st.session_state.get(_EXPLORATION_RECORDS_KEY, [])
    _render_summary_metrics(records)

    if not records:
        st.info("Click **Scan Drive Folder** to discover and classify source files.")
        return

    st.subheader("Review & Confirm File Classifications")
    with st.form("verify_classifications_form"):
        requests: list[FileConfirmationRequest] = []
        for idx, record in enumerate(records):
            default_cls = record.confirmed_classification or record.suggested_classification
            default_month = record.confirmed_month or record.suggested_month or ""
            is_verified = record.verification_status == VerificationStatus.VERIFIED

            st.markdown(
                f"**{idx + 1}. [{record.file_name}]({record.drive_url})** "
                f"(`{record.verification_status.value}`)"
            )
            if record.detection_reason:
                st.caption(
                    f"System suggestion: **{record.suggested_classification.value}**"
                    + (f" ({record.suggested_month})" if record.suggested_month else "")
                    + f" — {record.detection_reason}"
                )

            c_cls, c_month, c_notes, c_confirm = st.columns([2, 1.5, 2.5, 1])
            selected_cls = c_cls.selectbox(
                f"Classification ({record.file_name})",
                options=_CLASSIFICATION_OPTIONS,
                index=_CLASSIFICATION_OPTIONS.index(default_cls),
                format_func=lambda item: item.value,
                key=f"cls_{record.file_id}",
            )
            month_val = c_month.text_input(
                f"Month YYYY-MM ({record.file_name})",
                value=default_month,
                placeholder="YYYY-MM",
                key=f"month_{record.file_id}",
            )
            notes_val = c_notes.text_input(
                f"Notes ({record.file_name})",
                value=record.notes,
                placeholder="Optional verification note",
                key=f"notes_{record.file_id}",
            )
            confirm_checked = c_confirm.checkbox(
                "Confirm",
                value=is_verified,
                key=f"confirm_{record.file_id}",
            )
            requests.append(
                FileConfirmationRequest(
                    file_id=record.file_id,
                    confirmed_classification=selected_cls,
                    confirmed_month=month_val.strip() or None,
                    notes=notes_val,
                    confirm=confirm_checked,
                )
            )
            st.divider()

        submitted = st.form_submit_button(
            "Confirm & Save Verified Classifications",
            type="primary",
            use_container_width=True,
        )

    if submitted:
        if not any(req.confirm for req in requests):
            st.warning("Select at least one file's Confirm checkbox before saving.")
            return
        try:
            service = service_factory(settings)
            saved = service.confirm_classifications(records, requests, actor="admin")
            saved_by_id = {r.file_id: r for r in saved}
            st.session_state[_EXPLORATION_RECORDS_KEY] = [
                saved_by_id.get(r.file_id, r) for r in records
            ]
            st.success(f"Saved {len(saved)} verified file classification(s) to Google Sheets.")
        except Exception as exc:
            st.error(f"Could not save verified classifications: {exc}")
