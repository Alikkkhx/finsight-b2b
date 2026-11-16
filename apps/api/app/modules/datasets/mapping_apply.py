"""Apply an exact persisted mapping to its authorized, verified original."""

from dataclasses import dataclass, field
from threading import BoundedSemaphore
from uuid import UUID
from zoneinfo import ZoneInfoNotFoundError

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.modules.audit.service import AuditWriteError
from app.modules.datasets.dataset_source import (
    DatasetSourceError,
    DatasetSourceRef,
    dataset_file_slot,
    dataset_source_access,
    source_mismatch,
    verified_csv_original,
)
from app.modules.datasets.disbursement_rows import Disbursement, map_disbursements
from app.modules.datasets.mapping_schemas import (
    MAPPING_KIND,
    MAPPING_SCHEMA_VERSION,
    MappingRequest,
    mapping_checksum,
)
from app.modules.datasets.mapping_service import read_mapping_revision
from app.storage.adapter import S3ObjectStore


@dataclass(frozen=True, slots=True)
class MappedDisbursements:
    dataset_version_id: UUID
    mapping_id: UUID
    source_checksum: str
    mapping_checksum: str
    rows: tuple[Disbursement, ...] = field(repr=False)


def load_mapping_rules(context, source, ref, mapping_version):
    if (source.kind, source.schema_version) != (MAPPING_KIND, MAPPING_SCHEMA_VERSION):
        raise DatasetSourceError(
            422, "UNSUPPORTED_MAPPING_SCHEMA", "Column mapping is unavailable for this schema."
        )
    mapping = read_mapping_revision(context, source, ref, mapping_version)
    rules = MappingRequest(
        dataset_version_id=ref.version_id,
        expected_mapping_version=None,
        delimiter=mapping.delimiter,
        columns=mapping.columns,
    )
    if (
        mapping.schema_version != source.schema_version
        or mapping_checksum(rules, source.schema_version) != mapping.checksum
    ):
        raise DatasetSourceError(
            409, "MAPPING_RULES_MISMATCH", "Saved mapping failed verification."
        )
    return mapping, rules


def _snapshot(engine, token, codec, ref, mapping_version):
    with dataset_source_access(engine, token, codec, ref) as (context, source):
        mapping, rules = load_mapping_rules(context, source, ref, mapping_version)
        return source, mapping, rules


def apply_disbursement_mapping(
    engine,
    token,
    codec,
    store: S3ObjectStore,
    ref: DatasetSourceRef,
    mapping_version: int,
    slots: BoundedSemaphore,
    *,
    max_rows: int,
    max_columns: int,
) -> MappedDisbursements:
    """Return the complete batch only to server-side callers with a current import scope."""
    try:
        snapshot = _snapshot(engine, token, codec, ref, mapping_version)

        def recheck():
            current = _snapshot(engine, token, codec, ref, mapping_version)
            if current[0] != snapshot[0]:
                raise source_mismatch()
            if current[1] != snapshot[1]:
                raise DatasetSourceError(
                    409, "MAPPING_RULES_MISMATCH", "Saved mapping failed verification."
                )

        source, mapping, rules = snapshot
        with dataset_file_slot(slots):
            try:
                with verified_csv_original(store, source) as (original, deadline):
                    rows = map_disbursements(
                        original,
                        rules,
                        max_rows=max_rows,
                        max_columns=max_columns,
                        deadline=deadline,
                    )
            except DatasetSourceError:
                recheck()
                raise
            recheck()
            return MappedDisbursements(
                ref.version_id, mapping.mapping_id, source.expected.sha256, mapping.checksum, rows
            )
    except SQLAlchemyError, AuditWriteError, ValidationError, ZoneInfoNotFoundError:
        raise DatasetSourceError(
            503, "MAPPING_UNAVAILABLE", "Column mapping is temporarily unavailable."
        ) from None
