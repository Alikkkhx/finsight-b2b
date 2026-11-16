"""Persist release drafts with immutable inputs and tenant-safe foreign keys."""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

# The previous audit catalog is frozen here for downgrade, independent of runtime.
_PRIOR_ACTIONS = (
    "action IN ('user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse','dataset.upload','dataset.preview',"
    "'dataset.map','job.queue','dataset.validate','dataset.import')"
)
_PRIOR_RESOURCES = (
    "resource_type IN ('user','organization','branch','session',"
    "'dataset_version','dataset_mapping','job','quality_report','import_run')"
)

_PRIOR_EVENTS = """COALESCE(
    (actor_kind = 'user' AND actor_id IS NOT NULL
        OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)
    AND (action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
        OR action IN ('user.create','user.update') AND outcome = 'succeeded'
            AND resource_type = 'user' AND actor_kind != 'anonymous'
            AND NOT metadata ? 'reason_code'
        OR action IN ('session.create','session.refresh','session.revoke','session.reuse')
            AND outcome = 'succeeded' AND resource_type = 'session'
            AND actor_kind != 'anonymous' AND branch_id IS NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action IN ('dataset.upload','dataset.preview') AND outcome = 'succeeded'
            AND resource_type = 'dataset_version' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'dataset.map' AND outcome = 'succeeded'
            AND resource_type = 'dataset_mapping' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'dataset.validate' AND outcome = 'succeeded'
            AND resource_type = 'quality_report' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'dataset.import' AND outcome = 'succeeded'
            AND resource_type = 'import_run' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'job.queue' AND outcome = 'succeeded'
            AND resource_type = 'job' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb), false)"""


_RELEASE_EVENT = """OR action = 'release.create' AND outcome = 'succeeded'
        AND resource_type = 'data_release' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""


def _replace_audit_checks(*, allow_release: bool):
    actions = _PRIOR_ACTIONS
    resources = _PRIOR_RESOURCES
    events = _PRIOR_EVENTS
    if allow_release:
        actions = actions.removesuffix(")") + ",'release.create')"
        resources = resources.removesuffix(")") + ",'data_release')"
        events = events.replace("), false)", f" {_RELEASE_EVENT}), false)")
    op.execute("""
        ALTER TABLE app.audit_logs
            DROP CONSTRAINT ck_audit_logs_action_valid,
            DROP CONSTRAINT ck_audit_logs_resource_type_valid,
            DROP CONSTRAINT ck_audit_logs_event_consistent
    """)
    op.execute(f"""
        ALTER TABLE app.audit_logs
            ADD CONSTRAINT ck_audit_logs_action_valid CHECK ({actions}),
            ADD CONSTRAINT ck_audit_logs_resource_type_valid CHECK ({resources}),
            ADD CONSTRAINT ck_audit_logs_event_consistent CHECK ({events})
    """)


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        CREATE TABLE app.data_releases (
            organization_id uuid NOT NULL,
            id uuid NOT NULL DEFAULT gen_random_uuid(),
            branch_id uuid NOT NULL,
            created_by uuid NOT NULL,
            disbursement_import_id uuid NOT NULL,
            applications_version_id uuid NOT NULL,
            applications_delimiter varchar(9) NOT NULL,
            loans_version_id uuid NOT NULL,
            loans_delimiter varchar(9) NOT NULL,
            coverage_start date NOT NULL,
            as_of date NOT NULL,
            state varchar(12) NOT NULL DEFAULT 'draft',
            idempotency_key_hash varchar(64) NOT NULL,
            request_hash varchar(64) NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT pk_data_releases PRIMARY KEY (organization_id, id),
            CONSTRAINT uq_data_releases_request
                UNIQUE (organization_id, created_by, idempotency_key_hash),
            CONSTRAINT fk_data_releases_actor FOREIGN KEY (organization_id, created_by)
                REFERENCES app.users (organization_id, id),
            CONSTRAINT fk_data_releases_import
                FOREIGN KEY (organization_id, branch_id, disbursement_import_id)
                REFERENCES app.import_runs (organization_id, branch_id, id),
            CONSTRAINT fk_data_releases_applications
                FOREIGN KEY (organization_id, branch_id, applications_version_id)
                REFERENCES app.dataset_versions (organization_id, branch_id, id),
            CONSTRAINT fk_data_releases_loans
                FOREIGN KEY (organization_id, branch_id, loans_version_id)
                REFERENCES app.dataset_versions (organization_id, branch_id, id),
            CONSTRAINT ck_data_releases_state_valid CHECK (state = 'draft'),
            CONSTRAINT ck_data_releases_coverage_valid CHECK (
                coverage_start >= DATE '0001-01-01' AND as_of <= DATE '9999-12-31'
                AND coverage_start <= as_of
            ),
            CONSTRAINT ck_data_releases_delimiters_valid CHECK (
                applications_delimiter IN ('comma','semicolon','tab')
                AND loans_delimiter IN ('comma','semicolon','tab')
            ),
            CONSTRAINT ck_data_releases_hashes_valid CHECK (
                idempotency_key_hash ~ '^[0-9a-f]{64}$' AND request_hash ~ '^[0-9a-f]{64}$'
            )
        )
    """)
    op.execute("ALTER TABLE app.data_releases ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.data_releases FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON app.data_releases
        USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid)
        WITH CHECK (
            organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid
        )
    """)
    op.execute("REVOKE ALL ON app.data_releases FROM finsight_runtime, PUBLIC")
    op.execute("GRANT SELECT ON app.data_releases TO finsight_runtime")
    op.execute("""
        GRANT INSERT (
            organization_id, branch_id, created_by, disbursement_import_id,
            applications_version_id, applications_delimiter, loans_version_id, loans_delimiter,
            coverage_start, as_of, idempotency_key_hash, request_hash
        ) ON app.data_releases TO finsight_runtime
    """)
    _replace_audit_checks(allow_release=True)


def downgrade():
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        LOCK TABLE app.data_releases, app.audit_logs IN ACCESS EXCLUSIVE MODE NOWAIT
    """)
    op.execute("ALTER TABLE app.data_releases NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.audit_logs NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.data_releases)
                OR EXISTS (SELECT 1 FROM app.audit_logs WHERE action = 'release.create')
            THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade persisted data release drafts';
            END IF;
        END;
        $$
    """)
    _replace_audit_checks(allow_release=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    op.drop_table("data_releases", schema="app")
