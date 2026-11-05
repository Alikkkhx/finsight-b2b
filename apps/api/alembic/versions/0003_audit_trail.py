"""Tenant audit trail with column-scoped append privileges.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

# Frozen copies, not imports from the mutable application policy.
METADATA_CHECK = """COALESCE(
    jsonb_typeof(metadata) = 'object'
    AND metadata ? 'changed_fields'
    AND metadata - ARRAY['changed_fields', 'reason_code']::text[] = '{}'::jsonb
    AND CASE WHEN jsonb_typeof(metadata->'changed_fields') = 'array' THEN
        jsonb_array_length(metadata->'changed_fields') <= 6
        AND metadata->'changed_fields' <@
            '["status","normalized_email","password","roles","branch_grants","permissions"]'::jsonb
        ELSE false END
    AND (NOT metadata ? 'reason_code' OR (
        jsonb_typeof(metadata->'reason_code') = 'string'
        AND metadata->>'reason_code' IN
            ('NOT_AUTHORIZED','NOT_AUTHENTICATED','INVALID_STATE','VALIDATION_FAILED')
    )), false)"""

EVENT_CHECK = """COALESCE(
    (actor_kind = 'user' AND actor_id IS NOT NULL
        OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)
    AND (action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
        OR action IN ('user.create','user.update') AND outcome = 'succeeded'
            AND resource_type = 'user' AND actor_kind != 'anonymous'
            AND NOT metadata ? 'reason_code'), false)"""


def upgrade():
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("actor_kind", sa.String(16), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("branch_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("resource_type", sa.String(16), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.Column(
            "metadata",
            postgresql.JSONB(),
            server_default=sa.text("'{\"changed_fields\":[]}'::jsonb"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["app.organizations.id"],
            name=op.f("fk_audit_logs_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "actor_id"],
            ["app.users.organization_id", "app.users.id"],
            name=op.f("fk_audit_logs_actor"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id", "branch_id"],
            ["app.branches.organization_id", "app.branches.id"],
            name=op.f("fk_audit_logs_branch"),
        ),
        sa.CheckConstraint(
            "actor_kind IN ('user','system','anonymous')",
            name=op.f("ck_audit_logs_actor_kind_valid"),
        ),
        sa.CheckConstraint(
            "action IN ('user.create','user.update','access.check')",
            name=op.f("ck_audit_logs_action_valid"),
        ),
        sa.CheckConstraint(
            "resource_type IN ('user','organization','branch')",
            name=op.f("ck_audit_logs_resource_type_valid"),
        ),
        sa.CheckConstraint(
            "outcome IN ('succeeded','denied')", name=op.f("ck_audit_logs_outcome_valid")
        ),
        sa.CheckConstraint(METADATA_CHECK, name=op.f("ck_audit_logs_metadata_safe")),
        sa.CheckConstraint(EVENT_CHECK, name=op.f("ck_audit_logs_event_consistent")),
        schema="app",
    )
    op.create_index(
        "ix_audit_logs_timeline",
        "audit_logs",
        ["organization_id", "occurred_at", "id"],
        schema="app",
    )
    op.create_index(
        "ix_audit_logs_request", "audit_logs", ["organization_id", "request_id"], schema="app"
    )
    op.execute("ALTER TABLE app.audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    op.execute(
        f"CREATE POLICY tenant_isolation ON app.audit_logs "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("REVOKE ALL ON app.audit_logs FROM finsight_runtime")
    op.execute("GRANT SELECT ON app.audit_logs TO finsight_runtime")
    op.execute(
        "GRANT INSERT (organization_id,actor_kind,actor_id,branch_id,action,"
        "resource_type,resource_id,outcome,request_id,metadata) "
        "ON app.audit_logs TO finsight_runtime"
    )


def downgrade():
    # Destructive to audit history; only a disposable dev/test DB may use this.
    op.drop_table("audit_logs", schema="app")
