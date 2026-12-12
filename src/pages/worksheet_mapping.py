"""Step 2 UI: User-Guided Worksheet Annotation & Mapping Confirmation."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
import streamlit as st

from config.settings import AppSettings
from src.application.worksheet_mapping_service import WorksheetMappingService
from src.infrastructure.kfp_worksheet_parser import (
    find_end_row_before_total,
    index_to_col_letter,
    suggest_team_blocks,
)
from src.models.source_file import SourceFileRegistryRecord
from src.models.worksheet_mapping import (
    ColumnMapping,
    ExtractedTeamCriteriaGroup,
    MappingVerificationStatus,
    TeamRangeAnnotation,
    WorksheetMappingConfirmationRequest,
    WorksheetMappingRecord,
)

_MAPPING_RECORDS_KEY = "worksheet_mapping_records"
_MAPPING_FLASH_KEY = "worksheet_mapping_flash"
_MAPPING_TARGET_WS_KEY = "worksheet_mapping_target_ws"
_MAPPING_TARGET_GID_KEY = "worksheet_mapping_target_gid"
_PREVIEW_ROWS_CACHE_KEY = "worksheet_preview_rows_cache"
_ANNOTATION_DRAFT_KEY = "worksheet_annotation_drafts"
_EXTRACTED_GROUPS_CACHE_KEY = "worksheet_extracted_groups_cache"


def _render_mapping_metrics(records: list[WorksheetMappingRecord]) -> None:
    total = len(records)
    confirmed = sum(
        1 for r in records if r.verification_status == MappingVerificationStatus.CONFIRMED
    )
    pending = total - confirmed
    total_teams = sum(len(r.confirmed_teams or r.extracted_teams) for r in records)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("KPI Worksheets", total)
    c2.metric("Pending Confirmation", pending)
    c3.metric("Confirmed", confirmed)
    c4.metric("Extracted Teams", total_teams)


def _render_flash_banner(registry_url: str | None) -> None:
    flash = st.session_state.pop(_MAPPING_FLASH_KEY, None)
    if not isinstance(flash, dict):
        return
    ws_label = flash.get("annotated_worksheet", "")
    team_count = flash.get("team_count", 0)
    target_ws = flash.get("worksheet_name")
    gid = flash.get("gid")
    target_desc = f"worksheet **{target_ws}** (`gid={gid}`)" if target_ws else "Google Sheets"
    with st.container(border=True):
        st.success(
            f"Confirmed mapping for **{ws_label}** ({team_count} team(s)) "
            f"and saved to {target_desc}."
        )
        if registry_url:
            st.link_button("Open Mapping Registry Sheet", registry_url)


def _format_file_option(record: SourceFileRegistryRecord) -> str:
    month_tag = f" ({record.confirmed_month})" if record.confirmed_month else ""
    return f"{record.file_name}{month_tag}"


def _format_worksheet_option(record: WorksheetMappingRecord) -> str:
    badge = (
        "CONFIRMED"
        if record.verification_status == MappingVerificationStatus.CONFIRMED
        else "PENDING"
    )
    return f"{record.worksheet_name} [{badge}]"


def _build_preview_dataframe(rows: list[list[str]]) -> pd.DataFrame:
    max_cols = max((len(r) for r in rows), default=0)
    col_names = ["Row #"] + [f"Col {index_to_col_letter(i)}" for i in range(max_cols)]
    table_rows = []
    for idx, row in enumerate(rows, start=1):
        padded = row + [""] * (max_cols - len(row))
        table_rows.append([idx, *padded])
    return pd.DataFrame(table_rows, columns=col_names)


def _render_extracted_groups(groups: list[ExtractedTeamCriteriaGroup]) -> None:
    if not groups:
        return
    st.markdown("#### Extracted Teams & KPI Criteria")
    for group in groups:
        with st.container(border=True):
            st.markdown(
                f"**Team: {group.team_name}** "
                f"(Team Row `{group.team_name_row}`, "
                f"Criteria Rows `{group.criteria_start_row}–{group.criteria_end_row}`)"
            )
            if group.criteria:
                df = pd.DataFrame(
                    [
                        {
                            "Row #": item.row_number,
                            "Criteria": item.criteria,
                            "Target": item.target,
                            "Actual": item.actual,
                            "Target Score": item.target_score,
                            "Actual Score": item.actual_score,
                            "Weight": item.weight,
                            "% Achieve (Auto)": (
                                f"{item.pct_achieve:.2f}%"
                                if item.pct_achieve is not None
                                else ""
                            ),
                            "Total Weighted (Auto)": (
                                f"{item.total_weighted_score:.2f}"
                                if item.total_weighted_score is not None
                                else ""
                            ),
                            "Max Weighted (Auto)": (
                                f"{item.max_weighted_score:.2f}"
                                if item.max_weighted_score is not None
                                else ""
                            ),
                        }
                        for item in group.criteria
                    ]
                )
                st.dataframe(df, use_container_width=True, hide_index=True)
            else:
                st.caption("No non-empty criteria rows found in this range.")


def render_worksheet_mapping_page(
    settings: AppSettings,
    service_factory: Callable[[AppSettings], WorksheetMappingService],
) -> None:
    """Render Step 2: User-Guided Worksheet Annotation & Mapping Confirmation."""
    st.title("Worksheet Mapping Confirmation")
    st.caption(
        "Inspect each KPI worksheet, annotate team and criteria row ranges, verify Unit & Club "
        "(<Unit> - <Club>), and confirm. Original KPI worksheets are never modified."
    )

    try:
        service = service_factory(settings)
        monthly_files = service.list_verified_monthly_files()
    except Exception as exc:
        st.error(f"Could not load verified Monthly KPI files: {exc}")
        return

    if not monthly_files:
        st.info(
            "No verified Monthly KPI files found in the registry yet. "
            "Confirm at least one Monthly File in **1. File Exploration & Verification** first."
        )
        return

    selected_file = st.selectbox(
        "Select Verified Monthly KPI File",
        options=monthly_files,
        format_func=_format_file_option,
        key="selected_monthly_file",
    )

    col_analyze, col_load = st.columns(2)
    analyze_clicked = col_analyze.button(
        "Analyze Worksheets", type="primary", use_container_width=True
    )
    load_clicked = col_load.button("Load Saved Mappings", use_container_width=True)

    if analyze_clicked:
        try:
            st.session_state[_MAPPING_RECORDS_KEY] = service.analyze_monthly_file(selected_file)
            st.session_state[_MAPPING_TARGET_WS_KEY] = service.get_target_worksheet_name()
            st.session_state[_MAPPING_TARGET_GID_KEY] = service.get_target_sheet_gid()
            st.session_state.pop(_ANNOTATION_DRAFT_KEY, None)
            st.session_state.pop(_EXTRACTED_GROUPS_CACHE_KEY, None)
            st.session_state.pop(_PREVIEW_ROWS_CACHE_KEY, None)
            st.success(
                f"Loaded KPI worksheets for **{selected_file.file_name}**. "
                "Select a worksheet below to inspect, annotate, and confirm."
            )
        except Exception as exc:
            st.error(f"Failed to analyze worksheets: {exc}")

    if load_clicked:
        try:
            st.session_state[_MAPPING_RECORDS_KEY] = service.load_persisted_mappings(
                selected_file.file_id
            )
            st.session_state[_MAPPING_TARGET_WS_KEY] = service.get_target_worksheet_name()
            st.session_state[_MAPPING_TARGET_GID_KEY] = service.get_target_sheet_gid()
            st.session_state.pop(_ANNOTATION_DRAFT_KEY, None)
            st.session_state.pop(_EXTRACTED_GROUPS_CACHE_KEY, None)
            st.session_state.pop(_PREVIEW_ROWS_CACHE_KEY, None)
            st.info(f"Loaded saved worksheet mappings for **{selected_file.file_name}**.")
        except Exception as exc:
            st.error(f"Failed to load saved mappings: {exc}")

    target_ws = st.session_state.get(_MAPPING_TARGET_WS_KEY)
    target_gid = st.session_state.get(_MAPPING_TARGET_GID_KEY) or 0
    registry_url = (
        f"https://docs.google.com/spreadsheets/d/{settings.registry_spreadsheet_id}"
        f"/edit?gid={target_gid}#gid={target_gid}"
        if settings.registry_spreadsheet_id
        else None
    )
    _render_flash_banner(registry_url)

    records: list[WorksheetMappingRecord] = [
        r
        if (
            isinstance(r, WorksheetMappingRecord)
            and hasattr(r, "column_mapping")
            and hasattr(r.column_mapping, "target_col")
        )
        else WorksheetMappingRecord.model_validate(
            r.model_dump() if hasattr(r, "model_dump") else r
        )
        for r in st.session_state.get(_MAPPING_RECORDS_KEY, [])
    ]
    st.session_state[_MAPPING_RECORDS_KEY] = records
    _render_mapping_metrics(records)

    if not records:
        st.info("Click **Analyze Worksheets** to inspect tabs and begin annotation.")
        return

    with st.expander("All Worksheets Summary & Bulk Confirmation", expanded=True):
        summary_rows = [
            {
                "Worksheet": r.worksheet_name,
                "Unit": r.confirmed_unit or r.recommended_unit,
                "Club": r.confirmed_club or r.recommended_club or r.recommended_unit,
                "Teams": len(r.confirmed_teams or r.extracted_teams),
                "Criteria Rows": sum(len(g.criteria) for g in getattr(r, "extracted_groups", [])),
                "Status": r.verification_status.value,
            }
            for r in records
        ]
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        if st.button(
            "Confirm & Save All Worksheets",
            type="primary",
            key="confirm_all_worksheets_btn",
            use_container_width=True,
        ):
            bulk_requests: list[WorksheetMappingConfirmationRequest] = []
            skipped: list[str] = []
            for r in records:
                unit = (r.confirmed_unit or r.recommended_unit).strip()
                club = (r.confirmed_club or r.recommended_club or r.recommended_unit).strip()
                teams = r.confirmed_teams or r.extracted_teams
                if not unit or not club or not teams:
                    skipped.append(r.worksheet_name)
                    continue
                bulk_requests.append(
                    WorksheetMappingConfirmationRequest(
                        file_id=r.file_id,
                        worksheet_name=r.worksheet_name,
                        confirmed_unit=unit,
                        confirmed_club=club,
                        confirmed_teams=list(teams),
                        column_mapping=getattr(r, "column_mapping", None) or ColumnMapping(),
                        annotations=getattr(r, "annotations", []),
                        extracted_groups=getattr(r, "extracted_groups", []),
                        notes=r.notes,
                        confirm=True,
                    )
                )

            if not bulk_requests:
                st.warning(
                    "No worksheets are ready for bulk confirmation "
                    "(each requires Unit, Club, and at least one extracted team)."
                )
            else:
                try:
                    saved = service.confirm_mappings(records, bulk_requests, actor="admin")
                    resolved_ws = service.get_target_worksheet_name() or target_ws
                    resolved_gid = service.get_target_sheet_gid() or target_gid
                    st.session_state[_MAPPING_TARGET_WS_KEY] = resolved_ws
                    st.session_state[_MAPPING_TARGET_GID_KEY] = resolved_gid
                    saved_by_key = {item.mapping_key: item for item in saved}
                    st.session_state[_MAPPING_RECORDS_KEY] = [
                        saved_by_key.get(item.mapping_key, item) for item in records
                    ]
                    total_teams = sum(len(item.confirmed_teams) for item in saved)
                    st.session_state[_MAPPING_FLASH_KEY] = {
                        "annotated_worksheet": f"{len(saved)} worksheet(s)",
                        "team_count": total_teams,
                        "worksheet_name": resolved_ws,
                        "gid": resolved_gid,
                        "skipped": skipped,
                    }
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not bulk save worksheet mappings: {exc}")

    st.subheader("Select Worksheet to Inspect & Annotate")
    selected_record = st.selectbox(
        "KPI Worksheet",
        options=records,
        format_func=_format_worksheet_option,
        key="selected_worksheet_to_annotate",
    )

    ws_key = f"{selected_record.file_id}::{selected_record.worksheet_name}"
    is_confirmed = selected_record.verification_status == MappingVerificationStatus.CONFIRMED
    badge = ":green[**CONFIRMED**]" if is_confirmed else ":orange[**PENDING**]"

    h_col, link_col = st.columns([4, 1.5])
    h_col.markdown(f"### Worksheet: `{selected_record.worksheet_name}` — {badge}")
    if selected_record.worksheet_url:
        link_col.link_button(
            "Open Google Sheet",
            selected_record.worksheet_url,
            use_container_width=True,
        )

    rows_cache: dict[str, list[list[str]]] = st.session_state.setdefault(
        _PREVIEW_ROWS_CACHE_KEY, {}
    )
    if ws_key not in rows_cache or st.button("Refresh Worksheet Preview", key=f"refresh_{ws_key}"):
        try:
            rows_cache[ws_key] = service.preview_worksheet_rows(
                selected_record.file_id, selected_record.worksheet_name
            )
        except Exception as exc:
            st.error(f"Could not read worksheet preview: {exc}")
            return

    preview_rows = rows_cache.get(ws_key, [])
    st.markdown("#### 1. Worksheet Contents Preview (1-based Row Numbers)")
    if preview_rows:
        st.dataframe(
            _build_preview_dataframe(preview_rows), use_container_width=True, hide_index=True
        )
    else:
        st.warning("This worksheet has no rows.")

    st.markdown("#### 2. Organizational Mapping (`<Unit> - <Club>`) & Column Mapping")
    c_unit, c_club = st.columns(2)
    unit_val = c_unit.text_input(
        "Unit",
        value=selected_record.confirmed_unit or selected_record.recommended_unit,
        placeholder="e.g. Production",
        key=f"ann_unit_{ws_key}",
    )
    club_val = c_club.text_input(
        "Club",
        value=selected_record.confirmed_club or selected_record.recommended_club,
        placeholder="e.g. Processing",
        key=f"ann_club_{ws_key}",
    )

    col_defaults = getattr(selected_record, "column_mapping", None)
    if col_defaults is None or not hasattr(col_defaults, "target_col"):
        col_defaults = ColumnMapping()
    cm1, cm2, cm3, cm4, cm5, cm6 = st.columns(6)
    criteria_col = cm1.text_input(
        "Criteria Col", value=getattr(col_defaults, "criteria_col", "B"), key=f"cc_{ws_key}"
    )
    target_col = cm2.text_input(
        "Target Col", value=getattr(col_defaults, "target_col", "C"), key=f"tc_{ws_key}"
    )
    actual_col = cm3.text_input(
        "Actual Col", value=getattr(col_defaults, "actual_col", "D"), key=f"ac_{ws_key}"
    )
    target_score_col = cm4.text_input(
        "Target Score Col",
        value=getattr(col_defaults, "target_score_col", "E"),
        key=f"tsc_{ws_key}",
    )
    actual_score_col = cm5.text_input(
        "Actual Score Col",
        value=getattr(col_defaults, "actual_score_col", "F"),
        key=f"asc_{ws_key}",
    )
    weight_col = cm6.text_input(
        "Weight Col", value=getattr(col_defaults, "weight_col", "H"), key=f"wc_{ws_key}"
    )

    st.markdown("#### 3. Team & KPI Criteria Row Annotations")
    total_criteria_rows = sum(
        len(g.criteria) for g in getattr(selected_record, "extracted_groups", [])
    )
    recommended_team_count = len(getattr(selected_record, "annotations", [])) or len(
        selected_record.extracted_teams
    )
    if recommended_team_count:
        st.info(
            f"**Recommended Teams:** {recommended_team_count} team(s) auto-detected"
            + (
                f" across {total_criteria_rows} KPI criteria row(s)."
                if total_criteria_rows
                else "."
            )
            + " Use **+ Add Team Block** only if a team is missing."
        )
    else:
        st.caption(
            "Add one block per team in this worksheet. Specify the 1-based row number for the "
            "team name and the start/end row numbers for that team's KPI criteria."
        )

    drafts_by_ws: dict[str, list[dict[str, int]]] = st.session_state.setdefault(
        _ANNOTATION_DRAFT_KEY, {}
    )
    if ws_key not in drafts_by_ws:
        existing_annotations = getattr(selected_record, "annotations", [])
        if existing_annotations:
            drafts_by_ws[ws_key] = [a.model_dump() for a in existing_annotations]
        else:
            suggested_blocks = suggest_team_blocks(preview_rows)
            if suggested_blocks:
                drafts_by_ws[ws_key] = [b.model_dump() for b in suggested_blocks]
            else:
                default_end = find_end_row_before_total(preview_rows, 4) or 8
                drafts_by_ws[ws_key] = [
                    {"team_name_row": 3, "criteria_start_row": 4, "criteria_end_row": default_end}
                ]

    b_add, b_remove, b_reset = st.columns(3)
    if b_add.button("+ Add Team Block", key=f"add_blk_{ws_key}", use_container_width=True):
        last_end = drafts_by_ws[ws_key][-1]["criteria_end_row"] if drafts_by_ws[ws_key] else 2
        next_team_row = last_end + 2
        next_start = next_team_row + 1
        next_end = find_end_row_before_total(preview_rows, next_start) or (next_start + 3)
        drafts_by_ws[ws_key].append(
            {
                "team_name_row": next_team_row,
                "criteria_start_row": next_start,
                "criteria_end_row": next_end,
            }
        )
        st.rerun()
    if b_remove.button(
        "- Remove Last Block",
        key=f"rem_blk_{ws_key}",
        disabled=len(drafts_by_ws[ws_key]) <= 1,
        use_container_width=True,
    ):
        drafts_by_ws[ws_key].pop()
        st.rerun()
    if b_reset.button(
        "Reset to Auto-Recommended",
        key=f"reset_blk_{ws_key}",
        use_container_width=True,
    ):
        suggested = suggest_team_blocks(preview_rows)
        if suggested:
            drafts_by_ws[ws_key] = [b.model_dump() for b in suggested]
        st.session_state.get(_EXTRACTED_GROUPS_CACHE_KEY, {}).pop(ws_key, None)
        st.rerun()

    updated_blocks: list[dict[str, int]] = []
    for b_idx, block in enumerate(drafts_by_ws[ws_key]):
        c1, c2, c3 = st.columns(3)
        t_row = int(
            c1.number_input(
                f"Team #{b_idx + 1} Name Row",
                min_value=1,
                value=int(block["team_name_row"]),
                step=1,
                key=f"trow_{ws_key}_{b_idx}",
            )
        )
        s_row = int(
            c2.number_input(
                f"Team #{b_idx + 1} Criteria Start Row",
                min_value=1,
                value=int(block["criteria_start_row"]),
                step=1,
                key=f"srow_{ws_key}_{b_idx}",
            )
        )
        e_row = int(
            c3.number_input(
                f"Team #{b_idx + 1} Criteria End Row",
                min_value=1,
                value=int(block["criteria_end_row"]),
                step=1,
                key=f"erow_{ws_key}_{b_idx}",
            )
        )
        updated_blocks.append(
            {
                "team_name_row": t_row,
                "criteria_start_row": s_row,
                "criteria_end_row": e_row,
            }
        )
    drafts_by_ws[ws_key] = updated_blocks

    groups_cache: dict[str, list[ExtractedTeamCriteriaGroup]] = st.session_state.setdefault(
        _EXTRACTED_GROUPS_CACHE_KEY, {}
    )
    existing_groups = getattr(selected_record, "extracted_groups", [])
    if ws_key not in groups_cache and existing_groups:
        groups_cache[ws_key] = existing_groups
    elif ws_key in groups_cache:
        cached = groups_cache[ws_key]
        if any(g.criteria and not hasattr(g.criteria[0], "target") for g in cached):
            groups_cache.pop(ws_key, None)

    if st.button(
        "Extract & Preview Annotated Teams",
        key=f"extract_btn_{ws_key}",
        use_container_width=True,
    ):
        try:
            col_map = ColumnMapping(
                criteria_col=criteria_col,
                target_col=target_col,
                actual_col=actual_col,
                target_score_col=target_score_col,
                actual_score_col=actual_score_col,
                weight_col=weight_col,
            )
            annotations = [TeamRangeAnnotation.model_validate(b) for b in updated_blocks]
            groups_cache[ws_key] = service.extract_annotated_data(
                preview_rows, annotations, col_map
            )
            st.success(
                f"Extracted **{len(groups_cache[ws_key])} team(s)** from your annotations."
            )
        except Exception as exc:
            st.error(f"Extraction error: {exc}")

    current_groups = groups_cache.get(ws_key, [])
    _render_extracted_groups(current_groups)

    st.markdown("#### 4. Confirm Mapping")
    notes_val = st.text_input(
        "Notes",
        value=selected_record.notes,
        placeholder="Optional verification note",
        key=f"ann_notes_{ws_key}",
    )
    if st.button(
        "Confirm & Save Worksheet Mapping",
        type="primary",
        key=f"confirm_ws_btn_{ws_key}",
        use_container_width=True,
    ):
        try:
            col_map = ColumnMapping(
                criteria_col=criteria_col,
                target_col=target_col,
                actual_col=actual_col,
                target_score_col=target_score_col,
                actual_score_col=actual_score_col,
                weight_col=weight_col,
            )
            annotations = [TeamRangeAnnotation.model_validate(b) for b in updated_blocks]
            groups = groups_cache.get(ws_key) or service.extract_annotated_data(
                preview_rows, annotations, col_map
            )
            teams = [g.team_name for g in groups]
            req = WorksheetMappingConfirmationRequest(
                file_id=selected_record.file_id,
                worksheet_name=selected_record.worksheet_name,
                confirmed_unit=unit_val.strip(),
                confirmed_club=club_val.strip(),
                confirmed_teams=teams,
                column_mapping=col_map,
                annotations=annotations,
                extracted_groups=groups,
                notes=notes_val,
                confirm=True,
            )
            saved = service.confirm_mappings(records, [req], actor="admin")
            resolved_ws = service.get_target_worksheet_name() or target_ws
            resolved_gid = service.get_target_sheet_gid() or target_gid
            st.session_state[_MAPPING_TARGET_WS_KEY] = resolved_ws
            st.session_state[_MAPPING_TARGET_GID_KEY] = resolved_gid
            saved_by_key = {r.mapping_key: r for r in saved}
            st.session_state[_MAPPING_RECORDS_KEY] = [
                saved_by_key.get(r.mapping_key, r) for r in records
            ]
            st.session_state[_MAPPING_FLASH_KEY] = {
                "annotated_worksheet": selected_record.worksheet_name,
                "team_count": len(teams),
                "worksheet_name": resolved_ws,
                "gid": resolved_gid,
            }
            st.rerun()
        except Exception as exc:
            st.error(f"Could not save worksheet mapping: {exc}")
