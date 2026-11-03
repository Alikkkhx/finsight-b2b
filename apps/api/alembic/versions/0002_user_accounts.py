"""Tenant-owned user accounts and bounded credential storage.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("normalized_email", sa.String(254, collation="C"), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False),
        sa.Column("status", sa.String(16), server_default=sa.text("'inactive'"), nullable=False),
        sa.Column(
            "authorization_version", sa.BigInteger(), server_default=sa.text("1"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["app.organizations.id"],
            name=op.f("fk_users_organization_id_organizations"),
        ),
        sa.UniqueConstraint("organization_id", "id", name=op.f("uq_users_organization_id_id")),
        sa.UniqueConstraint(
            "organization_id",
            "normalized_email",
            name=op.f("uq_users_organization_id_normalized_email"),
        ),
        sa.CheckConstraint(
            'normalized_email = lower(normalized_email COLLATE "C") '
            "AND length(split_part(normalized_email, '@', 1)) <= 64 "
            "AND normalized_email ~ '^[a-z0-9!#$%&''*+/=?^_`{|}~-]+"
            "([.][a-z0-9!#$%&''*+/=?^_`{|}~-]+)*@"
            "[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?"
            "([.][a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$'",
            name=op.f("ck_users_email_canonical"),
        ),
        sa.CheckConstraint("status IN ('active', 'inactive')", name=op.f("ck_users_status_valid")),
        sa.CheckConstraint(
            "authorization_version >= 1", name=op.f("ck_users_authorization_version_positive")
        ),
        sa.CheckConstraint(
            r"password_hash ~ '^\$argon2id\$v=19\$m=65536,t=3,p=4\$"
            r"[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}$'",
            name=op.f("ck_users_password_hash_envelope"),
        ),
        schema="app",
    )
    op.execute("ALTER TABLE app.users ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.users FORCE ROW LEVEL SECURITY")
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    op.execute(
        f"CREATE POLICY tenant_isolation ON app.users USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("REVOKE ALL ON app.users FROM finsight_runtime")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON app.users TO finsight_runtime")


def downgrade():
    # Deletes accounts: only use on a separately created disposable development DB.
    op.drop_table("users", schema="app")
