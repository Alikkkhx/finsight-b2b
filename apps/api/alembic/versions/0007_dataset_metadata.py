"""Tenant-owned dataset identities and immutable version metadata."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("""
        CREATE TABLE app.datasets (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            uploaded_by uuid NOT NULL,
            kind varchar(32) NOT NULL,
            created_at timestamptz DEFAULT now() NOT NULL,
            CONSTRAINT pk_datasets PRIMARY KEY (id),
            CONSTRAINT fk_datasets_branch FOREIGN KEY (organization_id, branch_id)
                REFERENCES app.branches (organization_id, id),
            CONSTRAINT fk_datasets_uploader FOREIGN KEY (organization_id, uploaded_by)
                REFERENCES app.users (organization_id, id),
            CONSTRAINT uq_datasets_org_branch_id UNIQUE (organization_id, branch_id, id),
            CONSTRAINT ck_datasets_kind_valid CHECK (kind IN (
                'applications', 'decisions', 'loans', 'disbursements', 'loan_snapshots',
                'customer_loan_links', 'customer_segments', 'payment_schedules',
                'payment_obligations', 'payments', 'payment_allocations', 'kpi_targets'
            ))
        )
    """)
    op.execute("""
        CREATE INDEX ix_datasets_uploader ON app.datasets (organization_id, uploaded_by)
    """)
    op.execute("""
        CREATE TABLE app.dataset_versions (
            id uuid DEFAULT gen_random_uuid() NOT NULL,
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            dataset_id uuid NOT NULL,
            ordinal integer NOT NULL,
            schema_version integer NOT NULL,
            mapping_version integer,
            checksum varchar(64) NOT NULL,
            storage_key varchar(95) NOT NULL,
            file_name varchar(255) NOT NULL,
            size bigint NOT NULL,
            record_count bigint,
            state varchar(24) DEFAULT 'uploaded' NOT NULL,
            created_at timestamptz DEFAULT now() NOT NULL,
            CONSTRAINT pk_dataset_versions PRIMARY KEY (id),
            CONSTRAINT fk_dataset_versions_dataset
                FOREIGN KEY (organization_id, branch_id, dataset_id)
                REFERENCES app.datasets (organization_id, branch_id, id),
            CONSTRAINT uq_dataset_versions_org_branch_id UNIQUE (organization_id, branch_id, id),
            CONSTRAINT uq_dataset_versions_dataset_ordinal
                UNIQUE (organization_id, branch_id, dataset_id, ordinal),
            CONSTRAINT uq_dataset_versions_storage_key UNIQUE (storage_key),
            CONSTRAINT ck_dataset_versions_ordinal_positive CHECK (ordinal > 0),
            CONSTRAINT ck_dataset_versions_schema_version_positive CHECK (schema_version > 0),
            CONSTRAINT ck_dataset_versions_mapping_version_positive
                CHECK (mapping_version IS NULL OR mapping_version > 0),
            CONSTRAINT ck_dataset_versions_checksum_valid CHECK (checksum ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_dataset_versions_storage_key_valid CHECK (
                storage_key ~ ('^organizations/' || organization_id::text
                    || '/objects/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
            ),
            CONSTRAINT ck_dataset_versions_file_name_valid CHECK (
                file_name ~ '[^[:space:]]' AND file_name NOT IN ('.', '..')
                AND position('/' IN file_name) = 0 AND position(chr(92) IN file_name) = 0
                AND file_name !~ '[[:cntrl:]]'
            ),
            CONSTRAINT ck_dataset_versions_size_nonnegative CHECK (size >= 0),
            CONSTRAINT ck_dataset_versions_record_count_nonnegative
                CHECK (record_count IS NULL OR record_count >= 0),
            CONSTRAINT ck_dataset_versions_state_valid CHECK (state IN (
                'uploaded', 'parsing', 'mapping_required', 'mapped', 'validating',
                'validated', 'rejected', 'importing', 'imported', 'failed'
            ))
        )
    """)
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    for table in ("app.datasets", "app.dataset_versions"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
        op.execute(f"REVOKE ALL ON TABLE {table} FROM finsight_runtime, PUBLIC")
        op.execute(f"GRANT SELECT, INSERT ON TABLE {table} TO finsight_runtime")


def downgrade():
    # The owner must see all rows, including other tenants. Exclusive locks prevent
    # concurrent inserts between the guard and the drop. Alembic rolls back this
    # whole DDL transaction, including the FORCE changes, if the guard fails.
    op.execute("LOCK TABLE app.datasets, app.dataset_versions IN ACCESS EXCLUSIVE MODE NOWAIT")
    op.execute("ALTER TABLE app.datasets NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE app.dataset_versions NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.datasets)
                OR EXISTS (SELECT 1 FROM app.dataset_versions) THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade nonempty dataset metadata';
            END IF;
        END $$;
    """)
    op.drop_table("dataset_versions", schema="app")
    op.drop_table("datasets", schema="app")
