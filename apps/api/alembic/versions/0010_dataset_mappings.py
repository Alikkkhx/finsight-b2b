"""Tenant-owned immutable CSV mappings and the corresponding audit event."""

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

# Freeze both revisions independently of the runtime audit catalog.
_PRIOR_ACTIONS = (
    "'user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse','dataset.upload','dataset.preview'"
)
_PRIOR_RESOURCES = "'user','organization','branch','session','dataset_version'"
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
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""
_MAPPING_EVENT = """OR action = 'dataset.map' AND outcome = 'succeeded'
        AND resource_type = 'dataset_mapping' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{"changed_fields":[]}'::jsonb"""


def _replace_audit_checks(*, allow_mapping: bool):
    actions = _PRIOR_ACTIONS + (",'dataset.map'" if allow_mapping else "")
    resources = _PRIOR_RESOURCES + (",'dataset_mapping'" if allow_mapping else "")
    events = _PRIOR_EVENTS + (f" {_MAPPING_EVENT}" if allow_mapping else "")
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
        CREATE TABLE app.dataset_mappings (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            dataset_version_id uuid NOT NULL,
            created_by uuid NOT NULL,
            ordinal integer NOT NULL,
            schema_version integer NOT NULL,
            checksum varchar(64) NOT NULL,
            delimiter varchar(12) NOT NULL,
            columns jsonb NOT NULL,
            created_at timestamptz DEFAULT now() NOT NULL,
            CONSTRAINT pk_dataset_mappings PRIMARY KEY (id),
            CONSTRAINT fk_dataset_mappings_dataset_version
                FOREIGN KEY (organization_id, branch_id, dataset_version_id)
                REFERENCES app.dataset_versions (organization_id, branch_id, id),
            CONSTRAINT fk_dataset_mappings_creator FOREIGN KEY (organization_id, created_by)
                REFERENCES app.users (organization_id, id),
            CONSTRAINT uq_dataset_mappings_org_branch_id UNIQUE (organization_id, branch_id, id),
            CONSTRAINT uq_dataset_mappings_version_ordinal
                UNIQUE (organization_id, branch_id, dataset_version_id, ordinal),
            CONSTRAINT ck_dataset_mappings_ordinal_positive CHECK (ordinal > 0),
            CONSTRAINT ck_dataset_mappings_schema_version_positive CHECK (schema_version > 0),
            CONSTRAINT ck_dataset_mappings_checksum_valid CHECK (checksum ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_dataset_mappings_delimiter_valid
                CHECK (delimiter IN ('comma','semicolon','tab')),
            CONSTRAINT ck_dataset_mappings_columns_bounded CHECK (
                CASE WHEN jsonb_typeof(columns) = 'array' THEN
                    jsonb_array_length(columns) BETWEEN 1 AND 64
                    AND octet_length(columns::text) <= 65536
                ELSE false END
            )
        )
    """)
    op.execute("""
        CREATE INDEX ix_dataset_mappings_creator
            ON app.dataset_mappings (organization_id, created_by)
    """)
    op.execute("ALTER TABLE app.dataset_mappings ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.dataset_mappings FORCE ROW LEVEL SECURITY")
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    op.execute(
        "CREATE POLICY tenant_isolation ON app.dataset_mappings "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )
    op.execute("REVOKE ALL ON TABLE app.dataset_mappings FROM finsight_runtime, PUBLIC")
    op.execute("GRANT SELECT, INSERT ON TABLE app.dataset_mappings TO finsight_runtime")
    _replace_audit_checks(allow_mapping=True)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("LOCK TABLE app.dataset_mappings, app.audit_logs IN ACCESS EXCLUSIVE MODE NOWAIT")
    # The owner needs to check all tenant rows while holding both locks.
    op.execute("ALTER TABLE app.dataset_mappings NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.audit_logs NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.dataset_mappings) OR EXISTS (
                SELECT 1 FROM app.audit_logs
                WHERE action = 'dataset.map' OR resource_type = 'dataset_mapping'
            ) THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade nonempty dataset mappings or mapping audit history';
            END IF;
        END $$;
    """)
    _replace_audit_checks(allow_mapping=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    op.drop_table("dataset_mappings", schema="app")
