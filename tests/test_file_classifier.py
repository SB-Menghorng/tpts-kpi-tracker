"""Unit tests for deterministic source file classification and month extraction."""

from __future__ import annotations

import pytest

from src.application.file_classifier import FileClassifier
from src.models.source_file import DiscoveredDriveFile, FileClassification


@pytest.mark.parametrize(
    ("file_name", "expected_month"),
    [
        ("KFP Executive KPI Dashboard 2026 November", "2026-11"),
        ("KPI Report January 2026", "2026-01"),
        ("2026-03 Team Performance", "2026-03"),
        ("Performance_Mar_2026.xlsx", "2026-03"),
        ("09-2026 KPI Summary", "2026-09"),
        ("2026_12_Final_KPI", "2026-12"),
    ],
)
def test_classifier_identifies_monthly_files_and_normalizes_month(
    file_name: str, expected_month: str
) -> None:
    classifier = FileClassifier()
    drive_file = DiscoveredDriveFile(file_id="f-1", file_name=file_name)

    suggestion = classifier.classify(drive_file)

    assert suggestion.suggested_classification == FileClassification.MONTHLY_FILE
    assert suggestion.suggested_month == expected_month
    assert suggestion.confidence == "HIGH"
    assert suggestion.detection_reason


@pytest.mark.parametrize(
    "file_name",
    [
        "360_v2",
        "HR Employee Directory",
        "Team Roster & Mapping",
        "KPI Settings and Metadata",
        "Org Crosswalk Reference",
    ],
)
def test_classifier_identifies_metadata_files(file_name: str) -> None:
    classifier = FileClassifier()
    drive_file = DiscoveredDriveFile(file_id="f-2", file_name=file_name)

    suggestion = classifier.classify(drive_file)

    assert suggestion.suggested_classification == FileClassification.METADATA_FILE
    assert suggestion.suggested_month is None
    assert suggestion.detection_reason


def test_classifier_falls_back_to_other_unknown_when_ambiguous() -> None:
    classifier = FileClassifier()
    drive_file = DiscoveredDriveFile(file_id="f-3", file_name="Working Notes")

    suggestion = classifier.classify(drive_file)

    assert suggestion.suggested_classification == FileClassification.OTHER_UNKNOWN
    assert suggestion.suggested_month is None
    assert suggestion.confidence == "LOW"


def test_classifier_uses_sheet_names_when_filename_is_generic_metadata() -> None:
    classifier = FileClassifier()
    drive_file = DiscoveredDriveFile(
        file_id="f-4",
        file_name="Company Master",
        sheet_names=["Setting", "user", "Teams"],
    )

    suggestion = classifier.classify(drive_file)

    assert suggestion.suggested_classification == FileClassification.METADATA_FILE
    assert suggestion.suggested_month is None
