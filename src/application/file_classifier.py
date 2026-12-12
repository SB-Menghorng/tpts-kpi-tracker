"""Deterministic filename and metadata classifier for discovered Drive files."""

from __future__ import annotations

import re

from src.models.source_file import (
    ClassificationSuggestion,
    DiscoveredDriveFile,
    FileClassification,
)

_MONTH_NAMES: dict[str, int] = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_MONTH_ALT = "|".join(sorted(_MONTH_NAMES.keys(), key=len, reverse=True))
_YEAR_FIRST_NUMERIC = re.compile(r"(?<!\d)(20\d{2})[-_/ ](0?[1-9]|1[0-2])(?!\d)")
_MONTH_FIRST_NUMERIC = re.compile(r"(?<!\d)(0?[1-9]|1[0-2])[-_/ ](20\d{2})(?!\d)")
_YEAR_THEN_NAME = re.compile(
    rf"(?<![A-Za-z0-9])(20\d{{2}})[\s._-]+({_MONTH_ALT})(?![A-Za-z0-9])", re.IGNORECASE
)
_NAME_THEN_YEAR = re.compile(
    rf"(?<![A-Za-z0-9])({_MONTH_ALT})[\s._-]+(20\d{{2}})(?![A-Za-z0-9])", re.IGNORECASE
)

_METADATA_KEYWORDS = (
    "360",
    "metadata",
    "directory",
    "roster",
    "setting",
    "settings",
    "mapping",
    "crosswalk",
    "reference",
    "template",
    "config",
    "user",
)


class FileClassifier:
    """Suggests file classification and reporting month without auto-verifying."""

    @staticmethod
    def extract_month(text: str) -> str | None:
        """Extract a normalized YYYY-MM reporting month from text if unambiguously present."""
        if not text:
            return None

        for pattern, year_idx, month_idx, is_named in (
            (_YEAR_THEN_NAME, 1, 2, True),
            (_NAME_THEN_YEAR, 2, 1, True),
            (_YEAR_FIRST_NUMERIC, 1, 2, False),
            (_MONTH_FIRST_NUMERIC, 2, 1, False),
        ):
            match = pattern.search(text)
            if not match:
                continue
            year = int(match.group(year_idx))
            raw_month = match.group(month_idx).lower()
            month = _MONTH_NAMES[raw_month] if is_named else int(raw_month)
            return f"{year:04d}-{month:02d}"

        return None

    def classify(self, drive_file: DiscoveredDriveFile) -> ClassificationSuggestion:
        """Suggest a classification for a discovered Drive file."""
        detected_month = self.extract_month(drive_file.file_name)
        if detected_month is not None:
            return ClassificationSuggestion(
                suggested_classification=FileClassification.MONTHLY_FILE,
                suggested_month=detected_month,
                detection_reason=f"Detected reporting month {detected_month} in file name.",
                confidence="HIGH",
            )

        lowered_name = drive_file.file_name.lower()
        name_tokens = [kw for kw in _METADATA_KEYWORDS if kw in lowered_name]
        if name_tokens:
            return ClassificationSuggestion(
                suggested_classification=FileClassification.METADATA_FILE,
                suggested_month=None,
                detection_reason=(
                    f"Detected metadata keyword(s) in file name: {', '.join(name_tokens)}."
                ),
                confidence="MEDIUM",
            )

        lowered_tabs = " ".join(drive_file.sheet_names).lower()
        tab_tokens = [kw for kw in _METADATA_KEYWORDS if kw in lowered_tabs]
        if tab_tokens:
            return ClassificationSuggestion(
                suggested_classification=FileClassification.METADATA_FILE,
                suggested_month=None,
                detection_reason=(
                    f"Detected metadata keyword(s) in sheet tabs: {', '.join(tab_tokens)}."
                ),
                confidence="MEDIUM",
            )

        return ClassificationSuggestion(
            suggested_classification=FileClassification.OTHER_UNKNOWN,
            suggested_month=None,
            detection_reason="No unambiguous reporting month or metadata signal detected.",
            confidence="LOW",
        )
