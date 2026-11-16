"""Persist immutable, tenant-scoped CSV quality reports."""

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


# Freeze both revisions independently of the runtime audit catalog.
_PRIOR_ACTIONS = (
    "'user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse','dataset.upload','dataset.preview',"
    "'dataset.map'"
)
_PRIOR_RESOURCES = "'user','organization','branch','session','dataset_version','dataset_mapping'"
_ACTOR_CHECK = """(actor_kind = 'user' AND actor_id IS NOT NULL
    OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)"""
_PRIOR_EVENTS = """action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
    OR action IN ('user.create','user.update') AND outcome = 'succeeded'
        AND resource_type = 'user' AND actor_kind != 'anonymous'
        AND NOT metadata ? 'reason_code'
    OR action IN ('session.create','session.refresh','session.revoke','session.reuse')
        AND outcome = 'succeeded' AND resource_type = 'session'
        AND actor_kind != 'anonymous' AND branch_id IS NULL
        AND metadata = '{"changed_fields":[]}'::jsonb
    OR action IN ('dataset.upload','dataset.preview') AND outcome = 'succeeded'
        AND resource_type = 'dataset_version' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb
    OR action = 'dataset.map' AND outcome = 'succeeded'
        AND resource_type = 'dataset_mapping' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""
_QUEUE_EVENT = """OR action = 'job.queue' AND outcome = 'succeeded'
        AND resource_type = 'job' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""
_QUALITY_EVENT = """OR action = 'dataset.validate' AND outcome = 'succeeded'
        AND resource_type = 'quality_report' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""


def _replace_audit_checks(*, allow_quality: bool):
    actions = _PRIOR_ACTIONS + ",'job.queue'" + (",'dataset.validate'" if allow_quality else "")
    resources = _PRIOR_RESOURCES + ",'job'" + (",'quality_report'" if allow_quality else "")
    events = _PRIOR_EVENTS + f" {_QUEUE_EVENT}" + (f" {_QUALITY_EVENT}" if allow_quality else "")
    op.execute("""
        ALTER TABLE app.audit_logs
            DROP CONSTRAINT ck_audit_logs_action_valid,
            DROP CONSTRAINT ck_audit_logs_resource_type_valid,
            DROP CONSTRAINT ck_audit_logs_event_consistent
    """)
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
        CREATE TABLE app.quality_reports (
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            dataset_version_id uuid NOT NULL,
            mapping_version integer NOT NULL,
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            source_checksum varchar(64) NOT NULL,
            mapping_checksum varchar(64) NOT NULL,
            row_count integer NOT NULL,
            error_count integer NOT NULL,
            errors jsonb NOT NULL,
            created_at timestamptz DEFAULT clock_timestamp() NOT NULL,
            CONSTRAINT pk_quality_reports
                PRIMARY KEY (organization_id, branch_id, dataset_version_id, mapping_version),
            CONSTRAINT uq_quality_reports_id UNIQUE (id),
            CONSTRAINT fk_quality_reports_mapping
                FOREIGN KEY (organization_id, branch_id, dataset_version_id, mapping_version)
                REFERENCES app.dataset_mappings (
                    organization_id, branch_id, dataset_version_id, ordinal
                ),
            CONSTRAINT ck_quality_reports_counts_valid
                CHECK (row_count BETWEEN 0 AND 100000 AND error_count BETWEEN 0 AND row_count * 7),
            CONSTRAINT ck_quality_reports_errors_bounded CHECK (
                CASE WHEN jsonb_typeof(errors) = 'array' THEN
                    jsonb_array_length(errors) = LEAST(error_count,1000)
                    AND octet_length(errors::text) <= 100000 ELSE false END
            )
        )
    """)
    op.execute("ALTER TABLE app.quality_reports ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.quality_reports FORCE ROW LEVEL SECURITY")
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    op.execute(
        "CREATE POLICY tenant_isolation ON app.quality_reports "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("REVOKE ALL ON app.quality_reports FROM finsight_runtime, PUBLIC")
    op.execute("GRANT SELECT ON app.quality_reports TO finsight_runtime")
    op.execute("""
        GRANT INSERT (
            organization_id, branch_id, dataset_version_id, mapping_version,
            source_checksum, mapping_checksum, row_count, error_count, errors
        ) ON app.quality_reports TO finsight_runtime
    """)
    _replace_audit_checks(allow_quality=True)


def downgrade():
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("LOCK TABLE app.quality_reports, app.audit_logs IN ACCESS EXCLUSIVE MODE NOWAIT")
    op.execute("ALTER TABLE app.quality_reports NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.audit_logs NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.quality_reports)
                OR EXISTS (SELECT 1 FROM app.audit_logs WHERE action = 'dataset.validate')
            THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade persisted dataset quality history';
            END IF;
        END;
        $$
    """)
    _replace_audit_checks(allow_quality=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    op.drop_table("quality_reports", schema="app")
