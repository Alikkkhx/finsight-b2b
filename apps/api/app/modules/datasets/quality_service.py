"""Persist and read one scoped quality report per source and mapping."""

from threading import BoundedSemaphore
from zoneinfo import ZoneInfoNotFoundError

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.branches.models import Branch
from app.modules.datasets.dataset_source import (
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_access,
    source_mismatch,
    verified_csv_original,
)
from app.modules.datasets.mapping_apply import load_mapping_rules
from app.modules.datasets.quality_checks import scan_disbursement_quality
from app.modules.datasets.quality_models import QualityReport
from app.modules.datasets.quality_schemas import QualityReportResponse
from app.storage.adapter import S3ObjectStore


def _key(context, source, ref, ordinal):
    return {
        "organization_id": context.access.organization_id,
        "branch_id": source.branch_id,
        "dataset_version_id": ref.version_id,
        "mapping_version": ordinal,
    }


def _find(connection, key):
    table = QualityReport.__table__
    return connection.execute(select(table).filter_by(**key)).mappings().one_or_none()


def _response(ref, source, mapping, row):
    if (
        row["source_checksum"] != source.expected.sha256
        or row["mapping_checksum"] != mapping.checksum
    ):
        raise DatasetSourceError(
            409, "QUALITY_INPUT_MISMATCH", "Saved quality inputs do not match."
        )
    return QualityReportResponse(
        report_id=row["id"],
        dataset_id=ref.dataset_id,
        dataset_version_id=ref.version_id,
        mapping_id=mapping.mapping_id,
        mapping_version=mapping.mapping_version,
        state="rejected" if row["error_count"] else "validated",
        row_count=row["row_count"],
        error_count=row["error_count"],
        errors=row["errors"],
        created_at=row["created_at"],
    )


def find_quality_report(context, source, ref, mapping) -> QualityReportResponse | None:
    row = _find(context.connection, _key(context, source, ref, mapping.mapping_version))
    return _response(ref, source, mapping, row) if row is not None else None


def _require_active(context, source):
    status = context.connection.scalar(
        select(Branch.status).where(
            Branch.id == source.branch_id,
            Branch.organization_id == context.access.organization_id,
        )
    )
    if status != "active":
        raise DatasetSourceError(
            409, "QUALITY_STATE_CONFLICT", "This branch cannot accept validation."
        )


def _assert_same(source, mapping, current_source, current_mapping):
    if source != current_source:
        raise source_mismatch()
    if mapping != current_mapping:
        raise DatasetSourceError(
            409, "MAPPING_RULES_MISMATCH", "Saved mapping failed verification."
        )


def _unavailable():
    return DatasetSourceError(503, "QUALITY_UNAVAILABLE", "CSV quality validation is unavailable.")


def get_quality_report(
    engine, token, codec, ref: DatasetSourceRef, ordinal: int
) -> QualityReportResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            mapping, _ = load_mapping_rules(context, source, ref, ordinal)
            report = find_quality_report(context, source, ref, mapping)
            if report is None:
                raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
            return report
    except SQLAlchemyError, AuditWriteError, ValidationError:
        raise _unavailable() from None


def validate_quality(
    engine,
    token,
    codec,
    store: S3ObjectStore,
    ref: DatasetSourceRef,
    ordinal: int,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
) -> QualityReportResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            mapping, rules = load_mapping_rules(context, source, ref, ordinal)
            key = _key(context, source, ref, ordinal)
            existing = _find(context.connection, key)
            if existing is not None:
                return _response(ref, source, mapping, existing)
            _require_active(context, source)
        with dataset_file_slot(slots):
            try:
                with verified_csv_original(store, source) as (original, deadline):
                    report = scan_disbursement_quality(
                        original,
                        rules,
                        max_rows=max_rows,
                        max_columns=max_columns,
                        deadline=deadline,
                    )
            except DatasetSourceError:
                with dataset_source_access(engine, token, codec, ref) as (context, current_source):
                    current_mapping, _ = load_mapping_rules(context, current_source, ref, ordinal)
                    _assert_same(source, mapping, current_source, current_mapping)
                    _require_active(context, current_source)
                raise
            with dataset_source_access(engine, token, codec, ref) as (context, current_source):
                current_mapping, _ = load_mapping_rules(context, current_source, ref, ordinal)
                _assert_same(source, mapping, current_source, current_mapping)
                _require_active(context, current_source)
                table = QualityReport.__table__
                row = (
                    context.connection.execute(
                        insert(table)
                        .values(
                            **key,
                            source_checksum=source.expected.sha256,
                            mapping_checksum=mapping.checksum,
                            row_count=report.row_count,
                            error_count=report.error_count,
                            errors=[issue.model_dump() for issue in report.errors],
                        )
                        .on_conflict_do_nothing(constraint="pk_quality_reports")
                        .returning(*table.c)
                    )
                    .mappings()
                    .one_or_none()
                )
                if row is None:
                    row = _find(context.connection, key)
                else:
                    record_success(
                        context.connection,
                        AuditEvent(
                            organization_id=context.access.organization_id,
                            actor_kind="user",
                            actor_id=context.access.user_id,
                            branch_id=source.branch_id,
                            action="dataset.validate",
                            resource_type="quality_report",
                            resource_id=row["id"],
                            outcome="succeeded",
                            request_id=ref.request_id,
                        ),
                    )
                if row is None:
                    raise _unavailable()
                return _response(ref, source, mapping, row)
    except SQLAlchemyError, AuditWriteError, ValidationError, ZoneInfoNotFoundError:
        raise _unavailable() from None
