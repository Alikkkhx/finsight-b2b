"""Organizations, branches and fail-closed tenant policies.

Revision ID: 0001
Revises: None
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organizations",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("status", sa.String(16), server_default=sa.text("'active'"), nullable=False),
        sa.Column("currency", sa.String(3), server_default=sa.text("'KZT'"), nullable=False),
        sa.Column(
            "timezone", sa.String(64), server_default=sa.text("'Asia/Almaty'"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organizations")),
        sa.UniqueConstraint("slug", name=op.f("uq_organizations_slug")),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_organizations_slug_valid")
        ),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name=op.f("ck_organizations_name_not_blank")),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')", name=op.f("ck_organizations_status_valid")
        ),
        sa.CheckConstraint("currency = 'KZT'", name=op.f("ck_organizations_currency_supported")),
        sa.CheckConstraint(
            "timezone = 'Asia/Almaty'", name=op.f("ck_organizations_timezone_supported")
        ),
        schema="app",
    )
    op.create_table(
        "branches",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("branch_code", sa.String(64), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("region", sa.String(128), nullable=True),
        sa.Column("status", sa.String(16), server_default=sa.text("'active'"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_branches")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["app.organizations.id"],
            name=op.f("fk_branches_organization_id_organizations"),
        ),
        sa.UniqueConstraint("organization_id", "id", name=op.f("uq_branches_organization_id_id")),
        sa.UniqueConstraint(
            "organization_id", "branch_code", name=op.f("uq_branches_organization_id_branch_code")
        ),
        sa.CheckConstraint(
            "branch_code ~ '^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$'", name=op.f("ck_branches_code_valid")
        ),
        sa.CheckConstraint("name ~ '[^[:space:]]'", name=op.f("ck_branches_name_not_blank")),
        sa.CheckConstraint(
            "region IS NULL OR region ~ '[^[:space:]]'", name=op.f("ck_branches_region_not_blank")
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')", name=op.f("ck_branches_status_valid")
        ),
        schema="app",
    )
    # Frozen SQL, independent of the evolving application model registry.
    for table, tenant_column in (("organizations", "id"), ("branches", "organization_id")):
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
        predicate = (
            f"{tenant_column} = NULLIF(current_setting('app.organization_id', true), '')::uuid"
        )
        op.execute(
            f"CREATE POLICY tenant_isolation ON app.{table} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
    # Organization provisioning remains a separate privileged administrative path.
    op.execute("REVOKE ALL ON app.organizations FROM finsight_runtime")
    op.execute("GRANT SELECT ON app.organizations TO finsight_runtime")
    op.execute("REVOKE ALL ON app.branches FROM finsight_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON app.branches TO finsight_runtime")


def downgrade():
    # Destructive: only for a disposable development DB; production uses forward fixes.
    op.drop_table("branches", schema="app")
    op.drop_table("organizations", schema="app")
