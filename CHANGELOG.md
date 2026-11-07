**История изменений**

**07.11.2026 — шаг 1.8, вход через сайт**

- Добавлены форма входа, рабочее пространство с текущей ролью и организацией, обновление сессии и выход с синхронизацией вкладок.
- Auth-edge принимает loopback запросы и передаёт только согласованные auth пути в FastAPI. Лимиты используют TCP peer, полученный через проверенную границу Docker.
- Приёмка использует реальный вход с синтетической учётной записью и проверяет refresh, отзыв и отказ API. [Приёмка 1.8](docs/validation/step-1.8.md).

**05.11.2026 — продуктовый контекст перед следующим шагом**

- Изучен материал владельца о Kompra и развитии FinSight; [сохранены выводы](docs/KOMPRA_PRODUCT_CONTEXT.md), первичные источники, ограничения сравнения и три гипотезы преимущества.
- Уточнены долгосрочная B2B-аудитория, будущая передача продукта и ценовая гипотеза 5–6 млн ₸; первый банковский демо-контракт и пошаговый порядок сохраняются. Следующий шаг приложения не начат.

**05.11.2026 — шаг 1.7, backend HTTP-аутентификация**

- Добавлены private cookie login/csrf/refresh/logout/me, atomic Argon2id/session/audit, signed session-bound CSRF/exact Origin и strict bounded transport.
- Revision 0006: private routing projection/durable HMAC rate budgets с узкими functions; прежние applied migrations/identity/session/audit сохранены.
- Offline/real PostgreSQL/actual HTTP/browser acceptance, contracts и [ADR-0022](docs/decisions/0022-http-authentication.md), [инструкция](docs/auth-http.md), [приёмка](docs/validation/step-1.7.md). Public routing/форма и следующий шаг не вводятся.

**05.11.2026 — шаг 1.6, внутренний session lifecycle**

- Добавлены revision 0005/auth_sessions/refresh_tokens, FORCE RLS/composite FK, narrow grants и session audit catalog. Старые revisions/data не изменены.
- Добавлены strict PyJWT 2.15.1/HS256 access, single-use hash-only refresh, absolute seven-day family, atomic reuse/revoke и fresh authorization context.
- Private signing key/init/mounts, offline/real DB security tests, [ADR-0021](docs/decisions/0021-session-lifecycle.md), [сессии](docs/sessions.md), [приёмка](docs/validation/step-1.6.md). HTTP login/cookies/CSRF/UI остаются следующими шагами.

**05.11.2026 — шаг 1.5, operator bootstrap**

- Добавлены внутренний bootstrap service и интерактивный CLI для новой организации/первого Organization Admin: hidden TTY input, Argon2id и атомарный user.create/system audit.
- Повторы/concurrency завершаются conflict без overwrite; runtime credentials/grants прежние, operators profile получает только migrator secret/database network. Новых dependencies/миграций нет, head=0004.
- Добавлены offline/реальные PostgreSQL/PTY проверки, [ADR-0020](docs/decisions/0020-operator-bootstrap.md), [инструкция](docs/bootstrap.md), [приёмка](docs/validation/step-1.5.md). Login/сессии/UI и следующий шаг не вводятся.

**05.11.2026 — шаг 1.4, внутренний bank access foundation**

- Добавлены tenant roles/grants/revision 0004, fixed bank catalog без platform role, строгие assignment commands и независимая permission/scope policy.
- Добавлены coherent current reader и versioned audited replace/deactivate: default deny, stale conflict, last-active-admin/read-write concurrency и безопасные ошибки.
- Реальные PostgreSQL проверки, [ADR-0019](docs/decisions/0019-bank-access-control.md), [access](docs/access.md), [приёмка](docs/validation/step-1.4.md). Login/bootstrap/HTTP/UI и следующая фаза не вводились.

**05.11.2026 — шаг 1.3, tenant audit foundation**

- Добавлены audit_logs/revision 0003, tenant-safe actor/branch references, ENABLE/FORCE RLS, append-only runtime и server-generated UUID/time.
- Добавлены строгий allowlisted payload и внутренние writers: atomic success, independent denial; fixed errors без raw inputs. Новых зависимостей нет.
- Реальные PostgreSQL проверки прав/изоляции/rollback/lock/pool, offline contracts, документация и [ADR-0018](docs/decisions/0018-tenant-audit-trail.md). Результаты: [step-1.3](docs/validation/step-1.3.md). Login/producers/reader и следующий шаг не вводились.
- Первый CI выявил CVE-2026-109518 в Debian apt/libapt базовых images: добавлены точные security upgrades 2.6.2/3.0.4 через HTTPS, derived Redis image и повторная приёмка. Server/app versions и данные сохранены; image gate не ослаблен. Обоснование: [ADR-0015](docs/decisions/0015-compose-ci-readiness.md).

**04.11.2026 — шаг 1.2, учётные записи сотрудников**

- Добавлены users/revision 0002, organization FK/composite identity, canonical email uniqueness, status/version/defaults, ENABLE/FORCE RLS и узкие grants.
- Добавлены bounded Argon2id primitives с реальной криптографией, offline email normalization и safe UserSummary без credential. Две прямые зависимости закреплены вместе с uv.lock.
- Расширены offline и real PostgreSQL checks, документация и [ADR-0017](docs/decisions/0017-user-accounts-passwords.md); результаты: [step-1.2](docs/validation/step-1.2.md). Login/RBAC и следующий шаг не вводились.

**04.11.2026 — шаг 1.1, организации/филиалы и tenant RLS**

- Добавлены SQLAlchemy-модели и migration 0001 для organizations/branches с constraints, tenant-safe references, ENABLE/FORCE RLS и узкими DB grants.
- Добавлен transaction-local tenant helper и реальные PostgreSQL tests прямого чтения/записи, missing/spoofed context, owner FORCE и pool reuse; обновлены head/drift/health checks и команда check:db.
- Fresh-start проверка выявила несовпадение CRLF password parsing в init SQL; bootstrap теперь нормализует окончания строк без перезаписи существующих credentials/roles.
- [Identity](docs/identity.md), [ADR-0016](docs/decisions/0016-tenant-directory-schema.md), [проверки и ограничения](docs/validation/step-1.1.md). Auth/RBAC и следующий шаг не начаты.

**04.11.2026 — продуктовые приоритеты и подготовка пилота**

- Добавлен [разбор предложений владельца](docs/PRODUCT_STRATEGY.md): конкурентные пересечения с первичными источниками, фокус на двух deterministic сценариях и качестве данных, будущие pilot gates, расширения и методика измерения ROI.
- Синхронизированы README/PLAN/ТЗ/трассировка без изменения объёма демо, финансовых oracle или архитектуры. Исправлены устаревшие строки README про отсутствие frontend и DB-only readiness, уточнён статус фаз.
- Это изменение документации; бизнес-код и Phase 1 не начаты. Проверки: [продуктовое уточнение](docs/validation/product-review-2026-11-04.md).

**04.11.2026 — шаг 0.9, общий Compose/CI**

- Добавлены API/web/migrate/полный checks profile, тройной readiness и четыре независимых UI states; private roles/mounts/сети сохранены.
- Добавлены local/WSL startup scripts, реальные HTTP/browser outage/recovery, pinned read-only GitHub Actions и dependency/image audits.
- Исправлены PG startup race/CRLF и WSL web port forwarding; обновлён SeaweedFS, пересобран gosu, удалены неиспользуемые pip/npm из runtime images. Полные findings и остаточные ограничения сохранены в отчёте.
- [Run](docs/run.md), [ADR-0015](docs/decisions/0015-compose-ci-readiness.md), [фактическая приёмка](docs/validation/step-0.9.md). Phase 1 не начата.

**02.11.2026 — шаг 0.8, private S3 foundation**

- Добавлены private SeaweedFS/HAProxy storage node и file credentials, S3 adapter с typed keys, bounded staging, SHA-256 и conditional Put; служебные ports остаются на loopback.
- Добавлены offline/live проверки операций, anonymous/admin/foreign-bucket denial, integrity/limits, persistence/outage; обновлены общий backend lockfile и документация.
- Инструкции: [storage](docs/storage.md), решение: [ADR-0014](docs/decisions/0014-private-object-storage.md), фактический статус: [step-0.8](docs/validation/step-0.8.md). Следующий 0.9 не начат.

**02.11.2026 — шаг 0.7, Redis/Celery foundation**

- Добавлены private Redis ACL/AOF и shared Linux backend worker, JSON-only single probe, bounded execution/result lifecycle, nonroot runtime и file CredentialProvider без паролей в URL.
- Добавлены queue unit/live tests, opt-in Linux checks image/profile, реальные failure/reconnect проверки и безопасная диагностика; business jobs/outbox пока не реализованы.
- Инструкции: [queue](docs/queue.md), решение: [ADR-0013](docs/decisions/0013-system-queue.md), статус проверок: [step-0.7](docs/validation/step-0.7.md). Следующий 0.8 не начат.

**02.11.2026 — шаг 0.6, Next.js shell**

- Создан web shell с App Router, server-side health requests через generated contracts, ручным refresh и безопасными состояниями загрузки/ошибок.
- Добавлены loopback/server-only configuration, no-store/timeout/redirect policy, runtime guards, локальные кириллические шрифты, Tailwind/CSS tokens и доступные controls.
- Настроены strict types/lint/unit/build и Playwright/axe browser checks; точные версии и lockfile, [web instructions](docs/web.md), [ADR-0012](docs/decisions/0012-web-shell.md) и [журнал 0.6](docs/validation/step-0.6.md). Шаг 0.7 не начат.

**02.11.2026 — шаг 0.5, OpenAPI → TypeScript**

- Добавлены canonical offline OpenAPI exporter, generated schema/types и typed fetch client существующих health endpoints; уточнена schema metadata обязательных полей и headers.
- Настроены read-only drift check, strict build/consumer tests, real API smoke и точные generator/runtime зависимости с version-scoped security/packaging fixes.
- Инструкции: [contracts](docs/api/contracts.md), решение: [ADR-0011](docs/decisions/0011-generated-api-contracts.md), проверки: [step-0.5](docs/validation/step-0.5.md). Next.js shell 0.6 не начат.

**02.11.2026 — шаг 0.4, FastAPI foundation**

- Реализованы factory/lifespan, typed settings, live/ready с runtime PostgreSQL query, safe errors и JSON logs с server request_id.
- Закреплены версии API и поддерживаемого TestClient transport; добавлены tests и локальная команда dev:api.
- Запуск/contracts: [runtime](docs/api/runtime.md). Проверки и ограничения: [step-0.4](docs/validation/step-0.4.md). TS client pipeline 0.5 не начат.

**02.11.2026 — шаг 0.3, database foundation**

- Подготовлены PostgreSQL 18.6 с image digest, private Compose и opt-in loopback override, отдельные runtime/migration roles и локальные credential files.
- Добавлены SQLAlchemy/psycopg, пустой Alembic harness, реальный PostgreSQL test suite и [database instructions](docs/database.md).
- Состояние обязательных проверок и ограничения: [step-0.3](docs/validation/step-0.3.md). FastAPI и следующий шаг не запускаются автоматически.

**01.11.2026 — шаг 0.2, workspaces и зависимости**

- Добавлены минимальные pnpm/uv workspaces, runtime pins и lockfiles; приложения и инфраструктурные сервисы остаются следующими шагами.
- Настроены exact versions, strict tooling checks, Git/editor conventions и исключения локальных данных.
- Добавлены [development](docs/development.md), ADR-0008 и [отчёт проверок 0.2](docs/validation/step-0.2.md); текущие статусы README/AGENTS/плана синхронизированы.

**01.11.2026 — шаг 0.1, документальная основа**

- Объединены ТЗ v1.1 и актуальные требования README в `docs/TECHNICAL_SPEC.md` v1.2: оба расследовательских сценария, customer/payment sources, scope/detail permissions, API и приёмка.
- Созданы AGENTS, архитектурный обзор, семь ADR и план небольших шагов. Реализация 0.2 не начинается автоматически.
- Добавлены 30 прослеживаемых требований, независимые numeric oracles и read-only проверка документов. Итоговые результаты приведены в [журнале шага](docs/validation/step-0.1.md).
- README синхронизирован с фактическим составом документации. Приложения, зависимости, Docker и CI этим шагом не создаются.
