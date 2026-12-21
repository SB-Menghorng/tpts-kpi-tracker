"""Step 3 UI: Team KPI Completion Dashboard."""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd
import streamlit as st

from config.settings import AppSettings
from src.application.kpi_dashboard_service import KPIDashboardService
from src.models.kpi_dashboard import (
    CriteriaChangeStatus,
    DashboardSnapshot,
    IssueCategory,
    KPICriterionIssue,
    TeamMonthlyCompletion,
    TeamYearlyCompletion,
)

_DASHBOARD_SNAPSHOT_KEY = "kpi_dashboard_snapshot"


def _matches_completion_status(completed: int, total: int, selected: str) -> bool:
    """Return True when a record's completion matches 'All', 'Complete', or 'Incomplete'."""
    if selected == "All":
        return True
    is_complete = total > 0 and completed == total
    return is_complete if selected == "Complete" else not is_complete


def _render_overall_summary(
    monthly_records: list[TeamMonthlyCompletion],
    issues: list[KPICriterionIssue],
    pending_changes_count: int,
) -> None:
    team_count = len(monthly_records)
    setup_done_teams = sum(
        1
        for r in monthly_records
        if r.total_criteria > 0 and r.setup_completed_count == r.total_criteria
    )
    actual_done_teams = sum(
        1
        for r in monthly_records
        if r.total_criteria > 0 and r.actual_completed_count == r.total_criteria
    )
    incomplete_count = sum(
        1 for i in issues if i.issue_category == IssueCategory.INCOMPLETE_DATA
    )
    validation_count = sum(
        1 for i in issues if i.issue_category == IssueCategory.VALIDATION_ISSUE
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Team-Month Records", team_count)
    c2.metric("Criteria Setup Completion", f"{setup_done_teams} / {team_count}")
    c3.metric("Actual Information Completion", f"{actual_done_teams} / {team_count}")
    c4.metric("Incomplete KPI Data", incomplete_count)
    c5.metric("Validation / Criteria Alerts", validation_count + pending_changes_count)


def _render_team_monthly_cards(records: list[TeamMonthlyCompletion]) -> None:
    if not records:
        st.info("No team records match the selected filters.")
        return

    for rec in records:
        with st.container(border=True):
            st.markdown(
                f"**{rec.team_name}** (`{rec.unit}` / `{rec.club}` — `{rec.reporting_month}`)"
            )
            c_setup, c_actual = st.columns(2)
            with c_setup:
                st.markdown(
                    f"**KPI Setup Completion** (Target Score & Weight): "
                    f"`{rec.setup_completed_count}/{rec.total_criteria}` "
                    f"(**{rec.setup_completion_pct:.1f}%**)"
                )
                st.progress(min(1.0, max(0.0, rec.setup_completion_pct / 100.0)))
            with c_actual:
                st.markdown(
                    f"**KPI Actual Completion** (Actual Score): "
                    f"`{rec.actual_completed_count}/{rec.total_criteria}` "
                    f"(**{rec.actual_completion_pct:.1f}%**)"
                )
                st.progress(min(1.0, max(0.0, rec.actual_completion_pct / 100.0)))

            with st.expander(
                f"Inspect Missing & Criteria Details ({rec.total_criteria} criteria)"
            ):
                if rec.missing_setup_criteria:
                    st.warning(
                        "Missing Target Score or Weight: "
                        + ", ".join(rec.missing_setup_criteria)
                    )
                if rec.missing_actual_criteria:
                    st.info("Missing Actual Score: " + ", ".join(rec.missing_actual_criteria))
                if rec.criteria_rows:
                    df = pd.DataFrame(
                        [
                            {
                                "Row #": c.row_number,
                                "Criteria": c.criteria,
                                "Target": c.target,
                                "Actual": c.actual,
                                "Target Score": c.target_score,
                                "Actual Score": c.actual_score,
                                "Weight": c.weight,
                            }
                            for c in rec.criteria_rows
                        ]
                    )
                    st.dataframe(df, use_container_width=True, hide_index=True)


def _render_yearly_overview(yearly_records: list[TeamYearlyCompletion]) -> None:
    if not yearly_records:
        st.info("No yearly completion records match the selected filters.")
        return

    summary_df = pd.DataFrame(
        [
            {
                "Year": y.year,
                "Team": y.team_name,
                "Unit": y.unit,
                "Club": y.club,
                "Months Tracked": y.months_tracked,
                "Total Criteria": y.total_criteria,
                "Setup Complete %": y.setup_completion_pct,
                "Actual Complete %": y.actual_completion_pct,
            }
            for y in yearly_records
        ]
    )
    st.dataframe(summary_df, use_container_width=True, hide_index=True)

    st.markdown("#### Drill Down: Yearly Progress by Team & Month")
    team_options = sorted({y.team_name for y in yearly_records})
    drill_team = st.selectbox("Select Team to Drill Down", options=team_options, key="drill_team")
    selected_yearly = [y for y in yearly_records if y.team_name == drill_team]
    if selected_yearly:
        for yc in selected_yearly:
            st.markdown(
                f"**{yc.team_name} — {yc.year}** "
                f"(Setup: **{yc.setup_completion_pct:.1f}%**, "
                f"Actual: **{yc.actual_completion_pct:.1f}%** across {yc.months_tracked} month(s))"
            )
            _render_team_monthly_cards(yc.monthly_records)


def _render_issue_monitoring(issues: list[KPICriterionIssue]) -> None:
    st.subheader("Issue Monitoring")
    if not issues:
        st.success("No incomplete data or validation issues found for the current filter.")
        return

    incomplete = [i for i in issues if i.issue_category == IssueCategory.INCOMPLETE_DATA]
    validation = [i for i in issues if i.issue_category == IssueCategory.VALIDATION_ISSUE]

    tab_inc, tab_val = st.tabs(
        [
            f"Incomplete KPI Data ({len(incomplete)})",
            f"Validation Issues ({len(validation)})",
        ]
    )
    with tab_inc:
        if incomplete:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Month": i.reporting_month,
                            "Team": i.team_name,
                            "Worksheet": i.worksheet_name,
                            "Row #": i.row_number,
                            "Criteria": i.criteria,
                            "Missing Field": i.issue_type.value,
                            "Detail": i.detail,
                        }
                        for i in incomplete
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("No missing Target Score, Weight, or Actual Score issues.")

    with tab_val:
        if validation:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Month": i.reporting_month,
                            "Team": i.team_name,
                            "Worksheet": i.worksheet_name,
                            "Row #": i.row_number,
                            "Criteria": i.criteria,
                            "Validation Issue": i.issue_type.value,
                            "Detail": i.detail,
                        }
                        for i in validation
                    ]
                ),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.success("No validation issues detected.")


def render_dashboard_page(
    settings: AppSettings,
    service_factory: Callable[[AppSettings], KPIDashboardService],
) -> None:
    """Render Step 3: Team KPI Completion Dashboard."""
    st.title("Team KPI Completion Dashboard")
    st.caption(
        "Monitor KPI Setup Completion (Target Score & Weight) and KPI Actual Completion "
        "(Actual Score) across all verified monthly files and confirmed worksheet mappings."
    )

    try:
        service = service_factory(settings)
    except Exception as exc:
        st.error(f"Could not initialize dashboard service: {exc}")
        return

    c_btn, c_meta = st.columns([1.5, 4])
    if c_btn.button("Refresh Data", type="primary", use_container_width=True):
        try:
            st.session_state[_DASHBOARD_SNAPSHOT_KEY] = service.refresh_dashboard_data()
            st.success("Dashboard refreshed with latest data from verified monthly files.")
        except Exception as exc:
            st.error(f"Failed to refresh dashboard data: {exc}")

    snapshot: DashboardSnapshot | None = st.session_state.get(_DASHBOARD_SNAPSHOT_KEY)
    if snapshot is None:
        st.info(
            "Click **Refresh Data** to load KPI completion metrics from verified monthly files."
        )
        return

    c_meta.caption(
        f"Last refreshed: `{snapshot.refreshed_at.strftime('%Y-%m-%d %H:%M:%S UTC')}` | "
        f"Verified Monthly Files: **{snapshot.verified_files_count}** | "
        f"Confirmed Mappings: **{snapshot.confirmed_mappings_count}**"
    )

    if not snapshot.monthly_completions:
        st.warning(
            "No team KPI data available yet. Ensure at least one Monthly File is verified in "
            "Step 1 and its worksheets are confirmed in Step 2."
        )
        return

    # Filters
    years = sorted({r.year for r in snapshot.monthly_completions}, reverse=True)
    months = sorted({r.reporting_month for r in snapshot.monthly_completions}, reverse=True)
    teams = sorted({r.team_name for r in snapshot.monthly_completions})
    issue_types = [
        "All",
        "Incomplete KPI Data",
        "Validation Issue",
        "Missing Target Score",
        "Missing Weight",
        "Missing Actual Score",
    ]

    f1, f2, f3, f4, f5 = st.columns(5)
    selected_year = f1.selectbox("Year", options=["All", *years], key="dash_year")
    view_mode = f2.selectbox(
        "View Mode", options=["Monthly Detail", "Yearly Overview"], key="dash_view_mode"
    )
    selected_month = f3.selectbox("Month", options=["All", *months], key="dash_month")
    selected_team = f4.selectbox("Team", options=["All", *teams], key="dash_team")
    selected_issue = f5.selectbox("Issue / Requirement", options=issue_types, key="dash_issue")

    sf1, sf2 = st.columns(2)
    selected_setup_status = sf1.selectbox(
        "Criteria Setup Status",
        options=["All", "Complete", "Incomplete"],
        key="dash_setup_status",
    )
    selected_actual_status = sf2.selectbox(
        "Actual Completion Status",
        options=["All", "Complete", "Incomplete"],
        key="dash_actual_status",
    )

    filtered_monthly = [
        r
        for r in snapshot.monthly_completions
        if (selected_year == "All" or r.year == selected_year)
        and (selected_month == "All" or r.reporting_month == selected_month)
        and (selected_team == "All" or r.team_name == selected_team)
        and _matches_completion_status(
            r.setup_completed_count, r.total_criteria, selected_setup_status
        )
        and _matches_completion_status(
            r.actual_completed_count, r.total_criteria, selected_actual_status
        )
    ]
    filtered_yearly = [
        y
        for y in snapshot.yearly_completions
        if (selected_year == "All" or y.year == selected_year)
        and (selected_team == "All" or y.team_name == selected_team)
        and _matches_completion_status(
            y.setup_completed_count, y.total_criteria, selected_setup_status
        )
        and _matches_completion_status(
            y.actual_completed_count, y.total_criteria, selected_actual_status
        )
    ]
    filtered_issues = [
        i
        for i in snapshot.issues
        if (selected_year == "All" or i.year == selected_year)
        and (selected_month == "All" or i.reporting_month == selected_month)
        and (selected_team == "All" or i.team_name == selected_team)
        and (
            selected_issue == "All"
            or i.issue_category.value == selected_issue
            or i.issue_type.value == selected_issue
        )
    ]

    pending_changes = [
        a
        for a in snapshot.criteria_change_alerts
        if a.status == CriteriaChangeStatus.PENDING_REVIEW
    ]
    _render_overall_summary(filtered_monthly, filtered_issues, len(pending_changes))

    st.subheader("Team Completion Progress")
    if view_mode == "Yearly Overview":
        _render_yearly_overview(filtered_yearly)
    else:
        _render_team_monthly_cards(filtered_monthly)

    _render_issue_monitoring(filtered_issues)

    st.subheader("KPI Criteria Consistency Across Months")
    if not snapshot.criteria_change_alerts:
        st.success("No cross-month KPI criteria differences detected.")
    else:
        for alert in snapshot.criteria_change_alerts:
            if selected_team != "All" and alert.team_name != selected_team:
                continue
            status_badge = (
                ":green[**VERIFIED VALID**]"
                if alert.status == CriteriaChangeStatus.VERIFIED_VALID
                else ":orange[**PENDING REVIEW**]"
            )
            with st.container(border=True):
                st.markdown(
                    f"**{alert.team_name}** (`{alert.from_month}` → `{alert.to_month}`) — "
                    f"{status_badge}"
                )
                if alert.added_criteria:
                    st.markdown("**Added Criteria:** " + ", ".join(alert.added_criteria))
                if alert.removed_criteria:
                    st.markdown("**Removed Criteria:** " + ", ".join(alert.removed_criteria))
                if alert.status == CriteriaChangeStatus.PENDING_REVIEW:
                    if st.button(
                        "Verify Change as Valid",
                        key=f"verify_chg_{alert.team_name}_{alert.from_month}_{alert.to_month}",
                    ):
                        verified = service.verify_criteria_change(alert, actor="admin")
                        updated_alerts = [
                            verified if a.change_key == verified.change_key else a
                            for a in snapshot.criteria_change_alerts
                        ]
                        st.session_state[_DASHBOARD_SNAPSHOT_KEY] = snapshot.model_copy(
                            update={"criteria_change_alerts": updated_alerts}
                        )
                        st.rerun()
