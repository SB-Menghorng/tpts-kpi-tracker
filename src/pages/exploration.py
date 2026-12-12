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
_FLASH_CONFIRM_KEY = "exploration_flash_confirm"
_WORKSHEET_NAME_KEY = "exploration_worksheet_name"
_WORKSHEET_GID_KEY = "exploration_worksheet_gid"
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


def _render_confirmation_banner(registry_url: str | None, sheet_gid: int) -> None:
    flash = st.session_state.pop(_FLASH_CONFIRM_KEY, None)
    if not isinstance(flash, dict):
        return

    count = flash.get("count", 0)
    monthly = flash.get("monthly", 0)
    metadata = flash.get("metadata", 0)
    other = flash.get("other", 0)
    worksheet_name = flash.get("worksheet_name")
    summary_parts = []
    if monthly:
        summary_parts.append(f"{monthly} Monthly")
    if metadata:
        summary_parts.append(f"{metadata} Metadata")
    if other:
        summary_parts.append(f"{other} Other/Unknown")
    breakdown = f" ({', '.join(summary_parts)})" if summary_parts else ""
    target_desc = (
        f"worksheet **{worksheet_name}** (`gid={sheet_gid}`)"
        if worksheet_name
        else f"Google Sheets registry (`gid={sheet_gid}`)"
    )

    with st.container(border=True):
        st.success(
            f"Verification saved: **{count} file(s)**{breakdown} persisted to {target_desc}."
        )
        if registry_url:
            st.link_button("Open Google Sheet", registry_url)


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

    worksheet_name: str | None = st.session_state.get(_WORKSHEET_NAME_KEY)
    resolved_gid: int = st.session_state.get(_WORKSHEET_GID_KEY) or settings.registry_sheet_gid
    registry_url: str | None = None
    if settings.google_drive_folder_id and settings.registry_spreadsheet_id:
        drive_url = f"https://drive.google.com/drive/folders/{settings.google_drive_folder_id}"
        registry_url = (
            f"https://docs.google.com/spreadsheets/d/{settings.registry_spreadsheet_id}"
            f"/edit?gid={resolved_gid}#gid={resolved_gid}"
        )
        display_ws = worksheet_name or settings.registry_sheet_name
        st.markdown(
            f"**Source Drive Folder:** [{settings.google_drive_folder_id}]({drive_url})  \n"
            f"**Target Registry Sheet:** [{settings.registry_spreadsheet_id}]({registry_url})  \n"
            f"**Target Worksheet:** `{display_ws}` (`gid={resolved_gid}`)"
        )
    else:
        st.warning(
            "Google Drive Folder ID or Registry Spreadsheet ID is not configured. "
            "Set `TPTS_GOOGLE_DRIVE_FOLDER_ID` and `TPTS_REGISTRY_SPREADSHEET_ID` in `.env` "
            "or Streamlit secrets."
        )

    if registry_url:
        col_scan, col_load, col_open = st.columns([2, 2, 1.5])
        scan_clicked = col_scan.button(
            "Scan Drive Folder", type="primary", use_container_width=True
        )
        load_clicked = col_load.button("Load Saved Registry", use_container_width=True)
        col_open.link_button("Open Google Sheet", registry_url, use_container_width=True)
    else:
        col_scan, col_load = st.columns(2)
        scan_clicked = col_scan.button(
            "Scan Drive Folder", type="primary", use_container_width=True
        )
        load_clicked = col_load.button("Load Saved Registry", use_container_width=True)

    if scan_clicked:
        try:
            service = service_factory(settings)
            st.session_state[_EXPLORATION_RECORDS_KEY] = service.scan_and_classify(
                settings.google_drive_folder_id
            )
            st.session_state[_WORKSHEET_NAME_KEY] = service.get_target_worksheet_name()
            resolved = service.get_target_sheet_gid()
            if resolved is not None:
                st.session_state[_WORKSHEET_GID_KEY] = resolved
            st.success("Drive folder scanned in read-only mode. Review and confirm below.")
        except Exception as exc:
            st.error(f"Failed to scan Google Drive folder: {exc}")

    if load_clicked:
        try:
            service = service_factory(settings)
            st.session_state[_EXPLORATION_RECORDS_KEY] = service.load_persisted_records()
            st.session_state[_WORKSHEET_NAME_KEY] = service.get_target_worksheet_name()
            resolved = service.get_target_sheet_gid()
            if resolved is not None:
                st.session_state[_WORKSHEET_GID_KEY] = resolved
            st.info("Loaded saved registry records from Google Sheets.")
        except Exception as exc:
            st.error(f"Failed to load saved registry: {exc}")

    _render_confirmation_banner(registry_url, resolved_gid)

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
            status_badge = ":green[**VERIFIED**]" if is_verified else ":orange[**PENDING**]"

            st.markdown(f"**{idx + 1}. [{record.file_name}]({record.drive_url})** — {status_badge}")
            if is_verified and record.verified_at:
                st.caption(
                    f"Confirmed as **{default_cls.value}**"
                    + (f" ({default_month})" if default_month else "")
                    + f" by `{record.verified_by or 'admin'}`"
                )
            elif record.detection_reason:
                st.caption(
                    f"System suggestion: **{record.suggested_classification.value}**"
                    + (f" ({record.suggested_month})" if record.suggested_month else "")
                    + f" — {record.detection_reason}"
                )

            c_cls, c_month, c_notes, c_confirm = st.columns([2, 1.5, 2.5, 1])
            selected_cls = c_cls.selectbox(
                "Classification",
                options=_CLASSIFICATION_OPTIONS,
                index=_CLASSIFICATION_OPTIONS.index(default_cls),
                format_func=lambda item: item.value,
                key=f"cls_{record.file_id}",
            )
            month_val = c_month.text_input(
                "Month (YYYY-MM)",
                value=default_month,
                placeholder="YYYY-MM",
                key=f"month_{record.file_id}",
            )
            notes_val = c_notes.text_input(
                "Notes",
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
            resolved_ws = service.get_target_worksheet_name()
            resolved_gid_after = service.get_target_sheet_gid()
            st.session_state[_WORKSHEET_NAME_KEY] = resolved_ws
            if resolved_gid_after is not None:
                st.session_state[_WORKSHEET_GID_KEY] = resolved_gid_after
            saved_by_id = {r.file_id: r for r in saved}
            st.session_state[_EXPLORATION_RECORDS_KEY] = [
                saved_by_id.get(r.file_id, r) for r in records
            ]
            st.session_state[_FLASH_CONFIRM_KEY] = {
                "count": len(saved),
                "worksheet_name": resolved_ws,
                "monthly": sum(
                    1
                    for r in saved
                    if r.confirmed_classification == FileClassification.MONTHLY_FILE
                ),
                "metadata": sum(
                    1
                    for r in saved
                    if r.confirmed_classification == FileClassification.METADATA_FILE
                ),
                "other": sum(
                    1
                    for r in saved
                    if r.confirmed_classification == FileClassification.OTHER_UNKNOWN
                ),
            }
            st.rerun()
        except Exception as exc:
            st.error(f"Could not save verified classifications: {exc}")
