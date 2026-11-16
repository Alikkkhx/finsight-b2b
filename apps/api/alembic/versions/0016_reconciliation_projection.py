"""Allow the authorized reconciliation service to project staged reference keys."""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

_COLUMNS = "organization_id, branch_id, import_id, row_number, loan_key, application_key"


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"GRANT SELECT ({_COLUMNS}) ON app.staged_disbursements TO finsight_runtime")


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(f"REVOKE SELECT ({_COLUMNS}) ON app.staged_disbursements FROM finsight_runtime")
