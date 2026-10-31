**API workspace**

Участник корневого uv workspace с общими `uv.lock` и `.venv`. Проект пока не устанавливается как Python-пакет: нет исходного приложения или build backend. PostgreSQL/Alembic добавляются в шаге 0.3, FastAPI shell — в 0.4. Worker позднее использует этот же backend-код. Порядок: [PLAN](../../docs/PLAN.md).
