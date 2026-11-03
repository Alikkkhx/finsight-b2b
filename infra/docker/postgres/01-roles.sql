\set ON_ERROR_STOP on
\set QUIET on
\getenv db_name POSTGRES_DB
-- Normalize Windows line endings exactly as the application/healthcheck do.
-- This only affects first initialization; existing role passwords are untouched.
\set migrator_password `tr -d '\r\n' < /run/secrets/migrator_password`
\set runtime_password `tr -d '\r\n' < /run/secrets/runtime_password`

CREATE ROLE finsight_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD :'migrator_password';
CREATE ROLE finsight_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD :'runtime_password';

REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
GRANT CONNECT ON DATABASE :"db_name" TO finsight_migrator, finsight_runtime;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

CREATE SCHEMA app AUTHORIZATION finsight_migrator;
CREATE SCHEMA migration AUTHORIZATION finsight_migrator;
GRANT USAGE ON SCHEMA app TO finsight_runtime;

ALTER DEFAULT PRIVILEGES FOR ROLE finsight_migrator IN SCHEMA app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO finsight_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE finsight_migrator IN SCHEMA app
    GRANT USAGE, SELECT ON SEQUENCES TO finsight_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE finsight_migrator
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

ALTER ROLE finsight_runtime SET search_path = pg_catalog, app;
ALTER ROLE finsight_migrator SET search_path = pg_catalog, app;
ALTER ROLE finsight_runtime SET timezone = 'UTC';
ALTER ROLE finsight_migrator SET timezone = 'UTC';
ALTER ROLE finsight_runtime SET statement_timeout = '30s';
ALTER ROLE finsight_runtime SET idle_in_transaction_session_timeout = '30s';
ALTER ROLE finsight_migrator SET lock_timeout = '5s';
