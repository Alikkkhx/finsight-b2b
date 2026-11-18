"""Check staged disbursements against exact, verified branch reference files."""

from dataclasses import dataclass
from threading import BoundedSemaphore
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.service import AuditWriteError
from app.modules.datasets.csv_preview import CSV_DELIMITER_CHARS, csv_records
from app.modules.datasets.dataset_source import (
    DatasetSource,
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_access,
    dataset_source_for,
    verified_csv_original,
)
from app.modules.datasets.disbursement_rows import valid_disbursement_key
from app.modules.datasets.import_models import ImportRun, StagedDisbursement
from app.modules.datasets.quality_schemas import MAX_ISSUES
from app.modules.datasets.reconciliation_schemas import (
    ReconcileRequest,
    ReconcileResponse,
    ReconciliationIssue,
    ReferenceFile,
)
from app.storage.adapter import S3ObjectStore

ReferenceKind = Literal["applications", "loans"]


class ReferenceError(DatasetSourceError):
    def __init__(self, kind: ReferenceKind, error: DatasetSourceError):
        super().__init__(error.status, error.code, str(error), row=error.row)
        self.kind = kind


@dataclass(frozen=True, slots=True)
class ReconciliationSources:
    disbursements: DatasetSource
    applications: DatasetSource
    loans: DatasetSource
    row_count: int
    mapping_version: int


def _reference(context, source, specified: ReferenceFile, kind: ReferenceKind) -> DatasetSource:
    reference = dataset_source_for(
        context.connection,
        context.access,
        specified.dataset_version_id,
        branch_id=source.branch_id,
    )
    if (reference.kind, reference.schema_version) != (kind, 1):
        raise ReferenceError(
            kind, DatasetSourceError(422, "REFERENCE_SCHEMA_MISMATCH", "Wrong reference schema.")
        )
    return reference


def reconciliation_sources(
    context, source, ref, command: ReconcileRequest
) -> ReconciliationSources:
    run = context.connection.execute(
        select(ImportRun.row_count, ImportRun.mapping_version).where(
            ImportRun.organization_id == context.access.organization_id,
            ImportRun.branch_id == source.branch_id,
            ImportRun.dataset_version_id == ref.version_id,
            ImportRun.id == command.import_id,
        )
    ).one_or_none()
    if run is None:
        raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
    return ReconciliationSources(
        source,
        _reference(context, source, command.applications, "applications"),
        _reference(context, source, command.loans, "loans"),
        run.row_count,
        run.mapping_version,
    )


def read_reference_keys(
    store, source, specified, kind: ReferenceKind, *, max_rows, max_columns
) -> dict[str, tuple[int, str]]:
    key_name = "application_key" if kind == "applications" else "loan_key"
    try:
        with (
            verified_csv_original(store, source) as (original, deadline),
            csv_records(
                original,
                CSV_DELIMITER_CHARS[specified.delimiter],
                max_rows=max_rows,
                max_columns=max_columns,
                deadline=deadline,
            ) as (columns, records),
        ):
            if key_name not in columns or "application_key" not in columns:
                raise DatasetSourceError(
                    422,
                    "REFERENCE_HEADER_MISSING",
                    "A required reference column is missing.",
                    row=1,
                )
            key_index = columns.index(key_name)
            application_index = columns.index("application_key")
            references = {}
            for row, values in enumerate(records, 2):
                key, application = values[key_index], values[application_index]
                if not valid_disbursement_key(key) or not valid_disbursement_key(application):
                    raise DatasetSourceError(
                        422, "INVALID_REFERENCE_KEY", "A reference key is invalid.", row=row
                    )
                if key in references:
                    raise DatasetSourceError(
                        422, "DUPLICATE_REFERENCE_KEY", "A reference key is repeated.", row=row
                    )
                references[key] = (row, application)
            return references
    except DatasetSourceError as error:
        raise ReferenceError(kind, error) from None


def compare_disbursement_links(
    context, sources, ref, command, applications, loans
) -> ReconcileResponse:
    errors: list[ReconciliationIssue] = []
    error_count = 0

    def add(source, row, field, code):
        nonlocal error_count
        error_count += 1
        if len(errors) < MAX_ISSUES:
            errors.append(ReconciliationIssue(source=source, row=row, field=field, code=code))

    for row, application in loans.values():
        if application not in applications:
            add("loans", row, "application_key", "APPLICATION_NOT_FOUND")

    rows = context.connection.execute(
        select(
            StagedDisbursement.row_number,
            StagedDisbursement.loan_key,
            StagedDisbursement.application_key,
        )
        .where(
            StagedDisbursement.organization_id == context.access.organization_id,
            StagedDisbursement.branch_id == sources.disbursements.branch_id,
            StagedDisbursement.import_id == command.import_id,
        )
        .order_by(StagedDisbursement.row_number)
    )
    disbursement_count = 0
    for row, loan, application in rows:
        disbursement_count += 1
        if row != disbursement_count + 1:
            raise _unavailable()
        if application not in applications:
            add("disbursements", row, "application_key", "APPLICATION_NOT_FOUND")
        link = loans.get(loan)
        if link is None:
            add("disbursements", row, "loan_key", "LOAN_NOT_FOUND")
        elif link[1] != application:
            add("disbursements", row, "application_key", "LOAN_APPLICATION_MISMATCH")

    if disbursement_count != sources.row_count:
        raise _unavailable()
    return ReconcileResponse(
        dataset_id=ref.dataset_id,
        dataset_version_id=ref.version_id,
        import_id=command.import_id,
        mapping_version=sources.mapping_version,
        applications=command.applications,
        loans=command.loans,
        state="rejected" if error_count else "matched",
        disbursement_count=disbursement_count,
        error_count=error_count,
        errors=errors,
    )


def _unavailable():
    return DatasetSourceError(503, "RECONCILIATION_UNAVAILABLE", "Reconciliation is unavailable.")


def reconcile_disbursements(
    engine,
    token,
    codec,
    store: S3ObjectStore,
    ref: DatasetSourceRef,
    command: ReconcileRequest,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
) -> ReconcileResponse:
    try:
        with dataset_source_access(engine, token, codec, ref) as (context, source):
            sources = reconciliation_sources(context, source, ref, command)

        with dataset_file_slot(slots):
            try:
                applications = read_reference_keys(
                    store,
                    sources.applications,
                    command.applications,
                    "applications",
                    max_rows=max_rows,
                    max_columns=max_columns,
                )
                loans = read_reference_keys(
                    store,
                    sources.loans,
                    command.loans,
                    "loans",
                    max_rows=max_rows,
                    max_columns=max_columns,
                )
            except DatasetSourceError:
                with dataset_source_access(engine, token, codec, ref) as (context, source):
                    if reconciliation_sources(context, source, ref, command) != sources:
                        raise _unavailable() from None
                raise
            with dataset_source_access(engine, token, codec, ref) as (context, source):
                if reconciliation_sources(context, source, ref, command) != sources:
                    raise _unavailable()
                return compare_disbursement_links(
                    context, sources, ref, command, applications, loans
                )
    except SQLAlchemyError, AuditWriteError:
        raise _unavailable() from None
