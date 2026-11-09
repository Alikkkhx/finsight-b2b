"""Durable upload reservations and scoped success audit vocabulary."""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

# Freeze both catalog versions here. Later changes to the application policy
# must not change upgrade or downgrade behavior of this migration.
_PRIOR_ACTIONS = (
    "'user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse'"
)
_PRIOR_RESOURCES = "'user','organization','branch','session'"
_ACTOR_CHECK = """(actor_kind = 'user' AND actor_id IS NOT NULL
    OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)"""
_PRIOR_EVENTS = """action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
    OR action IN ('user.create','user.update') AND outcome = 'succeeded'
        AND resource_type = 'user' AND actor_kind != 'anonymous'
        AND NOT metadata ? 'reason_code'
    OR action IN ('session.create','session.refresh','session.revoke','session.reuse')
        AND outcome = 'succeeded' AND resource_type = 'session'
        AND actor_kind != 'anonymous' AND branch_id IS NULL
        AND metadata = '{"changed_fields":[]}'::jsonb"""
_UPLOAD_EVENT = """
    OR action = 'dataset.upload' AND outcome = 'succeeded'
        AND resource_type = 'dataset_version' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""


def _replace_audit_checks(*, allow_upload: bool):
    actions = _PRIOR_ACTIONS + (",'dataset.upload'" if allow_upload else "")
    resources = _PRIOR_RESOURCES + (",'dataset_version'" if allow_upload else "")
    events = _PRIOR_EVENTS + (_UPLOAD_EVENT if allow_upload else "")
    op.execute("""
        ALTER TABLE app.audit_logs
            DROP CONSTRAINT ck_audit_logs_action_valid,
            DROP CONSTRAINT ck_audit_logs_resource_type_valid,
            DROP CONSTRAINT ck_audit_logs_event_consistent
    """)
    # Revalidate the three checks together in one ALTER. All DDL stays in
    # one transaction and the audit table is locked until its checks are restored.
    op.execute(f"""
        ALTER TABLE app.audit_logs
            ADD CONSTRAINT ck_audit_logs_action_valid CHECK (action IN ({actions})),
            ADD CONSTRAINT ck_audit_logs_resource_type_valid
                CHECK (resource_type IN ({resources})),
            ADD CONSTRAINT ck_audit_logs_event_consistent
                CHECK (COALESCE({_ACTOR_CHECK} AND ({events}), false))
    """)


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        CREATE TABLE app.dataset_uploads (
            organization_id uuid NOT NULL,
            actor_id uuid NOT NULL,
            idempotency_key_hash varchar(64) NOT NULL,
            branch_id uuid NOT NULL,
            request_hash varchar(64) NOT NULL,
            storage_key varchar(95) NOT NULL,
            result_version_id uuid,
            created_at timestamptz DEFAULT now() NOT NULL,
            CONSTRAINT pk_dataset_uploads
                PRIMARY KEY (organization_id, actor_id, idempotency_key_hash),
            CONSTRAINT fk_dataset_uploads_organization_id_organizations
                FOREIGN KEY (organization_id) REFERENCES app.organizations (id),
            CONSTRAINT fk_dataset_uploads_branch FOREIGN KEY (organization_id, branch_id)
                REFERENCES app.branches (organization_id, id),
            CONSTRAINT fk_dataset_uploads_actor FOREIGN KEY (organization_id, actor_id)
                REFERENCES app.users (organization_id, id),
            CONSTRAINT fk_dataset_uploads_result_version
                FOREIGN KEY (organization_id, branch_id, result_version_id)
                REFERENCES app.dataset_versions (organization_id, branch_id, id),
            CONSTRAINT uq_dataset_uploads_storage_key UNIQUE (storage_key),
            CONSTRAINT ck_dataset_uploads_idempotency_key_hash_valid
                CHECK (idempotency_key_hash ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_dataset_uploads_request_hash_valid
                CHECK (request_hash ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_dataset_uploads_storage_key_valid CHECK (
                storage_key ~ ('^organizations/' || organization_id::text
                    || '/objects/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
            )
        )
    """)
    op.execute("""
        CREATE INDEX ix_dataset_uploads_branch_version
            ON app.dataset_uploads (organization_id, branch_id, result_version_id)
    """)
    op.execute("ALTER TABLE app.dataset_uploads ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.dataset_uploads FORCE ROW LEVEL SECURITY")
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    op.execute(
        "CREATE POLICY tenant_isolation ON app.dataset_uploads "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("REVOKE ALL ON TABLE app.dataset_uploads FROM finsight_runtime, PUBLIC")
    op.execute("GRANT SELECT, INSERT ON TABLE app.dataset_uploads TO finsight_runtime")
    op.execute("GRANT UPDATE (result_version_id) ON TABLE app.dataset_uploads TO finsight_runtime")
    _replace_audit_checks(allow_upload=True)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("LOCK TABLE app.dataset_uploads, app.audit_logs IN ACCESS EXCLUSIVE MODE NOWAIT")
    # ENABLE remains in effect. The owner sees all rows while the tables
    # are locked, and a rejected downgrade rolls both FORCE changes back.
    op.execute("ALTER TABLE app.dataset_uploads NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.audit_logs NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.dataset_uploads) OR EXISTS (
                SELECT 1 FROM app.audit_logs
                WHERE action = 'dataset.upload' OR resource_type = 'dataset_version'
            ) THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade nonempty dataset uploads or upload audit history';
            END IF;
        END $$;
    """)
    _replace_audit_checks(allow_upload=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    op.drop_table("dataset_uploads", schema="app")
