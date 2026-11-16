"""Persist validated CSV disbursements in tenant-scoped staging tables."""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

_TABLES = ("import_runs", "staged_disbursements")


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


_IMPORT_EVENT = """OR action = 'dataset.import' AND outcome = 'succeeded'
        AND resource_type = 'import_run' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""


def _replace_audit_checks(*, allow_import: bool):
    actions = (
        _PRIOR_ACTIONS
        + ",'job.queue','dataset.validate'"
        + (",'dataset.import'" if allow_import else "")
    )
    resources = (
        _PRIOR_RESOURCES + ",'job','quality_report'" + (",'import_run'" if allow_import else "")
    )
    events = (
        _PRIOR_EVENTS
        + f" {_QUEUE_EVENT}"
        + f" {_QUALITY_EVENT}"
        + (f" {_IMPORT_EVENT}" if allow_import else "")
    )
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
        CREATE TABLE app.import_runs (
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            dataset_version_id uuid NOT NULL,
            mapping_version integer NOT NULL,
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            row_count integer NOT NULL,
            created_at timestamptz DEFAULT clock_timestamp() NOT NULL,
            CONSTRAINT pk_import_runs
                PRIMARY KEY (organization_id, branch_id, dataset_version_id, mapping_version),
            CONSTRAINT uq_import_runs_id UNIQUE (id),
            CONSTRAINT uq_import_runs_scope_id UNIQUE (organization_id, branch_id, id),
            CONSTRAINT fk_import_runs_quality
                FOREIGN KEY (organization_id, branch_id, dataset_version_id, mapping_version)
                REFERENCES app.quality_reports (
                    organization_id, branch_id, dataset_version_id, mapping_version
                ),
            CONSTRAINT ck_import_runs_row_count_valid CHECK (row_count BETWEEN 0 AND 100000)
        )
    """)
    op.execute("""
        CREATE TABLE app.staged_disbursements (
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            import_id uuid NOT NULL,
            row_number integer NOT NULL,
            event_key text NOT NULL,
            loan_key text NOT NULL,
            application_key text NOT NULL,
            disbursement_at timestamptz NOT NULL,
            amount numeric(20,2) NOT NULL,
            currency varchar(3) NOT NULL,
            status varchar(8) NOT NULL,
            CONSTRAINT pk_staged_disbursements
                PRIMARY KEY (organization_id, branch_id, import_id, row_number),
            CONSTRAINT fk_staged_disbursements_import
                FOREIGN KEY (organization_id, branch_id, import_id)
                REFERENCES app.import_runs (organization_id, branch_id, id),
            CONSTRAINT ck_staged_disbursements_row_number_valid
                CHECK (row_number BETWEEN 2 AND 100001),
            CONSTRAINT ck_staged_disbursements_amount_valid
                CHECK (amount BETWEEN 0 AND 999999999999999999.99),
            CONSTRAINT ck_staged_disbursements_domain_valid
                CHECK (currency = 'KZT' AND status = 'posted'),
            CONSTRAINT ck_staged_disbursements_timestamp_finite CHECK (isfinite(disbursement_at)),
            CONSTRAINT ck_staged_disbursements_required_keys CHECK (
                length(btrim(event_key)) > 0 AND length(btrim(loan_key)) > 0
                AND length(btrim(application_key)) > 0
            )
        )
    """)
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    for table in _TABLES:
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON app.{table} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(f"REVOKE ALL ON app.{table} FROM finsight_runtime, PUBLIC")
    op.execute("GRANT SELECT ON app.import_runs TO finsight_runtime")
    op.execute("""
        GRANT INSERT (organization_id, branch_id, dataset_version_id, mapping_version, row_count)
        ON app.import_runs TO finsight_runtime
    """)
    op.execute("GRANT INSERT ON app.staged_disbursements TO finsight_runtime")
    _replace_audit_checks(allow_import=True)


def downgrade():
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        LOCK TABLE app.staged_disbursements, app.import_runs, app.audit_logs
            IN ACCESS EXCLUSIVE MODE NOWAIT
    """)
    for table in (*_TABLES, "audit_logs"):
        op.execute(f"ALTER TABLE app.{table} NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.import_runs)
                OR EXISTS (SELECT 1 FROM app.staged_disbursements)
                OR EXISTS (SELECT 1 FROM app.audit_logs WHERE action = 'dataset.import')
            THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade persisted staging imports';
            END IF;
        END;
        $$
    """)
    _replace_audit_checks(allow_import=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    for table in reversed(_TABLES):
        op.drop_table(table, schema="app")
