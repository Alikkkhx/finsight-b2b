**API workspace**

Текущий шаг 1.7: private auth/http с login/csrf/refresh/logout/me, реальной проверкой пароля, HttpOnly cookies, signed CSRF/exact Origin и durable rate budgets. Revision 0006; [инструкция](../../docs/auth-http.md), [приёмка](../../docs/validation/step-1.7.md). OpenAPI/client обновлены, dependency locks прежние. Public login UI и routing отсутствуют; ниже сохранена история foundation.

В 1.5 добавлены auth/bootstrap и python -m app.bootstrap: новая организация/первый admin, скрытый TTY пароль, атомарный audit, conflict без overwrite. Opt-in operators profile использует migrator credential отдельно от runtime; schema head остаётся 0004, зависимости/OpenAPI прежние. [Инструкция](../../docs/bootstrap.md), [приёмка](../../docs/validation/step-1.5.md). Проверки: check:bootstrap offline, check:db/stack.py check на настоящем PostgreSQL и отдельный Linux PTY suite.

В 1.4 добавлены auth/access/revision 0004: bank roles, branch/extra grants, coherent current authorization и audited versioned replace/deactivate с last-admin guard. [Access](../../docs/access.md), [приёмка](../../docs/validation/step-1.4.md). check:access — offline, check:db/container suite — реальные PostgreSQL invariants/races. Публичных adapters и login нет; OpenAPI прежний.

В 1.3 добавлены audit_logs/revision 0003, строгие payloads и внутренний writer: success атомарен с caller transaction, denial коммитится отдельно. Runtime append-only и tenant RLS проверяются настоящим PostgreSQL. [Audit](../../docs/audit.md), [приёмка 1.3](../../docs/validation/step-1.3.md). pnpm check:audit — offline; check:db/container suite — DB. Публичных audit/identity producers и reader нет, OpenAPI не менялся.

В 1.2 добавлены users/revision 0002, bounded Argon2id/email primitives и безопасная проекция. [Identity](../../docs/identity.md), [приёмка 1.2](../../docs/validation/step-1.2.md). `pnpm check:accounts` — offline, `pnpm check:db` / container suite — real PostgreSQL. Login/сессии/публичные операции создания пользователей ещё не реализованы; OpenAPI не менялся.

В 1.1 добавлены SQLAlchemy models organizations/branches, revision 0001 и tenant transaction/RLS. Реальные DB проверки: [identity](../../docs/identity.md), [step-1.1](../../docs/validation/step-1.1.md). Публичные organization/branch/auth endpoints пока отсутствуют; текущий OpenAPI не меняется.

В 0.7 добавлен общий app/workers с Linux Celery runtime; код/API зависимости и uv.lock общие. Запуск очереди и checks profile: [queue](../../docs/queue.md), результаты: [step-0.7](../../docs/validation/step-0.7.md). Банковские async endpoints/jobs ещё не реализованы; нынешние HTTP health contracts не менялись.

Участник корневого uv workspace с общими `uv.lock` и `.venv`. В 0.4 реализован FastAPI factory/lifespan с live/ready, проверяемой конфигурацией и безопасными ошибками/logs. Запуск из корня: `pnpm dev:api`; HTTP contracts и проверки: [runtime](../../docs/api/runtime.md), [step-0.4](../../docs/validation/step-0.4.md). Подключение PostgreSQL/Alembic: [database](../../docs/database.md). Исходники импортируются из apps/api; package=false сохранён до упаковки устанавливаемого приложения. Worker позднее использует этот же backend-код. Следующий шаг определяется [PLAN](../../docs/PLAN.md) и разрешением владельца.

В 0.5 добавлен offline exporter: `uv run --locked --directory apps/api python -m app.export_openapi`. Он не запускает lifespan и не читает runtime credentials; `pnpm contracts:generate` использует его для JSON/TypeScript, `pnpm contracts:check` проверяет drift без записи. Инструкции: [contracts](../../docs/api/contracts.md), результаты: [step-0.5](../../docs/validation/step-0.5.md).

Storage 0.8: [private S3 adapter](../../docs/storage.md), offline/live suites и local diagnostics; пользовательские upload/download endpoints ещё не реализованы.

В 1.6 добавлен auth/sessions/revision 0005: внутренний create/rotate/revoke и authenticated_transaction, PyJWT 2.15.1, retained refresh hashes и session audit. [Инструкция](../../docs/sessions.md), [приёмка](../../docs/validation/step-1.6.md). HTTP identity routes/OpenAPI не меняются; pnpm check:sessions — offline, check:db/stack — настоящий PostgreSQL.
