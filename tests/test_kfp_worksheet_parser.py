"""Unit tests for read-only KFP worksheet team extraction and org mapping parser."""

from __future__ import annotations

from src.infrastructure.kfp_worksheet_parser import (
    extract_from_annotations,
    extract_teams_from_kpi_worksheet,
    find_end_row_before_total,
    is_kpi_worksheet,
    parse_org_mapping_from_setting,
    parse_unit_and_club_from_worksheet_name,
    recommend_unit_and_club,
    suggest_team_blocks,
)
from src.models.worksheet_mapping import ColumnMapping, TeamRangeAnnotation


def test_extract_teams_from_stacked_block_kpi_worksheet() -> None:
    rows = [
        ["Production - Processing"],
        [
            "Item",
            "Criteria",
            "Target",
            "Actual",
            "Target Score",
            "Actual Score",
            "% Achieve",
            "Weight",
            "Total Weighted Score",
            "Maximum Weighted Score",
        ],
        ["Peeling BC", "", "", "", "", "", "", "", "", ""],
        ["1", "Yield %", "95%", "96%", "100", "100", "100%", "50%", "50", "50"],
        ["2", "Safety", "0", "0", "100", "100", "100%", "50%", "50", "50"],
        ["Total", "", "", "", "", "", "", "100%", "100", "100"],
        # Col J '0.00' placeholder edge case documented in Implementation Report
        ["Soaking BC", "", "", "", "", "", "", "", "", "0.00"],
        ["1", "Quality", "100%", "90%", "100", "90", "90%", "100%", "90", "100"],
        ["Total", "", "", "", "", "", "", "100%", "90", "100"],
    ]

    assert is_kpi_worksheet(rows) is True
    teams = extract_teams_from_kpi_worksheet(rows)
    assert teams == ["Peeling BC", "Soaking BC"]


def test_extract_teams_ignores_non_kpi_operational_tabs() -> None:
    rows = [
        ["No", "Date", "Product", "Target Product", "Actual Product"],
        ["1", "2026-11-01", "Mango", "100", "95"],
    ]
    assert is_kpi_worksheet(rows) is False
    assert extract_teams_from_kpi_worksheet(rows) == []


def test_parse_org_mapping_from_setting_with_header_columns() -> None:
    rows = [
        ["Unit", "Club", "Team"],
        ["Production", "Processing", "Peeling BC"],
        ["Production", "Processing", "Soaking BC"],
        ["Human Capital", "Human Capital", "Recruitment\u200b Team"],
    ]

    entries = parse_org_mapping_from_setting(rows)

    assert len(entries) == 3
    assert entries[0].unit == "Production"
    assert entries[0].club == "Processing"
    assert entries[0].team == "Peeling BC"
    assert entries[2].team == "Recruitment Team"


def test_recommend_unit_and_club_uses_org_data_not_worksheet_name() -> None:
    entries = parse_org_mapping_from_setting(
        [
            ["Unit", "Club", "Team"],
            ["Operations Unit", "Processing Club", "Peeling BC"],
            ["Operations Unit", "Processing Club", "Soaking BC"],
        ]
    )

    unit, club = recommend_unit_and_club(["Peeling BC", "Soaking BC"], entries)
    assert unit == "Operations Unit"
    assert club == "Processing Club"

    # When no org match exists, returns empty strings rather than guessing from tab name
    unknown_unit, unknown_club = recommend_unit_and_club(["Unlisted Team"], entries)
    assert unknown_unit == ""
    assert unknown_club == ""


def test_parse_unit_and_club_from_worksheet_name() -> None:
    assert parse_unit_and_club_from_worksheet_name("Production - Processing - PRODU") == (
        "Production",
        "Processing",
    )
    assert parse_unit_and_club_from_worksheet_name("Production - Finished Products ") == (
        "Production",
        "Finished Products",
    )
    assert parse_unit_and_club_from_worksheet_name("Human Capital") == ("Human Capital", "")


def test_extract_from_annotations_preserves_team_to_criteria_relationship() -> None:
    rows = [
        [
            "Item",
            "Criteria",
            "Target",
            "Actual",
            "Target Score",
            "Actual Score",
            "%",
            "Weight",
            "Total",
            "Max",
        ],
        ["", "Team Alpha", "", "", "", "", "", "", "", ""],
        ["1", "Yield Rate", "95%", "96%", "5", "4", "80%", "60%", "2.4", "3.0"],
        ["2", "Safety", "0", "0", "5", "5", "100%", "40%", "2.0", "2.0"],
        ["", "Team Beta", "", "", "", "", "", "", "", ""],
        ["1", "On-Time Delivery", "98%", "92%", "5", "4.5", "90%", "100%", "4.5", "5.0"],
    ]
    annotations = [
        TeamRangeAnnotation(team_name_row=2, criteria_start_row=3, criteria_end_row=4),
        TeamRangeAnnotation(team_name_row=5, criteria_start_row=6, criteria_end_row=6),
    ]
    col_map = ColumnMapping(
        criteria_col="B",
        target_col="C",
        actual_col="D",
        target_score_col="E",
        actual_score_col="F",
        weight_col="H",
    )

    groups = extract_from_annotations(rows, annotations, col_map)

    assert len(groups) == 2
    assert groups[0].team_name == "Team Alpha"
    assert len(groups[0].criteria) == 2
    assert groups[0].criteria[0].criteria == "Yield Rate"
    assert groups[0].criteria[0].target == "95%"
    assert groups[0].criteria[0].actual == "96%"
    assert groups[0].criteria[0].target_score == "5"
    assert groups[0].criteria[0].actual_score == "4"
    assert groups[0].criteria[0].weight == "60%"
    assert groups[0].criteria[0].pct_achieve == 80.0
    assert groups[0].criteria[0].total_weighted_score == 2.4
    assert groups[0].criteria[0].max_weighted_score == 3.0
    assert groups[0].criteria[1].team_name == "Team Alpha"

    assert groups[1].team_name == "Team Beta"
    assert len(groups[1].criteria) == 1
    assert groups[1].criteria[0].team_name == "Team Beta"
    assert groups[1].criteria[0].criteria == "On-Time Delivery"
    assert groups[1].criteria[0].actual == "92%"
    assert groups[1].criteria[0].pct_achieve == 90.0
    assert groups[1].criteria[0].max_weighted_score == 5.0


def test_suggest_team_blocks_and_find_end_row_stop_before_total() -> None:
    rows = [
        ["Production - Processing"],
        [
            "Item",
            "Criteria",
            "Target",
            "Actual",
            "Target Score",
            "Actual Score",
            "%",
            "Weight",
            "T",
            "Max",
        ],
        ["", "Peeling BC", "", "", "", "", "", "", "", ""],
        ["1", "KPI 1", "95%", "96%", "5", "5", "", "50%", "", "2.5"],
        ["2", "KPI 2", "90%", "90%", "5", "4", "", "50%", "", "2.5"],
        ["", "TOTAL", "", "", "", "", "", "100%", "", "5.0"],
        ["", "Soaking BC", "", "", "", "", "", "", "", ""],
        ["1", "KPI A", "100%", "95%", "5", "5", "", "50%", "", "2.5"],
        ["2", "Overall KFP Target of 12,000T", "", "", "5", "", "", "5%", "", "0.3"],
        ["3", "SOP", "", "", "", "", "", "5%", "", "0.0"],
        ["", "TOTAL", "", "", "", "", "", "105%", "", "4.8"],
    ]

    assert find_end_row_before_total(rows, 4) == 5
    assert find_end_row_before_total(rows, 8) == 10

    blocks = suggest_team_blocks(rows)
    assert len(blocks) == 2
    assert blocks[0] == TeamRangeAnnotation(
        team_name_row=3, criteria_start_row=4, criteria_end_row=5
    )
    assert blocks[1] == TeamRangeAnnotation(
        team_name_row=7, criteria_start_row=8, criteria_end_row=10
    )
