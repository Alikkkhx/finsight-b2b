"""Extend the audit catalog with successful dataset previews."""

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

# Keep both revisions independent of the evolving application audit catalog.
_PRIOR_ACTIONS = (
    "'user.create','user.update','access.check','session.create',"
    "'session.refresh','session.revoke','session.reuse','dataset.upload'"
)
_ACTOR_CHECK = """(actor_kind = 'user' AND actor_id IS NOT NULL
    OR actor_kind IN ('system','anonymous') AND actor_id IS NULL)"""
_PRIOR_EVENTS = """action = 'access.check' AND outcome = 'denied' AND metadata ? 'reason_code'
    OR action IN ('user.create','user.update') AND outcome = 'succeeded'
        AND resource_type = 'user' AND actor_kind != 'anonymous'
        AND NOT metadata ? 'reason_code'
    OR action IN ('session.create','session.refresh','session.revoke','session.reuse')
        AND outcome = 'succeeded' AND resource_type = 'session'
        AND actor_kind != 'anonymous' AND branch_id IS NULL
        AND metadata = '{"changed_fields":[]}'::jsonb"""


def _replace_audit_checks(*, allow_preview: bool):
    actions = _PRIOR_ACTIONS + (",'dataset.preview'" if allow_preview else "")
    dataset_actions = (
        "action IN ('dataset.upload','dataset.preview')"
        if allow_preview
        else "action = 'dataset.upload'"
    )
    dataset_event = f"""OR {dataset_actions} AND outcome = 'succeeded'
        AND resource_type = 'dataset_version' AND actor_kind = 'user'
        AND branch_id IS NOT NULL AND metadata = '{{"changed_fields":[]}}'::jsonb"""
    op.execute("""
        ALTER TABLE app.audit_logs
            DROP CONSTRAINT ck_audit_logs_action_valid,
            DROP CONSTRAINT ck_audit_logs_event_consistent
    """)
    op.execute(f"""
        ALTER TABLE app.audit_logs
            ADD CONSTRAINT ck_audit_logs_action_valid CHECK (action IN ({actions})),
            ADD CONSTRAINT ck_audit_logs_event_consistent
                CHECK (COALESCE({_ACTOR_CHECK} AND ({_PRIOR_EVENTS} {dataset_event}), false))
    """)


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    _replace_audit_checks(allow_preview=True)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("LOCK TABLE app.audit_logs IN ACCESS EXCLUSIVE MODE NOWAIT")
    # The owner must see audit events from every tenant while holding the lock.
    op.execute("ALTER TABLE app.audit_logs NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM app.audit_logs WHERE action = 'dataset.preview') THEN
                RAISE EXCEPTION USING ERRCODE = '55000',
                    MESSAGE = 'Cannot downgrade dataset preview audit history';
            END IF;
        END $$;
    """)
    _replace_audit_checks(allow_preview=False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
