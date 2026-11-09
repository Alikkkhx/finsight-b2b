"""Bounded dispatch and fenced execution of durable CSV parse jobs."""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

_JOB_TABLES = ("jobs", "job_attempts", "outbox_events")
_PUBLIC_FUNCTIONS = (
    "due_job_routes()",
    "resolve_job_organization(uuid)",
    "lock_job_dispatch(uuid)",
    "mark_job_dispatch(uuid,boolean)",
    "claim_parse_job(uuid)",
    "expire_parse_job(uuid)",
    "finish_parse_job(uuid,uuid,text,integer,integer)",
)
_PRIVATE_FUNCTIONS = (
    "index_job_request()",
    "settle_parse_job(uuid,uuid,boolean,text,integer,integer)",
)


def _install_scheduler():
    op.execute("""
        CREATE FUNCTION app.index_job_request() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            INSERT INTO app.job_routes (job_id, organization_id, wake_at)
            SELECT j.id, j.organization_id,
                CASE WHEN j.state = 'queued' THEN NEW.available_at ELSE NULL END
            FROM app.jobs j
            WHERE j.id = NEW.job_id AND j.organization_id = NEW.organization_id
                AND j.branch_id = NEW.branch_id
            ON CONFLICT (job_id) DO UPDATE SET wake_at = EXCLUDED.wake_at
            WHERE app.job_routes.organization_id = EXCLUDED.organization_id;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER index_job_request AFTER INSERT ON app.outbox_events
            FOR EACH ROW EXECUTE FUNCTION app.index_job_request()
    """)
    op.execute("""
        CREATE FUNCTION app.due_job_routes()
        RETURNS TABLE (job_id uuid, organization_id uuid)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
            SELECT r.job_id, r.organization_id
            FROM app.job_routes r
            WHERE r.wake_at <= statement_timestamp()
            ORDER BY r.wake_at, r.job_id
            LIMIT 16
        $$
    """)
    op.execute("""
        CREATE FUNCTION app.resolve_job_organization(p_job_id uuid) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
            SELECT r.organization_id
            FROM app.job_routes r
            WHERE r.job_id = p_job_id
        $$
    """)
    op.execute("""
        CREATE FUNCTION app.lock_job_dispatch(p_job_id uuid) RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog AS $$
            SELECT EXISTS (
                SELECT 1
                FROM app.jobs j
                JOIN app.job_routes r ON r.job_id = j.id
                    AND r.organization_id = j.organization_id
                JOIN app.outbox_events o ON o.job_id = j.id
                    AND o.organization_id = j.organization_id AND o.branch_id = j.branch_id
                WHERE j.id = p_job_id
                    AND j.organization_id = NULLIF(current_setting('app.organization_id',true),
                                                   '')::uuid
                    AND j.state = 'queued' AND j.kind = 'parse_file'
                    AND o.available_at <= statement_timestamp()
                    AND r.wake_at <= statement_timestamp()
                FOR UPDATE OF j SKIP LOCKED
            )
        $$
    """)
    op.execute("""
        CREATE FUNCTION app.mark_job_dispatch(p_job_id uuid, p_published boolean) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        SET lock_timeout = '2s' AS $$
        DECLARE
            tenant uuid := NULLIF(current_setting('app.organization_id', true), '')::uuid;
            marked_at timestamptz;
        BEGIN
            IF p_published IS NULL OR NOT app.lock_job_dispatch(p_job_id) THEN
                RETURN false;
            END IF;
            marked_at := clock_timestamp();
            IF p_published THEN
                UPDATE app.outbox_events o
                SET published_at = GREATEST(marked_at, o.available_at, o.published_at)
                FROM app.jobs j
                WHERE j.id = p_job_id AND j.organization_id = tenant
                    AND o.job_id = j.id AND o.organization_id = tenant
                    AND o.branch_id = j.branch_id;
            END IF;
            UPDATE app.job_routes r
            SET wake_at = GREATEST(marked_at, r.wake_at) +
                CASE WHEN p_published THEN interval '30 seconds' ELSE interval '3 seconds' END
            WHERE r.job_id = p_job_id AND r.organization_id = tenant;
            RETURN FOUND;
        END;
        $$
    """)


def _install_claim():
    op.execute("""
        CREATE FUNCTION app.claim_parse_job(p_job_id uuid) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog
        SET lock_timeout = '2s' AS $$
        DECLARE
            tenant uuid := NULLIF(current_setting('app.organization_id', true), '')::uuid;
            job app.jobs%ROWTYPE;
            attempt_id uuid;
            next_ordinal integer;
            claim_at timestamptz;
        BEGIN
            SELECT j.* INTO job
            FROM app.jobs j
            JOIN app.job_routes r ON r.job_id = j.id AND r.organization_id = j.organization_id
            WHERE j.id = p_job_id AND j.organization_id = tenant
                AND j.state = 'queued' AND j.kind = 'parse_file'
            FOR UPDATE OF j;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;
            claim_at := clock_timestamp();
            IF NOT EXISTS (
                SELECT 1 FROM app.outbox_events o
                WHERE o.job_id = job.id AND o.organization_id = tenant
                    AND o.branch_id = job.branch_id AND o.available_at <= claim_at
            ) THEN
                RETURN NULL;
            END IF;
            SELECT COALESCE(max(a.ordinal), 0) + 1,
                GREATEST(claim_at, job.created_at, job.started_at, max(a.finished_at))
            INTO next_ordinal, claim_at
            FROM app.job_attempts a
            WHERE a.job_id = job.id AND a.organization_id = tenant AND a.branch_id = job.branch_id
            HAVING count(*) FILTER (WHERE a.state = 'running') = 0;
            IF NOT FOUND OR next_ordinal > 3 THEN
                RETURN NULL;
            END IF;
            INSERT INTO app.job_attempts (organization_id, branch_id, job_id, ordinal, started_at)
            VALUES (tenant, job.branch_id, job.id, next_ordinal, claim_at)
            RETURNING id INTO attempt_id;
            UPDATE app.jobs j
            SET state = 'running', started_at = COALESCE(j.started_at, claim_at)
            WHERE j.id = job.id AND j.organization_id = tenant AND j.branch_id = job.branch_id;
            UPDATE app.job_routes r SET wake_at = claim_at + interval '45 seconds'
            WHERE r.job_id = job.id AND r.organization_id = tenant;
            RETURN attempt_id;
        END;
        $$
    """)


def _install_completion():
    op.execute("""
        CREATE FUNCTION app.settle_parse_job(
            p_job_id uuid, p_attempt_id uuid, p_expire boolean,
            p_error text, p_rows integer, p_columns integer
        ) RETURNS boolean
        LANGUAGE plpgsql SET search_path = pg_catalog AS $$
        DECLARE
            tenant uuid := NULLIF(current_setting('app.organization_id', true), '')::uuid;
            job app.jobs%ROWTYPE;
            attempt app.job_attempts%ROWTYPE;
            settled_at timestamptz;
            next_wake timestamptz;
        BEGIN
            IF p_error IS NULL THEN
                IF p_rows IS NULL OR p_rows NOT BETWEEN 0 AND 100000
                    OR p_columns IS NULL OR p_columns NOT BETWEEN 1 AND 64 THEN
                    RETURN false;
                END IF;
            ELSIF p_error NOT IN (
                'SOURCE_UNAVAILABLE','DATASET_SOURCE_MISMATCH','INVALID_CSV','CSV_LIMIT_EXCEEDED',
                'PROCESSING_TIMEOUT','ACCESS_DENIED','INTERNAL_ERROR'
            ) OR p_rows IS NOT NULL OR p_columns IS NOT NULL THEN
                RETURN false;
            END IF;
            SELECT j.* INTO job
            FROM app.jobs j
            JOIN app.job_routes r ON r.job_id = j.id AND r.organization_id = j.organization_id
            WHERE j.id = p_job_id AND j.organization_id = tenant
                AND j.state = 'running' AND j.kind = 'parse_file'
            FOR UPDATE OF j;
            IF NOT FOUND THEN
                RETURN false;
            END IF;
            SELECT a.* INTO attempt
            FROM app.job_attempts a
            WHERE a.job_id = job.id AND a.organization_id = tenant AND a.branch_id = job.branch_id
            ORDER BY a.ordinal DESC
            LIMIT 1
            FOR UPDATE OF a;
            IF NOT FOUND OR attempt.state <> 'running'
                OR (NOT p_expire AND attempt.id IS DISTINCT FROM p_attempt_id) THEN
                RETURN false;
            END IF;
            settled_at := clock_timestamp();
            IF p_expire <> (settled_at >= attempt.started_at + interval '45 seconds') THEN
                RETURN false;
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM app.outbox_events o
                WHERE o.job_id = job.id AND o.organization_id = tenant
                    AND o.branch_id = job.branch_id
            ) THEN
                RETURN false;
            END IF;
            settled_at := GREATEST(settled_at, job.created_at, job.started_at, attempt.started_at);
            UPDATE app.job_attempts a
            SET state = CASE WHEN p_error IS NULL THEN 'succeeded' ELSE 'failed' END,
                finished_at = settled_at, error_code = p_error
            WHERE a.id = attempt.id AND a.job_id = job.id
                AND a.organization_id = tenant AND a.branch_id = job.branch_id;
            IF p_error IN ('SOURCE_UNAVAILABLE','PROCESSING_TIMEOUT') AND attempt.ordinal < 3 THEN
                UPDATE app.outbox_events o
                SET available_at = GREATEST(settled_at, o.created_at) +
                        CASE WHEN attempt.ordinal = 1 THEN interval '2 seconds'
                             ELSE interval '4 seconds' END * (0.75 + 0.25 * random()),
                    published_at = NULL
                WHERE o.job_id = job.id AND o.organization_id = tenant
                    AND o.branch_id = job.branch_id
                RETURNING o.available_at INTO next_wake;
                UPDATE app.jobs j SET state = 'queued'
                WHERE j.id = job.id AND j.organization_id = tenant AND j.branch_id = job.branch_id;
            ELSE
                UPDATE app.jobs j
                SET state = CASE WHEN p_error IS NULL THEN 'succeeded' ELSE 'failed' END,
                    finished_at = settled_at, error_code = p_error,
                    parsed_rows = p_rows, parsed_columns = p_columns
                WHERE j.id = job.id AND j.organization_id = tenant AND j.branch_id = job.branch_id;
            END IF;
            UPDATE app.job_routes r SET wake_at = next_wake
            WHERE r.job_id = job.id AND r.organization_id = tenant;
            RETURN true;
        END;
        $$
    """)
    op.execute("""
        CREATE FUNCTION app.expire_parse_job(p_job_id uuid) RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog
        SET lock_timeout = '2s' AS $$
            WITH candidate AS MATERIALIZED (
                SELECT j.id
                FROM app.jobs j
                JOIN app.job_routes r ON r.job_id = j.id
                    AND r.organization_id = j.organization_id
                WHERE j.id = p_job_id
                    AND j.organization_id = NULLIF(current_setting('app.organization_id',true),
                                                   '')::uuid
                    AND j.state = 'running' AND j.kind = 'parse_file'
                    AND r.wake_at <= statement_timestamp()
                FOR UPDATE OF j SKIP LOCKED
            )
            SELECT COALESCE((
                SELECT app.settle_parse_job(c.id, NULL, true, 'PROCESSING_TIMEOUT', NULL, NULL)
                FROM candidate c
            ), false)
        $$
    """)
    op.execute("""
        CREATE FUNCTION app.finish_parse_job(
            p_job_id uuid, p_attempt_id uuid, p_error text, p_rows integer, p_columns integer
        ) RETURNS boolean
        LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog
        SET lock_timeout = '2s' AS $$
            SELECT app.settle_parse_job(p_job_id, p_attempt_id, false, p_error, p_rows, p_columns)
        $$
    """)


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        ALTER TABLE app.jobs
            ADD COLUMN parsed_rows integer,
            ADD COLUMN parsed_columns integer,
            ADD CONSTRAINT ck_jobs_parse_counts CHECK (
                (parsed_rows IS NULL AND parsed_columns IS NULL)
                OR (state = 'succeeded' AND parsed_rows IS NOT NULL AND parsed_columns IS NOT NULL
                    AND parsed_rows BETWEEN 0 AND 100000 AND parsed_columns BETWEEN 1 AND 64)
            )
    """)
    op.execute("""
        CREATE TABLE app.job_routes (
            job_id uuid NOT NULL,
            organization_id uuid NOT NULL,
            wake_at timestamptz,
            CONSTRAINT pk_job_routes PRIMARY KEY (job_id),
            CONSTRAINT fk_job_routes_job_id_jobs FOREIGN KEY (job_id)
                REFERENCES app.jobs (id) ON DELETE CASCADE,
            CONSTRAINT ck_job_routes_wake_at_finite CHECK (wake_at IS NULL OR isfinite(wake_at))
        )
    """)
    op.execute("""
        CREATE INDEX ix_job_routes_due ON app.job_routes (wake_at, job_id)
            WHERE wake_at IS NOT NULL
    """)
    op.execute("REVOKE ALL ON TABLE app.job_routes FROM PUBLIC, finsight_runtime")
    op.execute("LOCK TABLE app.job_attempts, app.outbox_events IN ACCESS EXCLUSIVE MODE")
    for table in _JOB_TABLES:
        op.execute(f"ALTER TABLE app.{table} NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        INSERT INTO app.job_routes (job_id, organization_id, wake_at)
        SELECT j.id, j.organization_id,
            CASE
                WHEN j.state = 'queued' AND a.state IS DISTINCT FROM 'running'
                    AND COALESCE(a.ordinal, 0) < 3 THEN
                        CASE WHEN o.published_at IS NULL THEN o.available_at
                            ELSE GREATEST(o.available_at, o.published_at + interval '30 seconds')
                        END
                WHEN j.state = 'running' AND a.state = 'running' AND o.id IS NOT NULL
                    THEN a.started_at + interval '45 seconds'
                ELSE NULL
            END
        FROM app.jobs j
        LEFT JOIN app.outbox_events o ON o.job_id = j.id AND o.organization_id = j.organization_id
            AND o.branch_id = j.branch_id
        LEFT JOIN LATERAL (
            SELECT t.state, t.ordinal, t.started_at
            FROM app.job_attempts t
            WHERE t.job_id = j.id AND t.organization_id = j.organization_id
                AND t.branch_id = j.branch_id
            ORDER BY t.ordinal DESC LIMIT 1
        ) a ON true
    """)
    for table in _JOB_TABLES:
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
    _install_scheduler()
    _install_claim()
    _install_completion()
    for function in (*_PUBLIC_FUNCTIONS, *_PRIVATE_FUNCTIONS):
        op.execute(f"REVOKE ALL ON FUNCTION app.{function} FROM PUBLIC, finsight_runtime")
    for function in _PUBLIC_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION app.{function} TO finsight_runtime")


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        LOCK TABLE app.jobs, app.job_attempts, app.outbox_events, app.job_routes
            IN ACCESS EXCLUSIVE MODE NOWAIT
    """)
    for table in _JOB_TABLES:
        op.execute(f"ALTER TABLE app.{table} NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM app.jobs
                WHERE state <> 'queued' OR started_at IS NOT NULL OR parsed_rows IS NOT NULL
            ) OR EXISTS (SELECT 1 FROM app.job_attempts) OR EXISTS (
                SELECT 1
                FROM app.outbox_events o
                LEFT JOIN app.job_routes r ON r.job_id = o.job_id
                    AND r.organization_id = o.organization_id
                WHERE o.published_at IS NOT NULL OR o.available_at <> o.created_at
                    OR r.wake_at IS DISTINCT FROM o.available_at
            ) THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade background job execution history';
            END IF;
        END;
        $$
    """)
    for table in _JOB_TABLES:
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
    op.execute("DROP TRIGGER index_job_request ON app.outbox_events")
    for function in (*reversed(_PUBLIC_FUNCTIONS), *_PRIVATE_FUNCTIONS):
        op.execute(f"DROP FUNCTION app.{function}")
    op.drop_table("job_routes", schema="app")
    op.execute("""
        ALTER TABLE app.jobs DROP CONSTRAINT ck_jobs_parse_counts,
            DROP COLUMN parsed_rows, DROP COLUMN parsed_columns
    """)
