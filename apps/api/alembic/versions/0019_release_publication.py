"""Publish validated releases atomically and preserve immutable history."""

from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

_PRIOR_ACTIONS = (
    "action IN ('user.create','user.update','access.check','session.create'"
    ",'session.refresh','session.revoke','session.reuse','dataset.upload','"
    "dataset.preview','dataset.map','job.queue','dataset.validate','dataset"
    ".import','release.create','release.validate','release.control')"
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
        OR action = 'release.validate' AND outcome = 'succeeded'
            AND resource_type = 'release_check' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'release.control' AND outcome = 'succeeded'
            AND resource_type = 'coverage_control' AND actor_kind = 'system'
            AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb
        OR action = 'job.queue' AND outcome = 'succeeded'
            AND resource_type = 'job' AND actor_kind = 'user' AND branch_id IS NOT NULL
            AND metadata = '{"changed_fields":[]}'::jsonb), false)"""


def _audit(allow_publish):
    actions, events = _PRIOR_ACTIONS, _PRIOR_EVENTS
    if allow_publish:
        actions = actions.replace("'release.create'", "'release.create','release.publish'")
        events = events.replace(
            "action = 'release.create'", "action IN ('release.create','release.publish')"
        )
    op.execute(
        "ALTER TABLE app.audit_logs DROP CONSTRAINT ck_audit_logs_action_valid,"
        " DROP CONSTRAINT ck_audit_logs_event_consistent"
    )
    op.execute(
        f"ALTER TABLE app.audit_logs ADD CONSTRAINT ck_audit_logs_action_valid CHECK ({actions}), "
        f"ADD CONSTRAINT ck_audit_logs_event_consistent CHECK ({events})"
    )


def upgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute("SET LOCAL statement_timeout = '30s'")
    op.execute("""
        CREATE TABLE app.release_publications (
            organization_id uuid NOT NULL,
            release_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            parent_release_id uuid,
            published_by uuid NOT NULL,
            manifest_hash varchar(64) NOT NULL,
            idempotency_key_hash varchar(64) NOT NULL,
            request_hash varchar(64) NOT NULL,
            published_at timestamptz NOT NULL DEFAULT clock_timestamp(),
            CONSTRAINT pk_release_publications PRIMARY KEY (organization_id,release_id),
            CONSTRAINT uq_release_publications_scope UNIQUE (organization_id,branch_id,release_id),
            CONSTRAINT uq_release_publications_request UNIQUE
                (organization_id,published_by,idempotency_key_hash),
            CONSTRAINT fk_release_publications_release FOREIGN KEY
                (organization_id,branch_id,release_id)
                REFERENCES app.data_releases (organization_id,branch_id,id),
            CONSTRAINT fk_release_publications_validation FOREIGN KEY (organization_id,release_id)
                REFERENCES app.release_validations (organization_id,release_id),
            CONSTRAINT fk_release_publications_parent FOREIGN KEY
                (organization_id,branch_id,parent_release_id)
                REFERENCES app.release_publications (organization_id,branch_id,release_id),
            CONSTRAINT fk_release_publications_actor FOREIGN KEY (organization_id,published_by)
                REFERENCES app.users (organization_id,id),
            CONSTRAINT ck_release_publications_parent_valid CHECK (parent_release_id IS NULL OR
                parent_release_id <> release_id),
            CONSTRAINT ck_release_publications_hashes_valid CHECK (
                manifest_hash ~ '^[0-9a-f]{64}$' AND idempotency_key_hash ~ '^[0-9a-f]{64}$'
                    AND request_hash ~ '^[0-9a-f]{64}$')
        )
    """)
    op.execute("""
        CREATE TABLE app.branch_release_heads (
            organization_id uuid NOT NULL,
            branch_id uuid NOT NULL,
            release_id uuid NOT NULL,
            CONSTRAINT pk_branch_release_heads PRIMARY KEY (organization_id,branch_id),
            CONSTRAINT fk_branch_release_heads_publication FOREIGN KEY
                (organization_id,branch_id,release_id)
                REFERENCES app.release_publications (organization_id,branch_id,release_id)
        )
    """)
    predicate = "organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid"
    for table in ("release_publications", "branch_release_heads"):
        op.execute(f"ALTER TABLE app.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE app.{table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON app.{table} USING ({predicate}) "
            f"WITH CHECK ({predicate})"
        )
        op.execute(f"REVOKE ALL ON app.{table} FROM PUBLIC, finsight_runtime")
        op.execute(f"GRANT SELECT ON app.{table} TO finsight_runtime")
    op.execute("""
        GRANT INSERT (organization_id,release_id,branch_id,parent_release_id,published_by,
                      manifest_hash,idempotency_key_hash,request_hash)
        ON app.release_publications TO finsight_runtime
    """)
    op.execute(
        "GRANT INSERT (organization_id,branch_id,release_id), UPDATE (release_i"
        "d) ON app.branch_release_heads TO finsight_runtime"
    )
    op.execute("""
        CREATE FUNCTION app.check_release_publication() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM app.release_validations v
                JOIN app.branches b ON b.organization_id=v.organization_id AND b.id=v.branch_id
                WHERE v.organization_id=NEW.organization_id AND v.release_id=NEW.release_id
                AND v.branch_id=NEW.branch_id AND v.error_count=0 AND v.control_id IS NOT NULL
                AND v.rules_version=1 AND v.input_checksum=NEW.manifest_hash AND b.status='active'
            ) THEN
                RAISE EXCEPTION USING ERRCODE='23514',
                    MESSAGE='Publication requires an accepted scoped validation';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute("""
        CREATE FUNCTION app.check_branch_release_head() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE parent uuid;
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF NEW.organization_id IS DISTINCT FROM OLD.organization_id OR NEW.branch_id IS
                    DISTINCT FROM OLD.branch_id THEN
                    RAISE EXCEPTION USING ERRCODE='23514', MESSAGE='Head scope is immutable';
                END IF;
            END IF;
            SELECT p.parent_release_id INTO parent FROM app.release_publications p
                WHERE p.organization_id=NEW.organization_id AND p.branch_id=NEW.branch_id AND
                    p.release_id=NEW.release_id;
            IF NOT FOUND OR (TG_OP='INSERT' AND parent IS NOT NULL)
                OR (TG_OP='UPDATE' AND (parent IS DISTINCT FROM OLD.release_id OR
                    NEW.release_id=OLD.release_id)) THEN
                RAISE EXCEPTION USING ERRCODE='23514',
                    MESSAGE='Head must follow the publication parent';
            END IF;
            RETURN NEW;
        END $$
    """)
    op.execute(
        "REVOKE ALL ON FUNCTION app.check_release_publication(), app.check_bran"
        "ch_release_head() FROM PUBLIC, finsight_runtime"
    )
    op.execute(
        "CREATE TRIGGER release_publication_gate BEFORE INSERT ON app.release_p"
        "ublications FOR EACH ROW EXECUTE FUNCTION app.check_release_publicatio"
        "n()"
    )
    op.execute(
        "CREATE TRIGGER branch_release_head_gate BEFORE INSERT OR UPDATE ON app"
        ".branch_release_heads FOR EACH ROW EXECUTE FUNCTION app.check_branch_r"
        "elease_head()"
    )
    _audit(True)


def downgrade():
    op.execute("SET LOCAL lock_timeout = '5s'")
    op.execute(
        "LOCK TABLE app.branch_release_heads, app.release_publications, app.aud"
        "it_logs IN ACCESS EXCLUSIVE MODE NOWAIT"
    )
    for table in ("branch_release_heads", "release_publications", "audit_logs"):
        op.execute(f"ALTER TABLE app.{table} NO FORCE ROW LEVEL SECURITY")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM app.release_publications) OR EXISTS (SELECT 1 FROM
                app.branch_release_heads)
                OR EXISTS (SELECT 1 FROM app.audit_logs WHERE action='release.publish') THEN
                RAISE EXCEPTION USING ERRCODE='55000',
                    MESSAGE='Cannot downgrade persisted publication history';
            END IF;
        END $$
    """)
    _audit(False)
    op.execute("ALTER TABLE app.audit_logs FORCE ROW LEVEL SECURITY")
    op.drop_table("branch_release_heads", schema="app")
    op.drop_table("release_publications", schema="app")
    op.execute("DROP FUNCTION app.check_branch_release_head(), app.check_release_publication()")
