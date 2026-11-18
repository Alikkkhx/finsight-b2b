"""Persist independent controls and one immutable validation per release."""

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

# Freeze the audit catalog of revision 0017.
_PRIOR_ACTIONS = (
    "action IN ('user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse','dataset.upload','dataset.preview',"
    "'dataset.map','job.queue','dataset.validate','dataset.import','release.create')"
)
_PRIOR_RESOURCES = (
    "resource_type IN ('user','organization','branch','session',"
    "'dataset_version','dataset_mapping','job','quality_report','import_run','data_release')"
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
        OR action = 'release.create' AND outcome = 'succeeded'
            AND resource_type = 'data_release' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'job.queue' AND outcome = 'succeeded'
            AND resource_type = 'job' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb), false)"""


_VALIDATION_EVENTS = """OR action = 'release.validate' AND outcome = 'succeeded'
        AND resource_type = 'release_check' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb
    OR action = 'release.control' AND outcome = 'succeeded'
        AND resource_type = 'coverage_control' AND actor_kind = 'system'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""


def _audit(*, allow_validation):
    actions, resources, events = _PRIOR_ACTIONS, _PRIOR_RESOURCES, _PRIOR_EVENTS
    if allow_validation:
        actions = actions.removesuffix(")") + ",'release.validate','release.control')"
        resources = resources.removesuffix(")") + ",'release_check','coverage_control')"
        events = events.replace("), false)", f" {_VALIDATION_EVENTS}), false)")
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
        ALTER TABLE app.data_releases
        ADD CONSTRAINT uq_data_releases_scope UNIQUE (organization_id, branch_id, id)
    """)
    op.execute("""
        CREATE TABLE app.coverage_controls (
            organization_id uuid NOT NULL,
            id uuid NOT NULL,
            branch_id uuid NOT NULL,
            reference varchar(128) NOT NULL,
            coverage_start date NOT NULL,
            as_of date NOT NULL,
            profile varchar(32) NOT NULL,
            checksum varchar(64) NOT NULL,
            expected jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT pk_coverage_controls PRIMARY KEY (organization_id,id),
            CONSTRAINT uq_coverage_controls_scope UNIQUE (organization_id,branch_id,id),
            CONSTRAINT fk_coverage_controls_branch FOREIGN KEY (organization_id,branch_id)
                REFERENCES app.branches (organization_id,id),
            CONSTRAINT ck_coverage_controls_coverage_valid CHECK (
                coverage_start >= DATE '0001-01-01' AND as_of <= DATE '9999-12-31'
                AND coverage_start <= as_of
            ),
            CONSTRAINT ck_coverage_controls_profile_valid
                CHECK (profile = 'disbursement-release-v1'),
            CONSTRAINT ck_coverage_controls_identity_valid CHECK (
                reference ~ '^[A-Za-z0-9._~-]{1,128}$' AND checksum ~ '^[0-9a-f]{64}$'
            ),
            CONSTRAINT ck_coverage_controls_expected_bounded CHECK (
                jsonb_typeof(expected) = 'object' AND octet_length(expected::text) <= 2048
            )
        )
    """)
    op.execute("""
        CREATE TABLE app.release_validations (
            organization_id uuid NOT NULL,
            release_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            control_id uuid,
            id uuid NOT NULL DEFAULT gen_random_uuid(),
            rules_version integer NOT NULL,
            input_checksum varchar(64) NOT NULL,
            error_count integer NOT NULL,
            errors jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT pk_release_validations PRIMARY KEY (organization_id,release_id),
            CONSTRAINT uq_release_validations_id UNIQUE (id),
            CONSTRAINT fk_release_validations_release FOREIGN KEY
                (organization_id,branch_id,release_id)
                REFERENCES app.data_releases (organization_id,branch_id,id),
            CONSTRAINT fk_release_validations_control FOREIGN KEY
                (organization_id,branch_id,control_id)
                REFERENCES app.coverage_controls (organization_id,branch_id,id),
            CONSTRAINT ck_release_validations_rules_valid CHECK (rules_version = 1),
            CONSTRAINT ck_release_validations_result_valid CHECK (
                input_checksum ~ '^[0-9a-f]{64}$' AND error_count BETWEEN 0 AND 1000000
            ),
            CONSTRAINT ck_release_validations_errors_bounded CHECK (
                CASE WHEN jsonb_typeof(errors) = 'array' THEN
                jsonb_array_length(errors) = LEAST(error_count,1000)
                AND octet_length(errors::text) <= 200000 ELSE false END
            )
        )
    """)
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    for table in ("coverage_controls", "release_validations"):
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON app.{table} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(f"REVOKE ALL ON app.{table} FROM PUBLIC, finsight_runtime")
        op.execute(f"GRANT SELECT ON app.{table} TO finsight_runtime")
    op.execute("""
        GRANT INSERT (
            organization_id,release_id,branch_id,control_id,rules_version,input_checksum,
            error_count,errors
        ) ON app.release_validations TO finsight_runtime
    """)
    _audit(allow_validation=True)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("""
        LOCK TABLE app.release_validations, app.coverage_controls, app.audit_logs
        IN ACCESS EXCLUSIVE MODE NOWAIT
    """)
    for table in ("release_validations", "coverage_controls", "audit_logs"):
        op.execute(f"ALTER TABLE app.{table} NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.release_validations)
                OR EXISTS (SELECT 1 FROM app.coverage_controls)
                OR EXISTS (SELECT 1 FROM app.audit_logs
                           WHERE action IN ('release.validate','release.control'))
            THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade persisted release validation history';
            END IF;
        END;
        $$
    """)
    _audit(allow_validation=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    op.drop_table("release_validations", schema="app")
    op.drop_table("coverage_controls", schema="app")
    op.drop_constraint("uq_data_releases_scope", "data_releases", schema="app", type_="unique")
