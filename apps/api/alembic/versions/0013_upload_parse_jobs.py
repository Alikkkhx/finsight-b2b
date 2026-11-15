"""Bind completed upload receipts to their automatic parse jobs."""

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        ALTER TABLE app.dataset_uploads ADD COLUMN result_job_id uuid,
            ADD CONSTRAINT fk_dataset_uploads_result_job
                FOREIGN KEY (organization_id, branch_id, result_job_id)
                REFERENCES app.jobs (organization_id, branch_id, id),
            ADD CONSTRAINT ck_dataset_uploads_job_requires_version
                CHECK (result_job_id IS NULL OR result_version_id IS NOT NULL)
    """)
    op.execute("GRANT UPDATE (result_job_id) ON app.dataset_uploads TO finsight_runtime")


def downgrade():
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("LOCK TABLE app.dataset_uploads IN ACCESS EXCLUSIVE MODE NOWAIT")
    op.execute("ALTER TABLE app.dataset_uploads NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM app.dataset_uploads WHERE result_job_id IS NOT NULL
            ) THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade persisted upload job receipts';
            END IF;
        END;
        $$
    """)
    op.execute("ALTER TABLE app.dataset_uploads FORCE ROW LEVEL SECURITY")
    op.execute("""
        ALTER TABLE app.dataset_uploads DROP CONSTRAINT fk_dataset_uploads_result_job,
            DROP CONSTRAINT ck_dataset_uploads_job_requires_version,
            DROP COLUMN result_job_id
    """)
