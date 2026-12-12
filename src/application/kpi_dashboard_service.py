"""Application service for Step 3: Team KPI Completion Dashboard."""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import UTC, datetime

from src.application.worksheet_mapping_service import WorksheetReader
from src.infrastructure.kfp_worksheet_parser import (
    _parse_float,
    _parse_weight_ratio,
    extract_from_annotations,
    normalize_label,
    suggest_team_blocks,
)
from src.models.kpi_dashboard import (
    CriteriaChangeAlert,
    CriteriaChangeStatus,
    DashboardSnapshot,
    IssueCategory,
    IssueType,
    KPICriterionIssue,
    TeamMonthlyCompletion,
    TeamYearlyCompletion,
)
from src.models.source_file import (
    FileClassification,
    SourceFileRegistryRecord,
    VerificationStatus,
)
from src.models.worksheet_mapping import (
    ExtractedTeamCriteriaGroup,
    MappingVerificationStatus,
    WorksheetMappingRecord,
)
from src.repositories.criteria_change_repository import CriteriaChangeRepository
from src.repositories.source_registry_repository import SourceRegistryRepository
from src.repositories.worksheet_mapping_repository import WorksheetMappingRepository

logger = logging.getLogger(__name__)


class KPIDashboardService:
    """Computes team Setup/Actual completion, issues, yearly rollups, and criteria diffs."""

    def __init__(
        self,
        source_registry_repository: SourceRegistryRepository,
        mapping_repository: WorksheetMappingRepository,
        criteria_change_repository: CriteriaChangeRepository,
        sheets_reader: WorksheetReader,
    ) -> None:
        self._source_repo = source_registry_repository
        self._mapping_repo = mapping_repository
        self._change_repo = criteria_change_repository
        self._sheets = sheets_reader

    def _get_verified_monthly_files(self) -> list[SourceFileRegistryRecord]:
        return sorted(
            [
                r
                for r in self._source_repo.list_all()
                if r.verification_status == VerificationStatus.VERIFIED
                and r.confirmed_classification == FileClassification.MONTHLY_FILE
            ],
            key=lambda r: (r.confirmed_month or "", r.file_name.lower()),
        )

    def _get_confirmed_mappings(self) -> list[WorksheetMappingRecord]:
        return [
            m
            for m in self._mapping_repo.list_all()
            if m.verification_status == MappingVerificationStatus.CONFIRMED
        ]

    def _extract_groups_for_mapping(
        self,
        file_record: SourceFileRegistryRecord,
        mapping: WorksheetMappingRecord,
    ) -> list[ExtractedTeamCriteriaGroup]:
        """Read live worksheet rows using confirmed mapping without altering confirmations."""
        rows = self._sheets.read_rows(file_record.file_id, mapping.worksheet_name)
        if not rows:
            return mapping.extracted_groups

        annotations = mapping.annotations if mapping.file_id == file_record.file_id else []
        if not annotations:
            annotations = suggest_team_blocks(rows)
        if not annotations:
            return mapping.extracted_groups

        return extract_from_annotations(rows, annotations, mapping.column_mapping)

    @staticmethod
    def _evaluate_team_month(
        file_record: SourceFileRegistryRecord,
        mapping: WorksheetMappingRecord,
        group: ExtractedTeamCriteriaGroup,
    ) -> TeamMonthlyCompletion:
        month = file_record.confirmed_month or "UNVERIFIED"
        year = month[:4] if len(month) >= 4 and month[:4].isdigit() else "Unknown"
        unit = mapping.confirmed_unit or mapping.recommended_unit
        club = mapping.confirmed_club or mapping.recommended_club or unit

        total = len(group.criteria)
        setup_done = 0
        actual_done = 0
        missing_setup: list[str] = []
        missing_actual: list[str] = []
        issues: list[KPICriterionIssue] = []
        valid_weights_pct: list[float] = []

        for item in group.criteria:
            crit_label = item.criteria or f"Row {item.row_number}"
            ts_raw = item.target_score.strip()
            wt_raw = item.weight.strip()
            as_raw = item.actual_score.strip()

            ts_num = _parse_float(ts_raw) if ts_raw else None
            wt_ratio = _parse_weight_ratio(wt_raw) if wt_raw else None
            as_num = _parse_float(as_raw) if as_raw else None

            if not ts_raw:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        row_number=item.row_number,
                        criteria=crit_label,
                        issue_category=IssueCategory.INCOMPLETE_DATA,
                        issue_type=IssueType.MISSING_TARGET_SCORE,
                        detail="Target Score is missing.",
                    )
                )
            elif ts_num is None:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        row_number=item.row_number,
                        criteria=crit_label,
                        issue_category=IssueCategory.VALIDATION_ISSUE,
                        issue_type=IssueType.INVALID_NUMERIC_VALUE,
                        detail=f"Target Score '{ts_raw}' is not numeric.",
                    )
                )

            if not wt_raw:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        row_number=item.row_number,
                        criteria=crit_label,
                        issue_category=IssueCategory.INCOMPLETE_DATA,
                        issue_type=IssueType.MISSING_WEIGHT,
                        detail="Weight is missing.",
                    )
                )
            elif wt_ratio is None:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        row_number=item.row_number,
                        criteria=crit_label,
                        issue_category=IssueCategory.VALIDATION_ISSUE,
                        issue_type=IssueType.INVALID_NUMERIC_VALUE,
                        detail=f"Weight '{wt_raw}' is not numeric.",
                    )
                )
            else:
                valid_weights_pct.append(wt_ratio * 100.0)

            if not as_raw:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        row_number=item.row_number,
                        criteria=crit_label,
                        issue_category=IssueCategory.INCOMPLETE_DATA,
                        issue_type=IssueType.MISSING_ACTUAL_SCORE,
                        detail="Actual Score is missing.",
                    )
                )
            elif as_num is None:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        row_number=item.row_number,
                        criteria=crit_label,
                        issue_category=IssueCategory.VALIDATION_ISSUE,
                        issue_type=IssueType.INVALID_NUMERIC_VALUE,
                        detail=f"Actual Score '{as_raw}' is not numeric.",
                    )
                )

            if ts_num is not None and wt_ratio is not None:
                setup_done += 1
            else:
                missing_setup.append(crit_label)

            if as_num is not None:
                actual_done += 1
            else:
                missing_actual.append(crit_label)

        if valid_weights_pct:
            total_weight = round(sum(valid_weights_pct), 2)
            if abs(total_weight - 100.0) > 0.5:
                issues.append(
                    KPICriterionIssue(
                        team_name=group.team_name,
                        unit=unit,
                        club=club,
                        worksheet_name=mapping.worksheet_name,
                        reporting_month=month,
                        year=year,
                        criteria="Team Weight Total",
                        issue_category=IssueCategory.VALIDATION_ISSUE,
                        issue_type=IssueType.WEIGHT_SUM_NOT_100,
                        detail=f"Total weight is {total_weight:.1f}% (expected 100%).",
                    )
                )

        setup_pct = round((setup_done / total) * 100.0, 1) if total > 0 else 0.0
        actual_pct = round((actual_done / total) * 100.0, 1) if total > 0 else 0.0

        return TeamMonthlyCompletion(
            team_name=group.team_name,
            unit=unit,
            club=club,
            worksheet_name=mapping.worksheet_name,
            file_id=file_record.file_id,
            file_name=file_record.file_name,
            reporting_month=month,
            year=year,
            total_criteria=total,
            setup_completed_count=setup_done,
            actual_completed_count=actual_done,
            setup_completion_pct=setup_pct,
            actual_completion_pct=actual_pct,
            missing_setup_criteria=missing_setup,
            missing_actual_criteria=missing_actual,
            criteria_rows=list(group.criteria),
            issues=issues,
        )

    def _detect_criteria_changes(
        self,
        monthly_records: list[TeamMonthlyCompletion],
    ) -> list[CriteriaChangeAlert]:
        by_team: dict[str, list[TeamMonthlyCompletion]] = defaultdict(list)
        for rec in monthly_records:
            by_team[normalize_label(rec.team_name)].append(rec)

        persisted_by_key = {c.change_key: c for c in self._change_repo.list_all()}
        alerts: list[CriteriaChangeAlert] = []

        for team_months in by_team.values():
            ordered = sorted(team_months, key=lambda r: r.reporting_month)
            for prev_rec, curr_rec in zip(ordered, ordered[1:], strict=False):
                prev_map = {
                    normalize_label(c.criteria): c.criteria
                    for c in prev_rec.criteria_rows
                    if c.criteria.strip()
                }
                curr_map = {
                    normalize_label(c.criteria): c.criteria
                    for c in curr_rec.criteria_rows
                    if c.criteria.strip()
                }
                added = [curr_map[k] for k in curr_map if k not in prev_map]
                removed = [prev_map[k] for k in prev_map if k not in curr_map]
                if not added and not removed:
                    continue

                key = (
                    curr_rec.team_name.strip().lower(),
                    prev_rec.reporting_month,
                    curr_rec.reporting_month,
                )
                existing = persisted_by_key.get(key)
                if existing is not None:
                    alerts.append(
                        existing.model_copy(
                            update={
                                "added_criteria": added,
                                "removed_criteria": removed,
                            }
                        )
                    )
                else:
                    alerts.append(
                        CriteriaChangeAlert(
                            team_name=curr_rec.team_name,
                            unit=curr_rec.unit,
                            club=curr_rec.club,
                            from_month=prev_rec.reporting_month,
                            to_month=curr_rec.reporting_month,
                            added_criteria=added,
                            removed_criteria=removed,
                            status=CriteriaChangeStatus.PENDING_REVIEW,
                        )
                    )

        return sorted(alerts, key=lambda a: (a.to_month, a.team_name.lower()), reverse=True)

    @staticmethod
    def _build_yearly_completions(
        monthly_records: list[TeamMonthlyCompletion],
    ) -> list[TeamYearlyCompletion]:
        by_team_year: dict[tuple[str, str], list[TeamMonthlyCompletion]] = defaultdict(list)
        for rec in monthly_records:
            by_team_year[(normalize_label(rec.team_name), rec.year)].append(rec)

        yearly: list[TeamYearlyCompletion] = []
        for (_norm_team, year), recs in by_team_year.items():
            ordered = sorted(recs, key=lambda r: r.reporting_month)
            total_c = sum(r.total_criteria for r in ordered)
            setup_c = sum(r.setup_completed_count for r in ordered)
            actual_c = sum(r.actual_completed_count for r in ordered)
            yearly.append(
                TeamYearlyCompletion(
                    team_name=ordered[-1].team_name,
                    unit=ordered[-1].unit,
                    club=ordered[-1].club,
                    year=year,
                    months_tracked=len(ordered),
                    total_criteria=total_c,
                    setup_completed_count=setup_c,
                    actual_completed_count=actual_c,
                    setup_completion_pct=round((setup_c / total_c) * 100.0, 1) if total_c else 0.0,
                    actual_completion_pct=(
                        round((actual_c / total_c) * 100.0, 1) if total_c else 0.0
                    ),
                    monthly_records=ordered,
                )
            )
        return sorted(yearly, key=lambda y: (y.year, y.team_name.lower()), reverse=True)

    def refresh_dashboard_data(self, now: datetime | None = None) -> DashboardSnapshot:
        """Fetch latest live KPI values across all verified monthly files safely."""
        current_time = now or datetime.now(UTC)
        verified_files = self._get_verified_monthly_files()
        confirmed_mappings = self._get_confirmed_mappings()

        mappings_by_file: dict[str, list[WorksheetMappingRecord]] = defaultdict(list)
        template_by_ws_name: dict[str, WorksheetMappingRecord] = {}
        for mapping in confirmed_mappings:
            mappings_by_file[mapping.file_id].append(mapping)
            template_by_ws_name.setdefault(mapping.worksheet_name, mapping)

        monthly_completions: list[TeamMonthlyCompletion] = []
        all_issues: list[KPICriterionIssue] = []

        for file_rec in verified_files:
            file_mappings = mappings_by_file.get(file_rec.file_id)
            if not file_mappings and template_by_ws_name:
                # Reuse confirmed worksheet templates for other verified monthly files.
                try:
                    tabs = {t for t, _gid in self._sheets.list_worksheets(file_rec.file_id)}
                    file_mappings = [
                        tpl for ws_name, tpl in template_by_ws_name.items() if ws_name in tabs
                    ]
                except Exception as exc:
                    logger.warning("Could not list worksheets for %s: %s", file_rec.file_name, exc)
                    file_mappings = []

            for mapping in file_mappings or []:
                try:
                    groups = self._extract_groups_for_mapping(file_rec, mapping)
                except Exception as exc:
                    logger.warning(
                        "Skipping %s / %s during dashboard refresh: %s",
                        file_rec.file_name,
                        mapping.worksheet_name,
                        exc,
                    )
                    continue

                for group in groups:
                    mc = self._evaluate_team_month(file_rec, mapping, group)
                    monthly_completions.append(mc)
                    all_issues.extend(mc.issues)

        yearly_completions = self._build_yearly_completions(monthly_completions)
        change_alerts = self._detect_criteria_changes(monthly_completions)

        return DashboardSnapshot(
            refreshed_at=current_time,
            verified_files_count=len(verified_files),
            confirmed_mappings_count=len(confirmed_mappings),
            monthly_completions=sorted(
                monthly_completions,
                key=lambda r: (r.reporting_month, r.team_name.lower()),
                reverse=True,
            ),
            yearly_completions=yearly_completions,
            issues=all_issues,
            criteria_change_alerts=change_alerts,
        )

    def verify_criteria_change(
        self,
        alert: CriteriaChangeAlert,
        actor: str = "admin",
        notes: str = "",
        now: datetime | None = None,
    ) -> CriteriaChangeAlert:
        """Persist Admin verification that a cross-month KPI criteria change is valid."""
        verified = alert.model_copy(
            update={
                "status": CriteriaChangeStatus.VERIFIED_VALID,
                "verified_by": actor,
                "verified_at": now or datetime.now(UTC),
                "notes": notes.strip(),
            }
        )
        return self._change_repo.upsert(verified)
