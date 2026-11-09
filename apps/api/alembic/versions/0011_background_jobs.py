"""Tenant-owned background jobs, execution attempts and outbox events."""

from alembic import op

revision = "0011"
down_revision = "0010"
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
_ERROR_CHECK = (
    "error_code IS NULL OR error_code IN ("
    "'SOURCE_UNAVAILABLE','DATASET_SOURCE_MISMATCH','INVALID_CSV','CSV_LIMIT_EXCEEDED',"
    "'PROCESSING_TIMEOUT','ACCESS_DENIED','INTERNAL_ERROR')"
)
_JOB_TABLES = ("jobs", "job_attempts", "outbox_events")


def _replace_audit_checks(*, allow_queue: bool):
    actions = _PRIOR_ACTIONS + (",'job.queue'" if allow_queue else "")
    resources = _PRIOR_RESOURCES + (",'job'" if allow_queue else "")
    events = _PRIOR_EVENTS + (f" {_QUEUE_EVENT}" if allow_queue else "")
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
    op.execute(f"""
        CREATE TABLE app.jobs (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            requested_by uuid NOT NULL,
            dataset_version_id uuid NOT NULL,
            kind varchar(24) DEFAULT 'parse_file' NOT NULL,
            delimiter varchar(12) NOT NULL,
            state varchar(12) DEFAULT 'queued' NOT NULL,
            created_at timestamptz DEFAULT clock_timestamp() NOT NULL,
            started_at timestamptz,
            finished_at timestamptz,
            error_code varchar(32),
            CONSTRAINT pk_jobs PRIMARY KEY (id),
            CONSTRAINT fk_jobs_requester FOREIGN KEY (organization_id, requested_by)
                REFERENCES app.users (organization_id, id),
            CONSTRAINT fk_jobs_dataset_version
                FOREIGN KEY (organization_id, branch_id, dataset_version_id)
                REFERENCES app.dataset_versions (organization_id, branch_id, id),
            CONSTRAINT uq_jobs_org_branch_id UNIQUE (organization_id, branch_id, id),
            CONSTRAINT ck_jobs_kind_valid CHECK (kind = 'parse_file'),
            CONSTRAINT ck_jobs_delimiter_valid CHECK (delimiter IN ('comma','semicolon','tab')),
            CONSTRAINT ck_jobs_error_code_valid CHECK ({_ERROR_CHECK}),
            CONSTRAINT ck_jobs_chronology CHECK (
                isfinite(created_at)
                AND (started_at IS NULL OR (isfinite(started_at) AND started_at >= created_at))
                AND (finished_at IS NULL OR (
                    isfinite(finished_at) AND finished_at >= COALESCE(started_at, created_at)
                ))
            ),
            CONSTRAINT ck_jobs_state_consistent CHECK (
                ((state = 'queued' AND finished_at IS NULL)
                OR (state = 'running' AND started_at IS NOT NULL AND finished_at IS NULL)
                OR (state = 'succeeded' AND started_at IS NOT NULL AND finished_at IS NOT NULL)
                OR (state IN ('failed','cancelled') AND finished_at IS NOT NULL))
                AND ((state = 'failed') = (error_code IS NOT NULL))
            )
        )
    """)
    op.execute("CREATE INDEX ix_jobs_requester ON app.jobs (organization_id, requested_by)")
    op.execute("""
        CREATE INDEX ix_jobs_dataset_version
            ON app.jobs (organization_id, branch_id, dataset_version_id)
    """)
    op.execute(f"""
        CREATE TABLE app.job_attempts (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            job_id uuid NOT NULL,
            ordinal integer NOT NULL,
            state varchar(12) DEFAULT 'running' NOT NULL,
            started_at timestamptz DEFAULT clock_timestamp() NOT NULL,
            finished_at timestamptz,
            error_code varchar(32),
            CONSTRAINT pk_job_attempts PRIMARY KEY (id),
            CONSTRAINT fk_job_attempts_job FOREIGN KEY (organization_id, branch_id, job_id)
                REFERENCES app.jobs (organization_id, branch_id, id),
            CONSTRAINT uq_job_attempts_job_ordinal
                UNIQUE (organization_id, branch_id, job_id, ordinal),
            CONSTRAINT ck_job_attempts_ordinal_valid CHECK (ordinal BETWEEN 1 AND 3),
            CONSTRAINT ck_job_attempts_error_code_valid CHECK ({_ERROR_CHECK}),
            CONSTRAINT ck_job_attempts_chronology CHECK (
                isfinite(started_at)
                AND (finished_at IS NULL OR (isfinite(finished_at) AND finished_at >= started_at))
            ),
            CONSTRAINT ck_job_attempts_state_consistent CHECK (
                ((state = 'running' AND finished_at IS NULL)
                OR (state IN ('succeeded','failed','cancelled') AND finished_at IS NOT NULL))
                AND ((state = 'failed') = (error_code IS NOT NULL))
            )
        )
    """)
    op.execute("""
        CREATE TABLE app.outbox_events (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            job_id uuid NOT NULL,
            event_type varchar(24) DEFAULT 'job.requested' NOT NULL,
            created_at timestamptz DEFAULT now() NOT NULL,
            available_at timestamptz DEFAULT now() NOT NULL,
            published_at timestamptz,
            CONSTRAINT pk_outbox_events PRIMARY KEY (id),
            CONSTRAINT fk_outbox_events_job FOREIGN KEY (organization_id, branch_id, job_id)
                REFERENCES app.jobs (organization_id, branch_id, id),
            CONSTRAINT uq_outbox_events_job_type
                UNIQUE (organization_id, branch_id, job_id, event_type),
            CONSTRAINT ck_outbox_events_event_type_valid CHECK (event_type = 'job.requested'),
            CONSTRAINT ck_outbox_events_chronology CHECK (
                isfinite(created_at) AND isfinite(available_at) AND available_at >= created_at
                AND (
                    published_at IS NULL
                    OR (isfinite(published_at) AND published_at >= available_at)
                )
            )
        )
    """)
    op.execute("""
        CREATE INDEX ix_outbox_events_pending
            ON app.outbox_events (organization_id, available_at, id) WHERE published_at IS NULL
    """)

    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    for table in _JOB_TABLES:
        qualified = f"app.{table}"
        op.execute(f"ALTER TABLE {qualified} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {qualified} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {qualified} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(f"REVOKE ALL ON TABLE {qualified} FROM finsight_runtime, PUBLIC")
        op.execute(f"GRANT SELECT ON TABLE {qualified} TO finsight_runtime")
    op.execute("""
        GRANT INSERT (id, organization_id, branch_id, requested_by, dataset_version_id, delimiter)
            ON TABLE app.jobs TO finsight_runtime
    """)
    op.execute(
        "GRANT INSERT (organization_id, branch_id, job_id) "
        "ON TABLE app.outbox_events TO finsight_runtime"
    )
    _replace_audit_checks(allow_queue=True)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        LOCK TABLE app.jobs, app.job_attempts, app.outbox_events, app.audit_logs
            IN ACCESS EXCLUSIVE MODE NOWAIT
    """)
    # The owner needs to check every tenant while holding the locks.
    for table in (*_JOB_TABLES, "audit_logs"):
        op.execute(f"ALTER TABLE app.{table} NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.jobs)
                OR EXISTS (SELECT 1 FROM app.job_attempts)
                OR EXISTS (SELECT 1 FROM app.outbox_events)
                OR EXISTS (
                    SELECT 1 FROM app.audit_logs WHERE action = 'job.queue' OR resource_type = 'job'
                )
            THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade nonempty background jobs or job audit history';
            END IF;
        END $$;
    """)
    _replace_audit_checks(allow_queue=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    for table in reversed(_JOB_TABLES):
        op.drop_table(table, schema="app")
