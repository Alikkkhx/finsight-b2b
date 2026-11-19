"""Check exact release inputs outside transactions and commit one immutable verdict."""

from dataclasses import dataclass
from hashlib import sha256
from threading import BoundedSemaphore
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import record_success
from app.modules.branches.models import Branch
from app.modules.datasets.coverage_control import population_digest
from app.modules.datasets.dataset_source import (
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_for,
    verified_csv_original,
)
from app.modules.datasets.disbursement_rows import map_disbursements
from app.modules.datasets.mapping_apply import load_mapping_rules
from app.modules.datasets.mapping_schemas import MappingRequest
from app.modules.datasets.models import DatasetVersion
from app.modules.datasets.quality_service import find_quality_report
from app.modules.datasets.reconciliation_schemas import ReconcileRequest
from app.modules.datasets.reconciliation_service import (
    ReconciliationSources,
    compare_disbursement_links,
    read_reference_keys,
    reconciliation_sources,
)
from app.modules.datasets.release_schemas import DraftReleaseResponse
from app.modules.datasets.release_service import read_draft_release, release_request
from app.modules.datasets.release_validation_models import CoverageControl, ReleaseValidation
from app.modules.datasets.release_validation_schemas import (
    CoverageControlInput,
    ReleaseIssue,
    ReleaseValidationResponse,
)


@dataclass(frozen=True)
class _Inputs:
    draft: DraftReleaseResponse
    ref: DatasetSourceRef
    command: ReconcileRequest
    sources: ReconciliationSources
    rules: MappingRequest
    control: CoverageControlInput | None
    checksum: str


def _load_inputs(context, draft, control_id, request_id) -> _Inputs:
    version = draft.disbursements.dataset_version_id
    dataset_id = context.connection.scalar(
        select(DatasetVersion.dataset_id).where(
            DatasetVersion.organization_id == context.access.organization_id,
            DatasetVersion.id == version,
        )
    )
    ref = DatasetSourceRef(dataset_id, version, request_id)
    source = dataset_source_for(
        context.connection, context.access, version, branch_id=draft.branch_id
    )
    command = ReconcileRequest(
        dataset_version_id=version,
        import_id=draft.disbursements.import_id,
        applications=draft.applications,
        loans=draft.loans,
    )
    sources = reconciliation_sources(context, source, ref, command)
    mapping, rules = load_mapping_rules(context, source, ref, sources.mapping_version)
    quality = find_quality_report(context, source, ref, mapping)
    if quality is None or quality.state != "validated":
        raise DatasetSourceError(409, "RELEASE_INPUT_MISMATCH", "Release inputs are inconsistent.")
    control = None
    control_checksum = ""
    if control_id is not None:
        row = (
            context.connection.execute(
                select(CoverageControl.__table__).where(
                    CoverageControl.organization_id == context.access.organization_id,
                    CoverageControl.branch_id == draft.branch_id,
                    CoverageControl.id == control_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
        control = CoverageControlInput(
            control_id=row["id"],
            reference=row["reference"],
            profile=row["profile"],
            coverage_start=row["coverage_start"],
            as_of=row["as_of"],
            **row["expected"],
        )
        control_checksum = sha256(control.model_dump_json().encode()).hexdigest()
        if control_checksum != row["checksum"]:
            raise DatasetSourceError(
                409, "RELEASE_INPUT_MISMATCH", "Coverage control is inconsistent."
            )
    material = "|".join(
        (
            draft.model_dump_json(),
            source.expected.sha256,
            sources.applications.expected.sha256,
            sources.loans.expected.sha256,
            mapping.checksum,
            control_checksum,
            "rules-1",
        )
    )
    return _Inputs(
        draft, ref, command, sources, rules, control, sha256(material.encode()).hexdigest()
    )


def _stored(context, release_id):
    return (
        context.connection.execute(
            select(ReleaseValidation.__table__).where(
                ReleaseValidation.organization_id == context.access.organization_id,
                ReleaseValidation.release_id == release_id,
            )
        )
        .mappings()
        .one_or_none()
    )


def _response(inputs, row):
    if inputs.checksum != row["input_checksum"]:
        raise DatasetSourceError(409, "RELEASE_INPUT_MISMATCH", "Saved validation inputs differ.")
    return ReleaseValidationResponse(
        validation_id=row["id"],
        release=inputs.draft,
        control_id=row["control_id"],
        rules_version=row["rules_version"],
        input_checksum=row["input_checksum"],
        state="rejected" if row["error_count"] else "validated",
        error_count=row["error_count"],
        errors=row["errors"],
        created_at=row["created_at"],
    )


def read_release_validation(engine, token, codec, release_id, request_id):
    with release_request(engine, token, codec, request_id) as context:
        draft = read_draft_release(context, release_id)
        saved = _stored(context, release_id)
        if saved is None:
            raise DatasetSourceError(404, "NOT_FOUND", "Resource not found.")
        return _response(_load_inputs(context, draft, saved["control_id"], request_id), saved)


def _source_error(error, source):
    if error.status not in (409, 422):
        raise error
    code = "SOURCE_INTEGRITY_MISMATCH" if error.code == "DATASET_SOURCE_MISMATCH" else error.code
    return ReleaseIssue(
        source=source, row=error.row, field=getattr(error, "field_name", None), code=code
    )


def _scan(store, inputs, *, max_rows, max_columns):
    issues = []
    references = {}
    for kind in ("applications", "loans"):
        try:
            references[kind] = read_reference_keys(
                store,
                getattr(inputs.sources, kind),
                getattr(inputs.command, kind),
                kind,
                max_rows=max_rows,
                max_columns=max_columns,
            )
        except DatasetSourceError as error:
            issues.append(_source_error(error, kind))
    records = None
    try:
        with verified_csv_original(store, inputs.sources.disbursements) as (original, deadline):
            records = map_disbursements(
                original,
                inputs.rules,
                max_rows=max_rows,
                max_columns=max_columns,
                deadline=deadline,
            )
    except DatasetSourceError as error:
        issues.append(_source_error(error, "disbursements"))
    return references, records, issues


def _check(context, inputs, references, records, issues):
    count = len(issues)

    def add(source, code, row=None, field=None):
        nonlocal count
        count += 1
        if len(issues) < 1000:
            issues.append(ReleaseIssue(source=source, row=row, field=field, code=code))

    if len(references) == 2:
        links = compare_disbursement_links(
            context,
            inputs.sources,
            inputs.ref,
            inputs.command,
            references["applications"],
            references["loans"],
        )
        count += links.error_count
        issues.extend(
            ReleaseIssue(**issue.model_dump()) for issue in links.errors[: 1000 - len(issues)]
        )
    if records is not None:
        if len(records) != inputs.sources.row_count:
            raise DatasetSourceError(409, "RELEASE_INPUT_MISMATCH", "Staged row count differs.")
        seen = set()
        for row, item in enumerate(records, 2):
            if item.event_key in seen:
                add("disbursements", "DUPLICATE_EVENT_KEY", row, "event_key")
            seen.add(item.event_key)
            local_date = item.disbursement_at.astimezone(ZoneInfo("Asia/Almaty")).date()
            if not inputs.draft.coverage_start <= local_date <= inputs.draft.as_of:
                add("disbursements", "OUTSIDE_COVERAGE", row, "disbursement_at")

    control = inputs.control
    if control is None:
        add("release", "COVERAGE_UNCONFIRMED")
    elif (control.coverage_start, control.as_of) != (
        inputs.draft.coverage_start,
        inputs.draft.as_of,
    ):
        add("release", "COVERAGE_PERIOD_MISMATCH")
    if control is not None:
        populations = {}
        for kind, keyed in references.items():
            values = (
                [key] if kind == "applications" else [key, value[1]] for key, value in keyed.items()
            )
            populations[kind] = (len(keyed), population_digest(values))
        if records is not None:
            populations["disbursements"] = (
                len(records),
                population_digest(
                    [
                        item.event_key,
                        item.loan_key,
                        item.application_key,
                        item.disbursement_at.isoformat(),
                        format(item.amount, ".2f"),
                        item.currency,
                        item.status,
                    ]
                    for item in records
                ),
            )
        for kind, (size, fingerprint) in populations.items():
            expected = getattr(control, kind)
            if (size, fingerprint) != (expected.row_count, expected.sha256):
                add(kind, "COVERAGE_POPULATION_MISMATCH")
    return count, issues


def load_publishable_release(context, release_id, request_id):
    """Return a validated, independent, version-bound snapshot in the caller transaction."""
    draft = read_draft_release(context, release_id)
    saved = _stored(context, release_id)
    if (
        saved is None
        or saved["error_count"]
        or saved["control_id"] is None
        or saved["rules_version"] != 1
    ):
        raise DatasetSourceError(409, "RELEASE_NOT_VALIDATED", "A validated release is required.")
    inputs = _load_inputs(context, draft, saved["control_id"], request_id)
    return inputs, _response(inputs, saved)


def scan_publication_sources(store, inputs, *, max_rows, max_columns):
    """Reuse the same bounded original-file checks as validation, outside a transaction."""
    return _scan(store, inputs, max_rows=max_rows, max_columns=max_columns)


def confirm_publication_sources(context, inputs, scanned):
    count, _ = _check(context, inputs, *scanned)
    if count:
        raise DatasetSourceError(
            409, "RELEASE_SOURCE_CHANGED", "Release sources no longer pass validation."
        )


def validate_release(
    engine,
    token,
    codec,
    store,
    release_id: UUID,
    control_id: UUID | None,
    request_id: UUID,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
):
    with release_request(engine, token, codec, request_id) as context:
        draft = read_draft_release(context, release_id)
        saved = _stored(context, release_id)
        if saved is not None:
            if saved["control_id"] != control_id:
                raise DatasetSourceError(
                    409,
                    "RELEASE_VALIDATION_CONFLICT",
                    "This release has a different saved validation.",
                )
            return _response(_load_inputs(context, draft, control_id, request_id), saved)
        status = context.connection.scalar(
            select(Branch.status).where(
                Branch.organization_id == context.access.organization_id,
                Branch.id == draft.branch_id,
            )
        )
        if status != "active":
            raise DatasetSourceError(409, "RELEASE_BRANCH_INACTIVE", "The branch is inactive.")
        inputs = _load_inputs(context, draft, control_id, request_id)

    with dataset_file_slot(slots):
        try:
            scanned = _scan(store, inputs, max_rows=max_rows, max_columns=max_columns)
        except DatasetSourceError:
            with release_request(engine, token, codec, request_id) as context:
                read_draft_release(context, release_id)
            raise
        with release_request(engine, token, codec, request_id) as context:
            current_draft = read_draft_release(context, release_id)
            current = _load_inputs(context, current_draft, control_id, request_id)
            if current.checksum != inputs.checksum:
                raise DatasetSourceError(409, "RELEASE_INPUT_MISMATCH", "Release inputs changed.")
            active = context.connection.scalar(
                select(Branch.status).where(
                    Branch.organization_id == context.access.organization_id,
                    Branch.id == current_draft.branch_id,
                )
            )
            if active != "active":
                raise DatasetSourceError(409, "RELEASE_BRANCH_INACTIVE", "The branch is inactive.")
            error_count, issues = _check(context, inputs, *scanned)
            inserted = context.connection.scalar(
                insert(ReleaseValidation)
                .values(
                    organization_id=context.access.organization_id,
                    branch_id=draft.branch_id,
                    release_id=release_id,
                    control_id=control_id,
                    rules_version=1,
                    input_checksum=inputs.checksum,
                    error_count=error_count,
                    errors=[issue.model_dump(mode="json") for issue in issues],
                )
                .on_conflict_do_nothing()
                .returning(ReleaseValidation.id)
            )
            saved = _stored(context, release_id)
            if saved["control_id"] != control_id:
                raise DatasetSourceError(
                    409,
                    "RELEASE_VALIDATION_CONFLICT",
                    "This release has a different saved validation.",
                )
            if inserted is not None:
                record_success(
                    context.connection,
                    AuditEvent(
                        organization_id=context.access.organization_id,
                        branch_id=draft.branch_id,
                        actor_kind="user",
                        actor_id=context.access.user_id,
                        action="release.validate",
                        resource_type="release_check",
                        resource_id=inserted,
                        outcome="succeeded",
                        request_id=request_id,
                    ),
                )
            return _response(inputs, saved)
