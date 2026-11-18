"""Register independent synthetic coverage expectations with operator credentials."""

import argparse
import json
import sys
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import Engine, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

from app.db.connection import database_engine
from app.db.tenant import tenant_transaction
from app.modules.audit.schemas import AuditEvent
from app.modules.audit.service import AuditWriteError, record_success
from app.modules.datasets.release_validation_models import CoverageControl
from app.modules.datasets.release_validation_schemas import CoverageControlInput


def population_digest(records) -> str:
    """Hash canonical JSON arrays independent of file order, preserving multiplicity."""
    hashes = sorted(
        sha256(json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        for row in records
    )
    return sha256("".join(hashes).encode("ascii")).hexdigest()


def register_control(
    engine: Engine, organization_id: UUID, branch_id: UUID, control: CoverageControlInput
) -> UUID:
    """Trusted operator entry point. Expectations must come from an independent oracle."""
    checksum = sha256(control.model_dump_json().encode("utf-8")).hexdigest()
    with tenant_transaction(engine, organization_id) as connection:
        if connection.scalar(text("SELECT current_user")) != "finsight_migrator":
            raise ValueError("Operator credentials are required")
        inserted = connection.scalar(
            insert(CoverageControl)
            .values(
                organization_id=organization_id,
                branch_id=branch_id,
                id=control.control_id,
                reference=control.reference,
                coverage_start=control.coverage_start,
                as_of=control.as_of,
                profile=control.profile,
                checksum=checksum,
                expected={
                    kind: getattr(control, kind).model_dump()
                    for kind in ("applications", "loans", "disbursements")
                },
            )
            .on_conflict_do_nothing()
            .returning(CoverageControl.id)
        )
        if inserted is None:
            saved = connection.execute(
                select(CoverageControl.branch_id, CoverageControl.checksum).where(
                    CoverageControl.organization_id == organization_id,
                    CoverageControl.id == control.control_id,
                )
            ).one()
            if saved != (branch_id, checksum):
                raise ValueError("Coverage control conflict")
        else:
            record_success(
                connection,
                AuditEvent(
                    organization_id=organization_id,
                    branch_id=branch_id,
                    actor_kind="system",
                    action="release.control",
                    resource_type="coverage_control",
                    resource_id=inserted,
                    outcome="succeeded",
                    request_id=uuid4(),
                ),
            )
    return control.control_id


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Register an independent synthetic coverage control"
    )
    parser.add_argument("--organization", type=UUID, required=True)
    parser.add_argument("--branch", type=UUID, required=True)
    args = parser.parse_args()
    engine = None
    try:
        raw = sys.stdin.buffer.read(8193)
        if len(raw) > 8192:
            raise ValueError("Control exceeds limit")
        control = CoverageControlInput.model_validate_json(raw)
        engine = database_engine("migrator")
        control_id = register_control(engine, args.organization, args.branch, control)
        print(json.dumps({"control_id": str(control_id)}))
        return 0
    except ValueError, ValidationError, SQLAlchemyError, AuditWriteError, OSError:
        print("Coverage control registration failed", file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
