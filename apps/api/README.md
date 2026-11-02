**API workspace**

Участник корневого uv workspace с общими `uv.lock` и `.venv`. В 0.3 подготовлены database connections/metadata, Alembic harness и real PostgreSQL tests; результаты и готовность отражаются в [журнале](../../docs/validation/step-0.3.md). `app/db` импортируется из исходников, package=false сохранён до настройки устанавливаемого приложения. FastAPI shell относится к 0.4; worker позднее использует этот же backend-код. Команды: [database](../../docs/database.md). Порядок: [PLAN](../../docs/PLAN.md).
