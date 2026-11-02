"""Online-only migration harness; credentials never pass through ConfigParser."""

from alembic import context
from app.db.connection import database_engine
from app.db.metadata import metadata
from sqlalchemy import text

if context.is_offline_mode():
    raise RuntimeError("Offline migration SQL is not supported by this initial harness")

engine = database_engine("migrator")
try:
    with engine.connect() as connection:
        role = connection.execute(
            text(
                "SELECT current_user, rolsuper, rolbypassrls "
                "FROM pg_roles WHERE rolname=current_user"
            )
        ).one()
        if role != ("finsight_migrator", False, False):
            raise RuntimeError("Alembic requires the unprivileged finsight_migrator role")
        connection.commit()
        context.configure(
            connection=connection,
            target_metadata=metadata,
            version_table_schema="migration",
            include_schemas=True,
            include_name=lambda name, kind, parent: kind != "schema" or name == "app",
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
