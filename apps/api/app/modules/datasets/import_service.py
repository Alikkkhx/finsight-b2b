"""Stage all rows of an authorized, validated disbursement version atomically."""

from dataclasses import dataclass
from itertools import batched
from threading import BoundedSemaphore
from zoneinfo import ZoneInfoNotFoundError

from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.branches.models import Branch
from app.modules.datasets.dataset_source import (
    DatasetSource,
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_access,
    verified_csv_original,
)
from app.modules.datasets.disbursement_rows import map_disbursements
from app.modules.datasets.import_models import ImportRun, StagedDisbursement
from app.modules.datasets.import_schemas import ImportResponse
from app.modules.datasets.mapping_apply import load_mapping_rules
from app.modules.datasets.mapping_schemas import MappingRequest, MappingResponse
from app.modules.datasets.quality_schemas import QualityReportResponse
from app.modules.datasets.quality_service import find_quality_report
from app.storage.adapter import S3ObjectStore

_BATCH_SIZE = 500


@dataclass(frozen=True, slots=True)
class _Inputs:
    source: DatasetSource
    mapping: MappingResponse
    rules: MappingRequest
    report: QualityReportResponse


def _inputs(context, source, ref, ordinal):
    mapping, rules = load_mapping_rules(context, source, ref, ordinal)
    report = find_quality_report(context, source, ref, mapping)
    if report is None or report.state != "validated":
        raise DatasetSourceError(
            409, "IMPORT_REQUIRES_VALIDATION", "A validated report is required."
        )
    return _Inputs(source, mapping, rules, report)


def _require_active(context, branch_id):
    status = context.connection.scalar(
        select(Branch.status).where(
            Branch.id == branch_id,
            Branch.organization_id == context.access.organization_id,
        )
    )
    if status != "active":
        raise DatasetSourceError(409, "IMPORT_STATE_CONFLICT", "This branch cannot accept imports.")


def _scope(context, ref, source, ordinal):
    return {
        "organization_id": context.access.organization_id,
        "branch_id": source.branch_id,
        "dataset_version_id": ref.version_id,
        "mapping_version": ordinal,
    }


def _find(connection, scope):
    return connection.execute(
        select(ImportRun.id, ImportRun.row_count, ImportRun.created_at).filter_by(**scope)
    ).one_or_none()


def _receipt(ref, inputs, run):
    return ImportResponse(
        import_id=run.id,
        dataset_id=ref.dataset_id,
        dataset_version_id=ref.version_id,
        mapping_id=inputs.mapping.mapping_id,
        mapping_version=inputs.mapping.mapping_version,
        report_id=inputs.report.report_id,
        row_count=run.row_count,
        state="staged",
        created_at=run.created_at,
    )


def _persist(context, ref, scope, rows):
    connection = context.connection
    # Bound the complete write even when it spans multiple batches.
    connection.execute(text("SET LOCAL transaction_timeout = '15s'"))
    run = connection.execute(
        insert(ImportRun.__table__)
        .values(**scope, row_count=len(rows))
        .on_conflict_do_nothing(constraint="pk_import_runs")
        .returning(ImportRun.id, ImportRun.row_count, ImportRun.created_at)
    ).one_or_none()
    if run is None:
        return _find(connection, scope)

    organization_id, branch_id = scope["organization_id"], scope["branch_id"]
    parameters = (
        {
            "organization_id": organization_id,
            "branch_id": branch_id,
            "import_id": run.id,
            "row_number": row_number,
            "event_key": item.event_key,
            "loan_key": item.loan_key,
            "application_key": item.application_key,
            "disbursement_at": item.disbursement_at,
            "amount": item.amount,
            "currency": item.currency,
            "status": item.status,
        }
        for row_number, item in enumerate(rows, 2)
    )
    for batch in batched(parameters, _BATCH_SIZE):
        connection.execute(StagedDisbursement.__table__.insert(), list(batch))

    record_success(
        connection,
        AuditEvent(
            organization_id=organization_id,
            actor_kind="user",
            actor_id=context.access.user_id,
            branch_id=branch_id,
            action="dataset.import",
            resource_type="import_run",
            resource_id=run.id,
            outcome="succeeded",
            request_id=ref.request_id,
        ),
    )
    return run


def _unavailable() -> DatasetSourceError:
    return DatasetSourceError(503, "IMPORT_UNAVAILABLE", "CSV staging import is unavailable.")


def import_disbursements(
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
) -> ImportResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            inputs = _inputs(context, source, ref, ordinal)
            scope = _scope(context, ref, source, ordinal)
            existing = _find(context.connection, scope)
            if existing is not None:
                return _receipt(ref, inputs, existing)
            _require_active(context, source.branch_id)

        with dataset_file_slot(slots):
            try:
                with verified_csv_original(store, inputs.source) as (original, deadline):
                    rows = map_disbursements(
                        original,
                        inputs.rules,
                        max_rows=max_rows,
                        max_columns=max_columns,
                        deadline=deadline,
                    )
            except DatasetSourceError:
                with dataset_source_access(engine, token, codec, ref) as (context, source):
                    _require_active(context, source.branch_id)
                    _inputs(context, source, ref, ordinal)
                raise
            with dataset_source_access(engine, token, codec, ref) as (context, source):
                current = _inputs(context, source, ref, ordinal)
                _require_active(context, source.branch_id)
                if current != inputs or len(rows) != current.report.row_count:
                    raise DatasetSourceError(
                        409, "IMPORT_INPUT_MISMATCH", "The staged rows do not match validation."
                    )
                run = _persist(context, ref, scope, rows)
                if run is None:
                    raise _unavailable()
                return _receipt(ref, current, run)
    except SQLAlchemyError, AuditWriteError, ValidationError, ZoneInfoNotFoundError:
        raise _unavailable() from None
