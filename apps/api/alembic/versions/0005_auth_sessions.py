"""Session families and refresh hashes; frozen DDL, no mutable model imports."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""

CREATE TABLE app.auth_sessions (
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    organization_id UUID NOT NULL,
    user_id UUID NOT NULL,
    authorization_version BIGINT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE,
    revocation_reason VARCHAR(32),
    CONSTRAINT pk_auth_sessions PRIMARY KEY (id),
    CONSTRAINT uq_auth_sessions_organization_id_id UNIQUE (organization_id, id),
    CONSTRAINT fk_auth_sessions_user FOREIGN KEY(organization_id, user_id) REFERENCES app.users
        (organization_id, id),
    CONSTRAINT ck_auth_sessions_authorization_version_positive CHECK (authorization_version >=
        1),
    CONSTRAINT ck_auth_sessions_expiry_bounded CHECK (expires_at > created_at AND expires_at <=
        created_at + interval '7 days'),
    CONSTRAINT ck_auth_sessions_revocation_consistent CHECK ((revoked_at IS NULL AND
        revocation_reason IS NULL) OR (revoked_at IS NOT NULL AND revocation_reason IS NOT NULL
        AND revoked_at >= created_at AND revocation_reason IN
        ('logout','reuse','authorization_changed','inactive'))),
    CONSTRAINT fk_auth_sessions_organization_id_organizations FOREIGN KEY(organization_id)
        REFERENCES app.organizations (id)
)
""")
    op.execute("""

CREATE TABLE app.refresh_tokens (
    id UUID DEFAULT gen_random_uuid() NOT NULL,
    organization_id UUID NOT NULL,
    session_id UUID NOT NULL,
    secret_hash VARCHAR(64) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT clock_timestamp() NOT NULL,
    consumed_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT pk_refresh_tokens PRIMARY KEY (id),
    CONSTRAINT fk_refresh_tokens_session FOREIGN KEY(organization_id, session_id) REFERENCES
        app.auth_sessions (organization_id, id),
    CONSTRAINT uq_refresh_tokens_secret_hash UNIQUE (secret_hash),
    CONSTRAINT ck_refresh_tokens_hash_valid CHECK (secret_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_refresh_tokens_consumption_valid CHECK (consumed_at IS NULL OR consumed_at >=
        created_at),
    CONSTRAINT fk_refresh_tokens_organization_id_organizations FOREIGN KEY(organization_id)
        REFERENCES app.organizations (id)
)
""")
    op.execute("CREATE INDEX ix_auth_sessions_user ON app.auth_sessions (organization_id, user_id)")
    op.execute(
        """
CREATE INDEX ix_refresh_tokens_session ON app.refresh_tokens (organization_id, session_id)
"""
    )
    op.execute("ALTER TABLE app.auth_sessions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.auth_sessions FORCE ROW LEVEL SECURITY")
    op.execute(
        """
CREATE POLICY tenant_isolation ON app.auth_sessions USING (organization_id =
        NULLIF(current_setting('app.organization_id',true), '')::uuid) WITH CHECK
        (organization_id = NULLIF(current_setting('app.organization_id',true), '')::uuid)
"""
    )
    op.execute("REVOKE ALL ON app.auth_sessions FROM finsight_runtime")
    op.execute("GRANT SELECT,INSERT ON app.auth_sessions TO finsight_runtime")
    op.execute(
        "GRANT UPDATE (revoked_at,revocation_reason) ON app.auth_sessions TO finsight_runtime"
    )
    op.execute("ALTER TABLE app.refresh_tokens ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.refresh_tokens FORCE ROW LEVEL SECURITY")
    op.execute(
        """
CREATE POLICY tenant_isolation ON app.refresh_tokens USING (organization_id =
        NULLIF(current_setting('app.organization_id',true), '')::uuid) WITH CHECK
        (organization_id = NULLIF(current_setting('app.organization_id',true), '')::uuid)
"""
    )
    op.execute("REVOKE ALL ON app.refresh_tokens FROM finsight_runtime")
    op.execute("GRANT SELECT,INSERT ON app.refresh_tokens TO finsight_runtime")
    op.execute("GRANT UPDATE (consumed_at) ON app.refresh_tokens TO finsight_runtime")
    op.execute("ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_action_valid")
    op.execute(
        """
ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_action_valid CHECK (action IN
        ('user.create','user.update','access.check','session.create','session.refresh','session.revoke','session.reuse'))
"""
    )
    op.execute("ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_resource_type_valid")
    op.execute(
        """
ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_resource_type_valid CHECK (resource_type
        IN ('user','organization','branch','session'))
"""
    )
    op.execute("ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_event_consistent")
    op.execute("""

ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_event_consistent CHECK (COALESCE(
    (actor_kind = 'user' AND actor_id IS NOT NULL
        OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)
    AND (action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
        OR action IN ('user.create','user.update') AND outcome = 'succeeded'
            AND resource_type = 'user' AND actor_kind != 'anonymous'
            AND NOT metadata ? 'reason_code'
        OR action IN ('session.create','session.refresh','session.revoke','session.reuse')
            AND outcome = 'succeeded' AND resource_type = 'session'
            AND actor_kind != 'anonymous' AND branch_id IS NULL
            AND metadata = '{"changed_fields":[]}'::jsonb), false))
""")


def downgrade():
    # Constraint validation examines every row, independently of tenant RLS.
    # Reject nonempty session tables/history instead of silently deleting credentials/audit.
    op.execute(
        """
ALTER TABLE app.refresh_tokens ADD CONSTRAINT ck_refresh_tokens_downgrade_empty CHECK (false)
"""
    )
    op.execute(
        """
ALTER TABLE app.auth_sessions ADD CONSTRAINT ck_auth_sessions_downgrade_empty CHECK (false)
"""
    )
    op.execute("ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_action_valid")
    op.execute(
        """
ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_action_valid CHECK (action IN
        ('user.create','user.update','access.check'))
"""
    )
    op.execute("ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_resource_type_valid")
    op.execute(
        """
ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_resource_type_valid CHECK (resource_type
        IN ('user','organization','branch'))
"""
    )
    op.execute("ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_event_consistent")
    op.execute("""

ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_event_consistent CHECK (COALESCE(
    (actor_kind = 'user' AND actor_id IS NOT NULL
        OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)
    AND (action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
        OR action IN ('user.create','user.update') AND outcome = 'succeeded'
            AND resource_type = 'user' AND actor_kind != 'anonymous'
            AND NOT metadata ? 'reason_code'), false))
""")
    op.drop_table("refresh_tokens", schema="app")
    op.drop_table("auth_sessions", schema="app")
