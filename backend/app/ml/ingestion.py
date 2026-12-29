"""Read a customer CSV and check it against the data contract."""

from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import BinaryIO

import pandas as pd

from app.ml import schema


class Severity(StrEnum):
    ERROR = "error"  # the file cannot be trusted; stop
    WARNING = "warning"  # safe to continue; the cleaning step handles it


@dataclass(frozen=True)
class ValidationIssue:
    severity: Severity
    rule: str
    column: str | None
    row_count: int
    message: str

    def as_dict(self) -> dict:
        return asdict(self)


class DataIngestionError(Exception):
    """The file could not be read as a CSV."""


class DataValidationError(Exception):
    """The file was read, but its contents break the data contract."""

    def __init__(self, issues: list[ValidationIssue]):
        self.issues = issues
        super().__init__("; ".join(issue.message for issue in issues))


def read_customer_csv(source: Path | BinaryIO) -> pd.DataFrame:
    """Load a CSV as text, with surrounding spaces removed and blanks turned into missing values.

    Everything stays text here so that a bad number is reported by validation
    instead of silently changing how pandas reads the whole column.
    """
    if isinstance(source, Path) and not source.is_file():
        raise DataIngestionError(f"File not found: {source}")
    try:
        frame = pd.read_csv(source, dtype="str", keep_default_na=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError as error:
        raise DataIngestionError("The file is empty") from error
    except (pd.errors.ParserError, UnicodeDecodeError) as error:
        raise DataIngestionError(f"The file is not a valid UTF-8 CSV: {error}") from error

    frame.columns = frame.columns.str.strip()
    frame = frame.apply(lambda column: column.str.strip())
    return frame.replace("", pd.NA)


def validate(frame: pd.DataFrame, *, require_target: bool = True) -> list[ValidationIssue]:
    """Return every problem found, so a user can fix a file in one pass.

    Set require_target=False for customers to be scored, whose outcome is not known yet.
    """
    required = [schema.ID_RAW, *schema.FEATURES_RAW]
    if require_target:
        required.append(schema.TARGET_RAW)

    missing_columns = [name for name in required if name not in frame.columns]
    if missing_columns:
        message = f"Missing required columns: {', '.join(missing_columns)}"
        return [ValidationIssue(Severity.ERROR, "missing_column", None, 0, message)]
    if frame.empty:
        return [ValidationIssue(Severity.ERROR, "no_rows", None, 0, "The file has no data rows")]

    issues = [
        *_check_unexpected_columns(frame),
        *_check_customer_ids(frame),
        *_check_categories(frame),
        *_check_numbers(frame),
        *_check_service_consistency(frame),
    ]
    if schema.TARGET_RAW in frame.columns:
        issues += _check_target(frame, require_target)
    return issues


def raise_on_errors(issues: list[ValidationIssue]) -> None:
    errors = [issue for issue in issues if issue.severity is Severity.ERROR]
    if errors:
        raise DataValidationError(errors)


def _issue(
    severity: Severity, rule: str, column: str | None, mask: pd.Series, text: str
) -> list[ValidationIssue]:
    """Build a one-item list when any row matches, or an empty list when none do."""
    count = int(mask.sum())
    if count == 0:
        return []
    prefix = f"{column}: " if column else ""
    return [ValidationIssue(severity, rule, column, count, f"{prefix}{count} row(s) {text}")]


def _check_unexpected_columns(frame: pd.DataFrame) -> list[ValidationIssue]:
    extra = [name for name in frame.columns if name not in schema.RENAME_MAP]
    if not extra:
        return []
    message = f"Ignoring unexpected columns: {', '.join(extra)}"
    return [ValidationIssue(Severity.WARNING, "unexpected_column", None, 0, message)]


def _check_customer_ids(frame: pd.DataFrame) -> list[ValidationIssue]:
    ids = frame[schema.ID_RAW]
    exact_copies = frame.duplicated() & ids.notna()
    # After exact copies are set aside, a repeated ID means two versions of one customer.
    conflicting = ids[~exact_copies].dropna().duplicated(keep=False)
    return [
        *_issue(Severity.ERROR, "missing_id", schema.ID_RAW, ids.isna(), "have no customer ID"),
        *_issue(
            Severity.ERROR,
            "conflicting_id",
            schema.ID_RAW,
            conflicting,
            "share an ID with a different record",
        ),
        *_issue(
            Severity.WARNING,
            "duplicate_row",
            schema.ID_RAW,
            exact_copies,
            "are exact copies and will be removed",
        ),
    ]


def _check_categories(frame: pd.DataFrame) -> list[ValidationIssue]:
    issues = []
    for column in schema.CATEGORICAL_COLUMNS:
        values = frame[column.raw_name]
        unknown = values.notna() & ~values.isin(column.allowed)
        allowed = ", ".join(column.allowed)
        issues += _issue(
            Severity.ERROR,
            "unknown_category",
            column.raw_name,
            unknown,
            f"have a value outside: {allowed}",
        )
        issues += _issue(
            Severity.WARNING, "missing_value", column.raw_name, values.isna(), "are missing"
        )
    return issues


def _check_numbers(frame: pd.DataFrame) -> list[ValidationIssue]:
    issues = []
    for column in schema.NUMERIC_COLUMNS:
        text = frame[column.raw_name]
        numbers = pd.to_numeric(text, errors="coerce")
        not_a_number = text.notna() & numbers.isna()
        out_of_range = numbers.notna() & ~numbers.between(column.minimum, column.maximum)
        issues += _issue(
            Severity.ERROR, "not_a_number", column.raw_name, not_a_number, "are not numbers"
        )
        issues += _issue(
            Severity.ERROR,
            "out_of_range",
            column.raw_name,
            out_of_range,
            f"are outside {column.minimum:g} to {column.maximum:g}",
        )
        if column.whole_number:
            fractional = numbers.notna() & ~out_of_range & (numbers % 1 != 0)
            issues += _issue(
                Severity.ERROR,
                "not_whole_number",
                column.raw_name,
                fractional,
                "are not whole numbers",
            )
        issues += _issue(
            Severity.WARNING, "missing_value", column.raw_name, text.isna(), "are missing"
        )
    return issues


def _check_service_consistency(frame: pd.DataFrame) -> list[ValidationIssue]:
    """An add-on must say "No internet service" exactly when the customer has no internet."""
    pairs = [("InternetService", name, schema.NO_INTERNET) for name in schema.INTERNET_ADDONS_RAW]
    pairs.append(("PhoneService", "MultipleLines", schema.NO_PHONE))

    issues = []
    for service, addon, no_service_label in pairs:
        both_known = frame[service].notna() & frame[addon].notna()
        has_no_service = frame[service].eq("No").fillna(False)
        says_no_service = frame[addon].eq(no_service_label).fillna(False)
        issues += _issue(
            Severity.ERROR,
            "inconsistent_service",
            addon,
            both_known & (has_no_service != says_no_service),
            f"contradict {service}",
        )
    return issues


def _check_target(frame: pd.DataFrame, require_target: bool) -> list[ValidationIssue]:
    values = frame[schema.TARGET_RAW]
    unknown = values.notna() & ~values.isin(schema.YES_NO)
    issues = _issue(
        Severity.ERROR, "unknown_category", schema.TARGET_RAW, unknown, "are not Yes or No"
    )
    if require_target:
        issues += _issue(
            Severity.ERROR, "missing_target", schema.TARGET_RAW, values.isna(), "have no outcome"
        )
    return issues
