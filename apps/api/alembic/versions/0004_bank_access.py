"""Tenant roles and grants; frozen DDL, no imports from mutable application models.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE app.roles (
    organization_id UUID NOT NULL,
    code VARCHAR(32) NOT NULL,
    CONSTRAINT pk_roles PRIMARY KEY (organization_id, code),
    CONSTRAINT ck_roles_code_valid CHECK (code IN
        ('organization_admin','bank_analyst','branch_manager','viewer')),
    CONSTRAINT fk_roles_organization_id_organizations FOREIGN KEY(organization_id)
        REFERENCES app.organizations (id)
    )
""")
    op.execute("""
    CREATE TABLE app.user_roles (
    organization_id UUID NOT NULL,
    user_id UUID NOT NULL,
    role_code VARCHAR(32) NOT NULL,
    CONSTRAINT pk_user_roles PRIMARY KEY (organization_id, user_id, role_code),
    CONSTRAINT fk_user_roles_user FOREIGN KEY(organization_id, user_id) REFERENCES app.users
        (organization_id, id),
    CONSTRAINT fk_user_roles_role FOREIGN KEY(organization_id, role_code) REFERENCES
        app.roles (organization_id, code),
    CONSTRAINT fk_user_roles_organization_id_organizations FOREIGN KEY(organization_id)
        REFERENCES app.organizations (id)
    )
""")
    op.execute(
        "CREATE INDEX ix_user_roles_admins ON app.user_roles (organization_id, role_code, user_id)"
    )
    op.execute("""
    CREATE TABLE app.user_scope (
    organization_id UUID NOT NULL,
    user_id UUID NOT NULL,
    scope_mode VARCHAR(16) DEFAULT 'assigned' NOT NULL,
    CONSTRAINT pk_user_scope PRIMARY KEY (organization_id, user_id),
    CONSTRAINT fk_user_scope_user FOREIGN KEY(organization_id, user_id) REFERENCES app.users
        (organization_id, id),
    CONSTRAINT ck_user_scope_mode_valid CHECK (scope_mode IN ('assigned','all')),
    CONSTRAINT fk_user_scope_organization_id_organizations FOREIGN KEY(organization_id)
        REFERENCES app.organizations (id)
    )
""")
    op.execute("""
    CREATE TABLE app.user_branch_grants (
    organization_id UUID NOT NULL,
    user_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    CONSTRAINT pk_user_branch_grants PRIMARY KEY (organization_id, user_id, branch_id),
    CONSTRAINT fk_user_branch_grants_user FOREIGN KEY(organization_id, user_id) REFERENCES
        app.users (organization_id, id),
    CONSTRAINT fk_user_branch_grants_branch FOREIGN KEY(organization_id, branch_id)
        REFERENCES app.branches (organization_id, id),
    CONSTRAINT fk_user_branch_grants_organization_id_organizations FOREIGN
        KEY(organization_id) REFERENCES app.organizations (id)
    )
""")
    op.execute("""
    CREATE TABLE app.user_permissions (
    organization_id UUID NOT NULL,
    user_id UUID NOT NULL,
    permission_code VARCHAR(64) NOT NULL,
    CONSTRAINT pk_user_permissions PRIMARY KEY (organization_id, user_id, permission_code),
    CONSTRAINT fk_user_permissions_user FOREIGN KEY(organization_id, user_id) REFERENCES
        app.users (organization_id, id),
    CONSTRAINT ck_user_permissions_code_valid CHECK (permission_code =
        'customer_evidence:read'),
    CONSTRAINT fk_user_permissions_organization_id_organizations FOREIGN
        KEY(organization_id) REFERENCES app.organizations (id)
    )
""")
    predicate = "organization_id = NULLIF(current_setting('app.organization_id',true), '')::uuid"
    for table in ("roles", "user_roles", "user_scope", "user_branch_grants", "user_permissions"):
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON app.{table} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(f"REVOKE ALL ON app.{table} FROM finsight_runtime")
        rights = "SELECT, INSERT" if table == "roles" else "SELECT, INSERT, DELETE"
        op.execute(f"GRANT {rights} ON app.{table} TO finsight_runtime")


def downgrade():
    # Deletes access configuration; only a separately created disposable sandbox may use this.
    for table in ("user_permissions", "user_branch_grants", "user_scope", "user_roles", "roles"):
        op.drop_table(table, schema="app")
