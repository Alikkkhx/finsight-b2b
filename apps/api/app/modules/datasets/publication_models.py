"""Append-only publication receipts and the branch's current release pointer."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.metadata import Base


class ReleasePublication(Base):
    __tablename__ = "release_publications"
    __table_args__ = (
        UniqueConstraint(
            "organization_id", "branch_id", "release_id", name="uq_release_publications_scope"
        ),
        UniqueConstraint(
            "organization_id",
            "published_by",
            "idempotency_key_hash",
            name="uq_release_publications_request",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "release_id"],
            [
                "app.data_releases.organization_id",
                "app.data_releases.branch_id",
                "app.data_releases.id",
            ],
            name="fk_release_publications_release",
        ),
        ForeignKeyConstraint(
            ["organization_id", "release_id"],
            ["app.release_validations.organization_id", "app.release_validations.release_id"],
            name="fk_release_publications_validation",
        ),
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "parent_release_id"],
            [
                "app.release_publications.organization_id",
                "app.release_publications.branch_id",
                "app.release_publications.release_id",
            ],
            name="fk_release_publications_parent",
        ),
        ForeignKeyConstraint(
            ["organization_id", "published_by"],
            ["app.users.organization_id", "app.users.id"],
            name="fk_release_publications_actor",
        ),
        CheckConstraint(
            "parent_release_id IS NULL OR parent_release_id <> release_id", name="parent_valid"
        ),
        CheckConstraint(
            "manifest_hash ~ '^[0-9a-f]{64}$' AND idempotency_key_hash ~ '^[0-9a-f]{64}$' "
            "AND request_hash ~ '^[0-9a-f]{64}$'",
            name="hashes_valid",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    release_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID]
    parent_release_id: Mapped[UUID | None]
    published_by: Mapped[UUID]
    manifest_hash: Mapped[str] = mapped_column(String(64))
    idempotency_key_hash: Mapped[str] = mapped_column(String(64))
    request_hash: Mapped[str] = mapped_column(String(64))
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("clock_timestamp()")
    )


class BranchReleaseHead(Base):
    __tablename__ = "branch_release_heads"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "branch_id", "release_id"],
            [
                "app.release_publications.organization_id",
                "app.release_publications.branch_id",
                "app.release_publications.release_id",
            ],
            name="fk_branch_release_heads_publication",
        ),
    )
    organization_id: Mapped[UUID] = mapped_column(primary_key=True)
    branch_id: Mapped[UUID] = mapped_column(primary_key=True)
    release_id: Mapped[UUID]
