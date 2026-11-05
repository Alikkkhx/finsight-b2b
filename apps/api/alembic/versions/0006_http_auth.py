"""Private authentication routing and durable admission budgets; frozen policy."""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE app.auth_routes (
            organization_id uuid NOT NULL,
            slug varchar(63) NOT NULL,
            CONSTRAINT pk_auth_routes PRIMARY KEY(organization_id),
            CONSTRAINT uq_auth_routes_slug UNIQUE(slug),
            CONSTRAINT ck_auth_routes_slug_valid CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
            CONSTRAINT fk_auth_routes_organization_id_organizations
                FOREIGN KEY(organization_id) REFERENCES app.organizations(id) ON DELETE CASCADE
        )
    """)
    op.execute("REVOKE ALL ON app.auth_routes FROM finsight_runtime, PUBLIC")
    # Only the owner bypasses its own policy within this locked DDL transaction.
    # ENABLE stays in force for runtime, and FORCE is restored before commit.
    op.execute("ALTER TABLE app.organizations NO FORCE ROW LEVEL SECURITY")
    op.execute(
        "INSERT INTO app.auth_routes(organization_id,slug) SELECT id,slug FROM app.organizations"
    )
    op.execute("ALTER TABLE app.organizations FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE FUNCTION app.sync_auth_route() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        BEGIN
            INSERT INTO app.auth_routes(organization_id,slug) VALUES(NEW.id,NEW.slug)
            ON CONFLICT(organization_id) DO UPDATE SET slug=EXCLUDED.slug;
            RETURN NEW;
        END $$;
        REVOKE ALL ON FUNCTION app.sync_auth_route() FROM PUBLIC;
        CREATE TRIGGER sync_auth_route AFTER INSERT OR UPDATE OF slug ON app.organizations
            FOR EACH ROW EXECUTE FUNCTION app.sync_auth_route();
    """)
    op.execute("""
        CREATE FUNCTION app.resolve_auth_organization(candidate text) RETURNS uuid
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
            SELECT organization_id FROM app.auth_routes
            WHERE slug=candidate AND length(candidate) BETWEEN 1 AND 63
                AND candidate ~ '^[a-z0-9]+(-[a-z0-9]+)*$'
        $$;
        REVOKE ALL ON FUNCTION app.resolve_auth_organization(text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app.resolve_auth_organization(text) TO finsight_runtime;
    """)
    op.execute("""
        CREATE TABLE app.auth_rate_limits (
            kind varchar(32) NOT NULL,
            key_digest varchar(64) NOT NULL,
            attempts integer NOT NULL,
            expires_at timestamptz NOT NULL,
            CONSTRAINT pk_auth_rate_limits PRIMARY KEY(kind,key_digest),
            CONSTRAINT ck_auth_rate_limits_kind_valid CHECK(kind IN
                ('csrf_ip','login_ip','login_account','refresh_ip','logout_ip','me_ip')),
            CONSTRAINT ck_auth_rate_limits_digest_valid CHECK(key_digest ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_auth_rate_limits_attempts_bounded CHECK(attempts BETWEEN 1 AND 121)
        );
        CREATE INDEX ix_auth_rate_limits_expiry ON app.auth_rate_limits(expires_at);
        REVOKE ALL ON app.auth_rate_limits FROM finsight_runtime, PUBLIC;
    """)
    op.execute("""
        CREATE FUNCTION app.consume_auth_limit(bucket_kind text, digest text)
        RETURNS TABLE(allowed boolean,retry_after integer)
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $$
        DECLARE
            quota integer;
            period_seconds integer;
            budget_time timestamptz := clock_timestamp();
            used integer;
            deadline timestamptz;
        BEGIN
            IF digest IS NULL OR digest !~ '^[0-9a-f]{64}$' THEN
                RAISE EXCEPTION USING ERRCODE='22023', MESSAGE='Invalid auth budget';
            END IF;
            CASE bucket_kind
                WHEN 'login_ip' THEN quota:=30; period_seconds:=900;
                WHEN 'login_account' THEN quota:=10; period_seconds:=900;
                WHEN 'csrf_ip' THEN quota:=60; period_seconds:=60;
                WHEN 'refresh_ip' THEN quota:=60; period_seconds:=60;
                WHEN 'logout_ip' THEN quota:=60; period_seconds:=60;
                WHEN 'me_ip' THEN quota:=120; period_seconds:=60;
                ELSE RAISE EXCEPTION USING ERRCODE='22023', MESSAGE='Invalid auth budget';
            END CASE;
            INSERT INTO app.auth_rate_limits AS existing(kind,key_digest,attempts,expires_at)
                VALUES(bucket_kind,digest,1,budget_time+make_interval(secs=>period_seconds))
            ON CONFLICT(kind,key_digest) DO UPDATE SET
                attempts=CASE WHEN existing.expires_at<=budget_time THEN 1
                    ELSE LEAST(existing.attempts+1,quota+1) END,
                expires_at=CASE WHEN existing.expires_at<=budget_time
                    THEN budget_time+make_interval(secs=>period_seconds)
                    ELSE existing.expires_at END
            RETURNING attempts,expires_at INTO used,deadline;
            WITH stale AS (
                SELECT kind,key_digest FROM app.auth_rate_limits
                WHERE expires_at<=budget_time ORDER BY expires_at LIMIT 100 FOR UPDATE SKIP LOCKED
            )
            DELETE FROM app.auth_rate_limits AS target USING stale
                WHERE target.kind=stale.kind AND target.key_digest=stale.key_digest;
            RETURN QUERY SELECT used<=quota,
                GREATEST(1,ceil(extract(epoch FROM deadline-budget_time))::integer);
        END $$;
        REVOKE ALL ON FUNCTION app.consume_auth_limit(text,text) FROM PUBLIC;
        GRANT EXECUTE ON FUNCTION app.consume_auth_limit(text,text) TO finsight_runtime;
    """)


def downgrade():
    op.execute("DROP FUNCTION app.consume_auth_limit(text,text)")
    op.drop_table("auth_rate_limits", schema="app")
    op.execute("DROP TRIGGER sync_auth_route ON app.organizations")
    op.execute("DROP FUNCTION app.sync_auth_route()")
    op.execute("DROP FUNCTION app.resolve_auth_organization(text)")
    op.drop_table("auth_routes", schema="app")
