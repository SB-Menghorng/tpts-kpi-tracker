"""Read-only parser for KFP stacked-block KPI worksheets, org mappings, and annotations."""

from __future__ import annotations

import re
from collections import Counter

from src.models.worksheet_mapping import (
    ColumnMapping,
    ExtractedKPICriterion,
    ExtractedTeamCriteriaGroup,
    OrgMappingEntry,
    TeamRangeAnnotation,
)

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")
_WHITESPACE_RE = re.compile(r"\s+")
_NUMERIC_ITEM_RE = re.compile(r"^\d+(\.\d+)?$")
_SUMMARY_LABELS = {"total", "maximum", "grand total", "subtotal", "average"}


def normalize_label(text: str) -> str:
    """Normalize invisible Unicode and whitespace for comparison without altering raw data."""
    cleaned = _ZERO_WIDTH_RE.sub("", text or "")
    return _WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def col_letter_to_index(col: str) -> int:
    """Convert a 1-based column letter (e.g. 'A', 'B', 'AA') to a 0-based index."""
    cleaned = col.strip().upper()
    if not cleaned or not cleaned.isalpha():
        raise ValueError(f"Invalid column letter: {col!r}")
    index = 0
    for ch in cleaned:
        index = index * 26 + (ord(ch) - ord("A") + 1)
    return index - 1


def index_to_col_letter(idx: int) -> str:
    """Convert a 0-based column index to a spreadsheet column letter."""
    if idx < 0:
        raise ValueError(f"Column index must be >= 0, got {idx}")
    letters: list[str] = []
    n = idx + 1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        letters.append(chr(ord("A") + rem))
    return "".join(reversed(letters))


def parse_unit_and_club_from_worksheet_name(worksheet_name: str) -> tuple[str, str]:
    """Extract `(Unit, Club)` from a worksheet name formatted as `<Unit> - <Club>`."""
    parts = [part.strip() for part in worksheet_name.split(" - ") if part.strip()]
    if len(parts) >= 2:
        return parts[0], parts[1]
    if len(parts) == 1:
        return parts[0], ""
    return "", ""


def detect_default_column_mapping(rows: list[list[str]]) -> ColumnMapping:
    """Inspect top rows for the 5 KPI headers (Target, Actual, Target Score, etc.)."""
    criteria_col = "B"
    target_col = "C"
    actual_col = "D"
    target_score_col = "E"
    actual_score_col = "F"
    weight_col = "H"

    for row in rows[:10]:
        norm_cells = [normalize_label(c) for c in row]
        if "criteria" not in norm_cells:
            continue
        for idx, cell in enumerate(norm_cells):
            letter = index_to_col_letter(idx)
            if cell == "criteria":
                criteria_col = letter
            elif cell == "target":
                target_col = letter
            elif cell in ("actual", "actual value"):
                actual_col = letter
            elif cell in ("target score", "min score", "minimum score"):
                target_score_col = letter
            elif cell in ("actual score",):
                actual_score_col = letter
            elif cell == "weight":
                weight_col = letter
        break

    return ColumnMapping(
        criteria_col=criteria_col,
        target_col=target_col,
        actual_col=actual_col,
        target_score_col=target_score_col,
        actual_score_col=actual_score_col,
        weight_col=weight_col,
    )


def _cell_at(row: list[str], col_idx: int) -> str:
    if col_idx < 0 or col_idx >= len(row):
        return ""
    return row[col_idx].strip()


def _parse_float(raw: str) -> float | None:
    cleaned = raw.strip().replace(",", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _parse_weight_ratio(raw: str) -> float | None:
    cleaned = raw.strip().replace(",", "")
    if not cleaned:
        return None
    is_pct = cleaned.endswith("%")
    num_str = cleaned[:-1].strip() if is_pct else cleaned
    try:
        val = float(num_str)
    except ValueError:
        return None
    if is_pct or val > 1.0:
        return val / 100.0
    return val


def compute_kpi_metrics(
    target_score_raw: str,
    actual_score_raw: str,
    weight_raw: str,
) -> tuple[float | None, float | None, float | None]:
    """Compute `(% Achieve, Total Weighted Score, Maximum Weighted Score)` automatically."""
    target_score = _parse_float(target_score_raw)
    actual_score = _parse_float(actual_score_raw)
    weight_ratio = _parse_weight_ratio(weight_raw)

    pct_achieve: float | None = None
    if target_score is not None and target_score > 0 and actual_score is not None:
        pct_achieve = round((actual_score / target_score) * 100.0, 2)

    max_weighted: float | None = None
    if target_score is not None and weight_ratio is not None:
        max_weighted = round(target_score * weight_ratio, 2)

    total_weighted: float | None = None
    if actual_score is not None and weight_ratio is not None:
        total_weighted = round(actual_score * weight_ratio, 2)

    return pct_achieve, total_weighted, max_weighted


def extract_from_annotations(
    rows: list[list[str]],
    annotations: list[TeamRangeAnnotation],
    column_mapping: ColumnMapping,
) -> list[ExtractedTeamCriteriaGroup]:
    """Extract teams and their 5 KPI fields + auto-calculated metrics from annotated ranges."""
    criteria_idx = col_letter_to_index(column_mapping.criteria_col)
    target_idx = col_letter_to_index(column_mapping.target_col)
    actual_idx = col_letter_to_index(column_mapping.actual_col)
    target_score_idx = col_letter_to_index(column_mapping.target_score_col)
    actual_score_idx = col_letter_to_index(column_mapping.actual_score_col)
    weight_idx = col_letter_to_index(column_mapping.weight_col)

    groups: list[ExtractedTeamCriteriaGroup] = []
    for ann in annotations:
        if ann.team_name_row > len(rows):
            raise ValueError(
                f"Team name row {ann.team_name_row} exceeds worksheet row count ({len(rows)})."
            )
        team_row = rows[ann.team_name_row - 1]
        team_name = next((c.strip() for c in team_row if c and c.strip()), "")
        if not team_name:
            raise ValueError(f"Row {ann.team_name_row} does not contain a non-empty team name.")

        end_row = min(ann.criteria_end_row, len(rows))
        criteria_items: list[ExtractedKPICriterion] = []
        for row_num in range(ann.criteria_start_row, end_row + 1):
            row = rows[row_num - 1]
            if not any(c.strip() for c in row):
                continue
            criteria_text = _cell_at(row, criteria_idx)
            target_val = _cell_at(row, target_idx)
            actual_val = _cell_at(row, actual_idx)
            target_score_val = _cell_at(row, target_score_idx)
            actual_score_val = _cell_at(row, actual_score_idx)
            weight_val = _cell_at(row, weight_idx)

            if not any(
                [
                    criteria_text,
                    target_val,
                    actual_val,
                    target_score_val,
                    actual_score_val,
                    weight_val,
                ]
            ):
                continue

            pct_achieve, total_weighted, max_weighted = compute_kpi_metrics(
                target_score_val, actual_score_val, weight_val
            )
            criteria_items.append(
                ExtractedKPICriterion(
                    team_name=team_name,
                    row_number=row_num,
                    criteria=criteria_text,
                    target=target_val,
                    actual=actual_val,
                    target_score=target_score_val,
                    actual_score=actual_score_val,
                    weight=weight_val,
                    pct_achieve=pct_achieve,
                    total_weighted_score=total_weighted,
                    max_weighted_score=max_weighted,
                )
            )

        groups.append(
            ExtractedTeamCriteriaGroup(
                team_name=team_name,
                team_name_row=ann.team_name_row,
                criteria_start_row=ann.criteria_start_row,
                criteria_end_row=end_row,
                criteria=criteria_items,
            )
        )

    return groups


def _is_total_row(row: list[str]) -> bool:
    """Return True if Col A or Col B indicates a TOTAL summary row."""
    col_a = normalize_label(row[0]) if len(row) > 0 else ""
    col_b = normalize_label(row[1]) if len(row) > 1 else ""
    return col_a == "total" or col_b == "total"


def _extract_team_header_label(row: list[str]) -> str | None:
    """Return the team name if `row` is a team header (in Col A or Col B)."""
    col_a = row[0].strip() if len(row) > 0 else ""
    col_b = row[1].strip() if len(row) > 1 else ""
    col_j = row[9].strip() if len(row) > 9 else ""
    norm_a = normalize_label(col_a)
    norm_b = normalize_label(col_b)

    if norm_a == "item" and norm_b == "criteria":
        return None
    if norm_a in _SUMMARY_LABELS or norm_b in _SUMMARY_LABELS:
        return None
    if _NUMERIC_ITEM_RE.match(col_a):
        return None

    other_data_cells = [c.strip() for c in row[2:9] if c.strip()]
    if other_data_cells or col_j not in ("", "0", "0.0", "0.00"):
        return None

    if col_a and not col_b:
        return col_a
    if col_b and not col_a:
        return col_b
    return None


def find_end_row_before_total(rows: list[list[str]], start_row: int) -> int | None:
    """Find the 1-based row number immediately before the next `TOTAL` row from `start_row`."""
    if start_row < 1 or start_row > len(rows):
        return None
    for row_num in range(start_row, len(rows) + 1):
        if _is_total_row(rows[row_num - 1]):
            end_row = row_num - 1
            while end_row >= start_row and not any(c.strip() for c in rows[end_row - 1]):
                end_row -= 1
            return end_row if end_row >= start_row else row_num - 1
    return None


def suggest_team_blocks(rows: list[list[str]]) -> list[TeamRangeAnnotation]:
    """Automatically suggest all `(team_name_row, start, end)` blocks ending at TOTAL."""
    if not rows:
        return []

    header_row_num = 0
    for idx, row in enumerate(rows[:10], start=1):
        cells = [normalize_label(c) for c in row]
        if "item" in cells and "criteria" in cells:
            header_row_num = idx
            break

    suggestions: list[TeamRangeAnnotation] = []
    block_floor = header_row_num + 1

    for row_num in range(block_floor, len(rows) + 1):
        row = rows[row_num - 1]
        if not _is_total_row(row):
            continue

        end_row = row_num - 1
        while end_row >= block_floor and not any(c.strip() for c in rows[end_row - 1]):
            end_row -= 1

        if end_row < block_floor:
            block_floor = row_num + 1
            continue

        start_row: int | None = None
        for r_idx in range(block_floor, end_row + 1):
            col_a = rows[r_idx - 1][0].strip() if rows[r_idx - 1] else ""
            if _NUMERIC_ITEM_RE.match(col_a):
                start_row = r_idx
                break

        if start_row is None:
            start_row = block_floor + 1 if block_floor < end_row else end_row

        team_row: int | None = None
        for r_idx in range(start_row - 1, block_floor - 1, -1):
            candidate = rows[r_idx - 1]
            if not any(c.strip() for c in candidate):
                continue
            if _extract_team_header_label(candidate) is not None:
                team_row = r_idx
                break

        if team_row is not None and start_row <= end_row:
            suggestions.append(
                TeamRangeAnnotation(
                    team_name_row=team_row,
                    criteria_start_row=start_row,
                    criteria_end_row=end_row,
                )
            )

        block_floor = row_num + 1

    return suggestions


def is_kpi_worksheet(rows: list[list[str]]) -> bool:
    """Return True if the worksheet matches the stacked-block KPI header layout."""
    for row in rows[:10]:
        cells = [normalize_label(c) for c in row]
        if "item" in cells and "criteria" in cells and "weight" in cells:
            return True
    return False


def extract_teams_from_kpi_worksheet(rows: list[list[str]]) -> list[str]:
    """Extract all actual team names from a stacked-block KPI worksheet (preserving order)."""
    if not is_kpi_worksheet(rows):
        return []

    header_row_idx: int | None = None
    for idx, row in enumerate(rows[:10]):
        cells = [normalize_label(c) for c in row]
        if "item" in cells and "criteria" in cells:
            header_row_idx = idx
            break

    if header_row_idx is None:
        return []

    teams: list[str] = []
    seen_normalized: set[str] = set()

    for row in rows[header_row_idx + 1 :]:
        if not row or not any(c.strip() for c in row):
            continue
        team_label = _extract_team_header_label(row)
        if team_label is None:
            continue
        norm = normalize_label(team_label)
        if norm not in seen_normalized:
            seen_normalized.add(norm)
            teams.append(team_label)

    return teams


def parse_org_mapping_from_setting(rows: list[list[str]]) -> list[OrgMappingEntry]:
    """Parse `(unit, club, team)` mappings from a `Setting` / org mapping worksheet."""
    if not rows:
        return []

    header_idx: int | None = None
    unit_col: int | None = None
    club_col: int | None = None
    team_col: int | None = None

    for idx, row in enumerate(rows[:10]):
        norm_cells = [normalize_label(c) for c in row]
        if "club" in norm_cells and "team" in norm_cells:
            header_idx = idx
            club_col = norm_cells.index("club")
            team_col = norm_cells.index("team")
            if "unit" in norm_cells:
                unit_col = norm_cells.index("unit")
            break

    if header_idx is None:
        header_idx = 0
        club_col = 13
        team_col = 14

    entries: list[OrgMappingEntry] = []
    seen: set[tuple[str, str, str]] = set()

    for row in rows[header_idx + 1 :]:
        if club_col is None or team_col is None:
            continue
        if len(row) <= max(club_col, team_col):
            continue

        club_raw = _ZERO_WIDTH_RE.sub("", row[club_col]).strip()
        team_raw = _ZERO_WIDTH_RE.sub("", row[team_col]).strip()
        if not club_raw or not team_raw:
            continue
        if normalize_label(club_raw) == "club" and normalize_label(team_raw) == "team":
            continue

        unit_raw = (
            _ZERO_WIDTH_RE.sub("", row[unit_col]).strip()
            if unit_col is not None and unit_col < len(row)
            else ""
        )
        unit_val = unit_raw or club_raw
        key = (normalize_label(unit_val), normalize_label(club_raw), normalize_label(team_raw))
        if key not in seen:
            seen.add(key)
            entries.append(OrgMappingEntry(unit=unit_val, club=club_raw, team=team_raw))

    return entries


def recommend_unit_and_club(
    teams: list[str],
    org_entries: list[OrgMappingEntry],
) -> tuple[str, str]:
    """Recommend `(unit, club)` strictly from organizational mapping data (never guessed)."""
    if not teams or not org_entries:
        return "", ""

    by_team: dict[str, OrgMappingEntry] = {
        normalize_label(entry.team): entry for entry in org_entries
    }
    matched_pairs: list[tuple[str, str]] = []
    for team in teams:
        entry = by_team.get(normalize_label(team))
        if entry is not None:
            matched_pairs.append((entry.unit, entry.club))

    if not matched_pairs:
        return "", ""

    most_common_pair, _ = Counter(matched_pairs).most_common(1)[0]
    return most_common_pair
