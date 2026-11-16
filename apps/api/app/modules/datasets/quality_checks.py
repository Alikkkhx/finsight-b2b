"""Scan all well-formed CSV records while retaining only bounded diagnostics."""

from dataclasses import dataclass
from typing import BinaryIO

from app.modules.datasets.disbursement_rows import (
    DisbursementValueError,
    convert_disbursement_cell,
    mapped_csv_records,
)
from app.modules.datasets.mapping_schemas import MappingRequest
from app.modules.datasets.quality_schemas import MAX_ISSUES, IssueCode, QualityIssue


@dataclass(frozen=True, slots=True)
class QualityScan:
    row_count: int
    error_count: int
    errors: list[QualityIssue]


def scan_disbursement_quality(
    original: BinaryIO,
    rules: MappingRequest,
    *,
    max_rows: int,
    max_columns: int,
    deadline: float,
) -> QualityScan:
    with mapped_csv_records(
        original, rules, max_rows=max_rows, max_columns=max_columns, deadline=deadline
    ) as (selected, records):
        seen_keys: set[str] = set()
        errors: list[QualityIssue] = []
        row_count = 0
        error_count = 0
        for row, values in enumerate(records, 2):
            row_count += 1
            for index, rule in selected:
                code: IssueCode | None = None
                try:
                    value = convert_disbursement_cell(values[index], rule, row)
                except DisbursementValueError as error:
                    code = error.code
                else:
                    if rule.target_field == "event_key" and isinstance(value, str):
                        if value in seen_keys:
                            code = "DUPLICATE_EVENT_KEY"
                        seen_keys.add(value)
                if code is not None:
                    error_count += 1
                    if len(errors) < MAX_ISSUES:
                        errors.append(QualityIssue(row=row, field=rule.target_field, code=code))
        return QualityScan(row_count, error_count, errors)
