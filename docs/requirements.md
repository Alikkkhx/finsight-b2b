**Трассировка требований FinSight AI v1.2**

Таблица описывает требования MVP и запланированные проверки полного domain поведения. Выполненные части foundation перечисляются отдельно ниже со ссылками на код/тесты; они не означают завершение всего требования. Наличие строки или oracle не означает готовую функцию. При реализации шаг добавляет фактический код/тест и запись validation, сохраняя ID требования.

В 0.2 добавлена основа FS-002/FS-022 (workspaces и закреплённые инструменты) и выполнен процесс FS-029. Фактические tooling checks: [step-0.2](validation/step-0.2.md); они не закрывают будущие проверки приложения в таблице.

В 0.3 проверены real PostgreSQL role boundaries и Alembic foundation (часть FS-002/FS-007), NUMERIC/Decimal round-trip (часть FS-003), выполнен процесс FS-029. Код/проверки: [database tests](../apps/api/tests/test_database.py), [step-0.3](validation/step-0.3.md). Tenant/branch RLS и остальные domain assertions таблицы всё ещё запланированы, их прохождение не заявляется.

В 0.4 проверены HTTP/config/error/OpenAPI foundation (часть FS-022), отсутствие private inputs в штатных JSON logs и отказ/восстановление readiness; выполнен FS-029 для своего шага. Код/проверки: [API tests](../apps/api/tests/test_api.py), [real DB/API test](../apps/api/tests/test_api_database.py), [step-0.4](validation/step-0.4.md). Auth/RLS, financial metrics, UI, provider tools и полный MVP ещё не реализованы.

В 0.5 добавлен generated OpenAPI/TypeScript pipeline (часть FS-022): [export tests](../apps/api/tests/test_openapi_export.py), [consumer type cases](../packages/contracts/tests/consumer.types.ts), [real HTTP smoke](../packages/contracts/tests/live-client.ts), read-only drift checks и [ADR-0011](decisions/0011-generated-api-contracts.md). Результаты и FS-029 своего шага: [step-0.5](validation/step-0.5.md). Business version/idempotency/decimal DTO и auth остаются будущими частями FS-022.

В 0.6 web adapter сохраняет одного владельца backend logic (часть FS-002), использует generated client и guards реального health (часть FS-022), добавляет loading/error/refresh/keyboard/responsive UI (начальная часть FS-023). Код/проверки: [reader](../apps/web/features/system-status/read-health.ts), [unit](../apps/web/tests/health.test.ts), [browser](../apps/web/tests/e2e/system.spec.ts), [ADR-0012](decisions/0012-web-shell.md), фактическая приёмка и FS-029: [step-0.6](validation/step-0.6.md). Business UX/permissions этим не закрыты.

В 0.7 проверяется транспортная часть FS-026 и общий backend runtime (FS-002): [factory](../apps/api/app/workers/application.py), [unit](../apps/api/tests/test_queue.py), [Linux live suite](../apps/api/tests/integration/redis_queue.py), [ADR-0013](decisions/0013-system-queue.md). Private credentials/logs относятся к части FS-025; процесс FS-029 отражён в [step-0.7](validation/step-0.7.md). Хранение заданий и доступ к статусу добавляет шаг 2.5.

В 0.8 реализована storage-часть FS-025 и общий backend adapter FS-002: [adapter](../apps/api/app/storage/adapter.py), [offline](../apps/api/tests/test_storage.py), [Linux S3 suite](../apps/api/tests/integration/s3_storage.py), [ADR-0014](decisions/0014-private-object-storage.md). Фактическая приёмка FS-029 — [step-0.8](validation/step-0.8.md). Tenant/branch ownership, upload parser, retention и report permissions остаются своими последующими фазами.

В 0.9 объединены runtime interfaces (FS-002), generated triple-readiness (часть FS-022), отдельные UI states (часть FS-023), private topology/secret mounts и audits (часть FS-025). [ADR-0015](decisions/0015-compose-ci-readiness.md), [HTTP suite](../apps/api/tests/integration/stack_http.py), [failure/browser driver](../scripts/verify_stack.py), [CI](../.github/workflows/ci.yml), [приёмка](validation/step-0.9.md). Business RBAC/tenant isolation, ingestion и финансовые расчёты остаются своими последующими фазами.

| ID | Требование / инвариант | Нормативный раздел | Решение | Будущая проверка |
|---|---|---|---|---|
| FS-001 | Два сценария: падение KPI и рост проблемных клиентов; synthetic-only демо | [§1](TECHNICAL_SPEC.md#section-1), [§23](TECHNICAL_SPEC.md#section-23) | [ADR-0001](decisions/0001-modular-monolith.md) | Два E2E без LLM из чистой базы |
| FS-002 | Один backend, явные module services, один владелец расчёта | [§3](TECHNICAL_SPEC.md#section-3) | [ADR-0001](decisions/0001-modular-monolith.md) | Review границ и согласованность HTTP/worker результатов |
| FS-003 | NUMERIC/Decimal, KZT, явные units/timezone/rounding | [§5](TECHNICAL_SPEC.md#section-5), [§8](TECHNICAL_SPEC.md#section-8) | [ADR-0002](decisions/0002-versioned-analytics-data.md) | Decimal round-trip и calendar boundaries |
| FS-004 | Versions/releases/runs воспроизводимы после исправления источника | [§5](TECHNICAL_SPEC.md#section-5), [§7](TECHNICAL_SPEC.md#section-7) | [ADR-0002](decisions/0002-versioned-analytics-data.md) | Новый release не меняет старый run/report |
| FS-005 | Customer key стабилен внутри tenant, один основной заёмщик/кредит | [§5](TECHNICAL_SPEC.md#section-5) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | Duplicate identity/overlapping links rejected |
| FS-006 | Single-org login, refresh/revoke/CSRF, distinct platform operator | [§6](TECHNICAL_SPEC.md#section-6) | [ADR-0003](decisions/0003-identity-and-data-access.md) | Refresh reuse/logout/Origin/role change |
| FS-007 | Tenant RLS fail-closed и tenant-safe FK | [§15](TECHNICAL_SPEC.md#section-15) | [ADR-0003](decisions/0003-identity-and-data-access.md) | Real PostgreSQL read/write/join/pool без context |
| FS-008 | Branch scope применяется до customer flags и aggregates | [§6](TECHNICAL_SPEC.md#section-6), [§9](TECHNICAL_SPEC.md#section-9) | [ADR-0003](decisions/0003-identity-and-data-access.md) | Скрытый loan не меняет доступный customer flag |
| FS-009 | Customer detail требует явного permission; Viewer-only/Platform Admin denied | [§6](TECHNICAL_SPEC.md#section-6), [§14](TECHNICAL_SPEC.md#section-14) | [ADR-0003](decisions/0003-identity-and-data-access.md) | Search/evidence/preview/export/report denial и revoke |
| FS-010 | Import целиком отклоняется при blocking errors, mapping versioned | [§7](TECHNICAL_SPEC.md#section-7) | [ADR-0002](decisions/0002-versioned-analytics-data.md) | Rollback, format/type/reference/currency failures |
| FS-011 | Release publish атомарен и защищён от stale parent | [§7](TECHNICAL_SPEC.md#section-7) | [ADR-0002](decisions/0002-versioned-analytics-data.md) | Concurrent publish 409, inactive staging |
| FS-012 | Calendar/cohort/stock и zero/missing разделены | [§8](TECHNICAL_SPEC.md#section-8), [§9](TECHNICAL_SPEC.md#section-9) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | 30d maturity, zero denominator, no future leakage |
| FS-013 | Sales baseline и оба bridge дают −28 млн без двойного сложения | [§10](TECHNICAL_SPEC.md#section-10), [§19](TECHNICAL_SPEC.md#section-19) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | Independent sales oracle и property tests |
| FS-014 | DPD thresholds ≥30/≥90, exact snapshots, principal definition | [§9](TECHNICAL_SPEC.md#section-9) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | 29/30/89/90, lifecycle и missing snapshots |
| FS-015 | Distinct customers; counts/rates/loans не смешиваются | [§9](TECHNICAL_SPEC.md#section-9) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | Multi-loan customer и overlapping segment totals |
| FS-016 | Endpoint bridge, first/recurrent/unknown, exits отдельно от cure | [§9](TECHNICAL_SPEC.md#section-9), [§19](TECHNICAL_SPEC.md#section-19) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | 40/400 → 55/500 и negative history cases |
| FS-017 | График/allocations versioned, source DPD не переписывается | [§5](TECHNICAL_SPEC.md#section-5), [§9](TECHNICAL_SPEC.md#section-9) | [ADR-0004](decisions/0004-customer-and-kpi-semantics.md) | Payment oracle, over-allocation/duplicate/unsupported events |
| FS-018 | Run immutable, scope frozen, partial не маскирует invalid main KPI | [§10](TECHNICAL_SPEC.md#section-10) | [ADR-0002](decisions/0002-versioned-analytics-data.md) | Main data absent → blocked; optional check → limitation |
| FS-019 | Evidence принадлежит run/scope и проверяет числа/период/единицу | [§10](TECHNICAL_SPEC.md#section-10), [§11](TECHNICAL_SPEC.md#section-11) | [ADR-0006](decisions/0006-constrained-ai.md) | Foreign/mismatched evidence rejected |
| FS-020 | Offline resolver обоих сценариев, clarification до job | [§11](TECHNICAL_SPEC.md#section-11), [§12](TECHNICAL_SPEC.md#section-12) | [ADR-0006](decisions/0006-constrained-ai.md) | No key, ambiguous period/criterion, no hidden default |
| FS-021 | AI typed tools/claims, injection isolation, budgets и fallback | [§11](TECHNICAL_SPEC.md#section-11) | [ADR-0006](decisions/0006-constrained-ai.md) | Forbidden tool, malformed output, timeout/cost cap |
| FS-022 | OpenAPI client, explicit versions, idempotency и safe errors | [§12](TECHNICAL_SPEC.md#section-12) | [ADR-0001](decisions/0001-modular-monolith.md) | Contract drift, same/different payload key, 202/status |
| FS-023 | UX показывает scope/quality/limitations и доказательства | [§13](TECHNICAL_SPEC.md#section-13) | [ADR-0001](decisions/0001-modular-monolith.md) | Keyboard/mobile/empty/error и visible evidence |
| FS-024 | PDF immutable, aggregate/customer_detail, текущая авторизация | [§14](TECHNICAL_SPEC.md#section-14) | [ADR-0007](decisions/0007-storage-reports-deployment.md) | Кириллица/числа/checksum, denied detail и revoked scope |
| FS-025 | Private S3, лимиты файлов, без секретов в logs/exports | [§15](TECHNICAL_SPEC.md#section-15) | [ADR-0007](decisions/0007-storage-reports-deployment.md) | Anonymous denial, ZIP/formula/size cases, redaction |
| FS-026 | Jobs/outbox/recovery и идемпотентный бизнес-эффект | [§16](TECHNICAL_SPEC.md#section-16) | [ADR-0005](decisions/0005-durable-background-jobs.md) | Crash/duplicate/retry/cancel race |
| FS-027 | Audit начинается с Phase 1, доступы и отказы протоколируются | [§16](TECHNICAL_SPEC.md#section-16) | [ADR-0003](decisions/0003-identity-and-data-access.md) | Audit отказа переживает rollback без raw data |
| FS-028 | NFR/backup измеряются, не объявляются готовыми заранее | [§17](TECHNICAL_SPEC.md#section-17) | [ADR-0007](decisions/0007-storage-reports-deployment.md) | Фиксированное окружение, load и restore drill |
| FS-029 | Один шаг, проверки/исправления/отчёт и остановка | [§20](TECHNICAL_SPEC.md#section-20), [AGENTS](../AGENTS.md) | [PLAN](PLAN.md) | Diff scope, validation log и отсутствие следующего шага |
| FS-030 | Материалы диплома воспроизводимы, pilot остаётся отдельной проверкой | [§21](TECHNICAL_SPEC.md#section-21), [§23](TECHNICAL_SPEC.md#section-23) | [PLAN](PLAN.md) | Фактические эксперименты/ограничения, без выдуманного внедрения |

Численная основа: [expected_acceptance.json](validation/expected_acceptance.json). Структурная/арифметическая проверка документов: [check_documents.py](validation/check_documents.py). Реальное исполнение функций, RLS, jobs и UI проверяется только после их реализации.

Продуктовое уточнение 04.11.2026: [PRODUCT_STRATEGY](PRODUCT_STRATEGY.md) связывает приоритеты владельца с существующими FS-001…030. Новых закрытых требований не заявлено. Air gap, локальная LLM, дополнительные portfolio/column policies, DWH, формальный review workflow, alerts, What-If, graph/ML, KZ и PPTX пока являются условиями будущего пилота либо кандидатами расширения. Они получают отдельные требования/ADR и проверки при согласовании соответствующего шага, без изменения нынешних oracle.

В 1.1 реализована часть FS-002/FS-007: модели organizations/branches, migration 0001, constraints/FK, ENABLE/FORCE RLS, узкие grants и transaction-local context. Код и границы: [identity](identity.md), [ADR-0016](decisions/0016-tenant-directory-schema.md). Прямые PostgreSQL проверки без application filters: [tenant tests](../apps/api/tests/test_tenant_database.py), head/drift/roles: [database tests](../apps/api/tests/test_database.py). Процесс FS-029 и фактические результаты: [step-1.1](validation/step-1.1.md). Это не закрывает FS-006/008/009/027: login, branch grants, customer permission и аудит пользовательских операций ещё не реализованы. Protected tenant lookup перед login также остаётся будущим контрактом.

В 1.2 реализуется account-часть FS-006/007: users с RLS/constraints, canonical email, bounded Argon2id и safe projection. [ADR-0017](decisions/0017-user-accounts-passwords.md), [offline tests](../apps/api/tests/test_accounts.py), [real PostgreSQL tests](../apps/api/tests/test_user_database.py), [step-1.2](validation/step-1.2.md). Email syntax не доказывает владение ящиком; status/version не подменяют сессии/RBAC. Полные FS-006/008/009/027 остаются будущими; процесс FS-029 требует commit/push и успешный CI отправленного HEAD.

В 1.3 реализована инфраструктурная часть FS-027 и расширены FS-002/007: tenant audit_logs/revision 0003, append-only runtime, allowlisted payload, atomic success и независимый denial commit. [ADR-0018](decisions/0018-tenant-audit-trail.md), [writer](../apps/api/app/modules/audit/service.py), [offline](../apps/api/tests/test_audit.py), [реальный PostgreSQL](../apps/api/tests/test_audit_database.py), [приёмка](validation/step-1.3.md). Login/управление ролями/банковские producers, reader/retention, неизвестные tenant/platform events и branch authorization ещё не закрыты. FS-029 своего шага требует commit/push и успешный CI отправленного HEAD.

Приёмка 1.3 также исправляет найденную CI часть FS-025: CVE-2026-109518 в apt/libapt базовых runtime images, точные security upgrades с HTTPS и повторный полный scan без ослабления gate. [Решение/источник](decisions/0015-compose-ci-readiness.md), [scan](../scripts/scan_images.py), [фактический отчёт](validation/step-1.3.md). Это не объявляет банковскую production/air-gap готовность или отсутствие всех CVE.

В 1.4 расширены FS-006/007/008/009/027: роли, branch/extra grants, tenant-safe schema/RLS, coherent current scope, audited mutation/version/revoke и last-active-admin concurrency. [ADR-0019](decisions/0019-bank-access-control.md), [service](../apps/api/app/modules/auth/access/service.py), [offline matrix](../apps/api/tests/test_access.py), [PostgreSQL](../apps/api/tests/test_access_database.py), [приёмка/FS-029](validation/step-1.4.md). Это не закрывает login/sessions/CSRF, реальные customer/financial SQL predicates и публичные readers/downloads; vocabulary не является реализацией capability.

В 1.5 расширена provisioning-часть FS-006/007/009/027: operator-only новый tenant/admin, Argon2id, runtime denial и атомарный user.create/system audit без implicit customer permission. [ADR-0020](decisions/0020-operator-bootstrap.md), [service](../apps/api/app/modules/auth/bootstrap/service.py), [offline](../apps/api/tests/test_bootstrap.py), [PostgreSQL](../apps/api/tests/test_bootstrap_database.py), [PTY](../apps/api/tests/integration/bootstrap_terminal.py), [приёмка/FS-029](validation/step-1.5.md). Login/session/CSRF, email ownership, дальнейшее приглашение и полный lifecycle остаются будущими. Новых tables/grants нет.

В 1.6 расширены FS-006/007/008/009/025/027: session/refresh schema, strict signed access + fresh DB state, single-use rotation/reuse revocation, absolute expiry, file key и atomic audit. [ADR-0021](decisions/0021-session-lifecycle.md), [service](../apps/api/app/modules/auth/sessions/service.py), [offline](../apps/api/tests/test_sessions.py), [PostgreSQL](../apps/api/tests/test_sessions_database.py), [приёмка/FS-029](validation/step-1.6.md). HTTP login/cookies/CSRF/rate limiting и UI ещё не закрывают полный FS-006; private service не является public authentication endpoint.

В 1.7 расширены FS-006/007/008/009/025/027: private HTTP password verification в session transaction, HttpOnly cookies, signed session-bound CSRF/exact Origin, durable admission и server-owned routing. [ADR-0022](decisions/0022-http-authentication.md), [HTTP adapter](../apps/api/app/modules/auth/http/router.py), [PG tests](../apps/api/tests/test_http_auth_database.py), [ASGI limits](../apps/api/tests/test_auth_transport.py), [actual HTTP](../apps/api/tests/integration/auth_http.py), [browser](../apps/web/tests/auth-e2e/auth.spec.ts), [приёмка/FS-029](validation/step-1.7.md). Полный FS-006/Phase 1 ещё требует public trusted routing/UI и дальнейшей приёмки; банк-функции не заявлены.

Шаг 1.8 расширяет FS-006/007/022/025/029 входом через сайт и проверкой роли в рабочем пространстве. Edge проверяет Host и TCP peer, backend сохраняет авторизацию и audit. Браузерная приёмка проверяет сессию в двух вкладках. [ADR-0023](decisions/0023-web-auth-edge.md) · [Приёмка 1.8](validation/step-1.8.md).

Шаг 1.9 расширяет FS-006/007/008/009/022/025/027/029 через API управления сотрудниками. Версия прав связывает назначения филиалов и разрешений с действующей сессией. [API сотрудников](api/staff.md) · [ADR-0024](decisions/0024-staff-management-api.md) · [Приёмка 1.9](validation/step-1.9.md).

Шаг 1.10 расширяет FS-006/007/008/009/022/025/029 интерфейсом управления сотрудниками. Браузерная приёмка проверяет создание и вход аналитика, назначение филиала, блокировку и конфликт прав между вкладками. [ADR-0025](decisions/0025-staff-workspace.md) · [Приёмка 1.10](validation/step-1.10.md).

Шаг 2.1 реализует часть FS-004/007/025/029. Версия получает отдельный номер и ключ оригинала, а tenant RLS и составные ссылки защищают принадлежность организации и филиалу. [ADR-0026](decisions/0026-dataset-metadata.md) · [Приёмка 2.1](validation/step-2.1.md).

Шаг 2.2 расширяет FS-004/007/022/025/027/029 загрузкой CSV с проверкой прав, SHA-256, повторами по ключу, закрытым S3 и атомарной записью версии и аудита. [Контракт](api/dataset-uploads.md) · [Приёмка 2.2](validation/step-2.2.md).

Шаг 2.3 расширяет FS-004/007/009/010/022/025/027/029 предпросмотром конкретной версии CSV. Сверяются оригинал и метаданные, структура и лимиты, права организации и филиала, разрешение на строки и аудит чтения. [Контракт](api/dataset-preview.md) · [Приёмка 2.3](validation/step-2.3.md).

Шаг 2.4 расширяет FS-004/007/009/010/022/025/027/029 версионируемым сопоставлением колонок CSV выдач. Проверяются оригинал, правила, права, неизменяемая история, повтор и конфликт редакций. [Контракт](api/dataset-mappings.md) · [Приёмка 2.4](validation/step-2.4.md).

Шаг 2.5 реализует часть FS-007/022/026/027/029. Задание на разбор CSV, событие outbox и аудит постановки сохраняются одной транзакцией. Проверяются изоляция организации и филиала, доступ владельца задания или администратора организации, повтор с тем же идентификатором, конфликт и откат. [Контракт](api/jobs.md) · [ADR-0030](decisions/0030-durable-job-storage.md) · [Приёмка 2.5](validation/step-2.5.md).

Шаг 2.6 расширяет FS-004/007/008/025/026/029 отправкой и выполнением `parse_file`. Воркер обрабатывает конкретную версию источника и сверяет права до чтения оригинала и сохранения числа строк и столбцов. Для этой операции проверяются повторная доставка, восстановление публикации и просроченной попытки, лимит повторов и безопасные ошибки. FS-022 сохраняет прежний контракт чтения статуса. Автоматическая постановка, отмена, применение правил сопоставления и запись канонических данных относятся к дальнейшим шагам. [ADR-0031](decisions/0031-parse-job-execution.md) · [Приёмка 2.6](validation/step-2.6.md).

Шаг 2.7 связывает требования FS-004/007/022/026/027/029 с автоматической постановкой разбора при загрузке. Квитанция сохраняет оба идентификатора, а выбранный разделитель входит в условия идемпотентности. [Контракт](api/dataset-uploads.md) · [Приёмка](validation/step-2.7.md).

Шаг 2.8 добавляет часть FS-004/007/029. Внутренний сервис преобразует строки выдач по версии оригинала и редакции правил. Проверки охватывают точность сумм, явную трактовку времени, отказ при недействующем доступе и безопасную диагностику. [Приёмка](validation/step-2.8.md).

В 2.9 проверены части FS-004/007/022/027/029. Отчёт качества фиксирует точную редакцию, проверяет значения и дубли и сохраняет ограниченные примеры. [Приёмка 2.9](validation/step-2.9.md).

В 2.10 проверяются части FS-004/007/022/027/029. Импорт сохраняет типизированные строки, квитанцию с точной версией, редакцией и отчётом, а также аудит. [Приёмка 2.10](validation/step-2.10.md).

В 2.11 проверяются связи и версии источников для FS-004/FS-007. Доступ к отчёту проверяется по организации и филиалу, примеры ограничены 1 000. [Приёмка 2.11](validation/step-2.11.md).

В 2.12 проверяются части FS-004 и FS-022: воспроизводимые входы черновика, заявленный период, проверка филиала, идемпотентность и согласованный API. [Приёмка 2.12](validation/step-2.12.md).


В 2.13 проверены части FS-004/007/008/010/019/022/027/029. Сохраняется валидация точного выпуска с проверкой оригиналов и независимого контроля покрытия. [Приёмка 2.13](validation/step-2.13.md).

**Условия банковского пилота**

Нормативные требования и проверки перечислены в [§24 ТЗ](TECHNICAL_SPEC.md#section-24). Первые проверки выполняются на синтетике. Подтверждения банка относятся к отдельной пилотной приёмке.

| ID | Требование | Связь с демо | Свидетельство по пилоту |
|---|---|---|---|
| BP-001 | Согласованный источник и регламент поставки | FS-004, FS-007, FS-010 | Контракт витрины/выгрузки с контрольными итогами и владельцем |
| BP-002 | Повторяемое получение и контроль выпуска | FS-004, FS-010, FS-011, FS-026 | Два цикла, повтор после сбоя, обнаружение задержки и смены схемы |
| BP-003 | Классификация, расположение данных и доступ третьих лиц | FS-006, FS-007, FS-009, FS-025, FS-027 | Согласованные потоки, правовые основания, перечень доступов и процедура их отзыва |
| BP-004 | Проверяемая изоляция банковского контура и режим без внешнего LLM | FS-006, FS-008, FS-021, FS-024, FS-027 | Матрица доступа, тесты изоляции и egress, оба сценария без внешнего LLM |
| BP-005 | Контроли ИБ и эксплуатационная приёмка | FS-025, FS-026, FS-027, FS-028 | Проверки ИБ, журнал, отчёт о восстановлении и обновлении, допуск банка |
| BP-006 | Версионированная банковская методика и эталон | FS-003, FS-004, FS-012…017 | Утверждённые определения, допуски и контрольный отчёт |
| BP-007 | Параллельная сверка с действующей отчётностью | FS-003, FS-013…016, FS-019 | Результаты сверки по двум сценариям и согласование расхождений |
| BP-008 | Запуск расследования, evidence и согласование версии результата | FS-018…021, FS-023, FS-024, FS-027 | Разрешённый переход от KPI к доказательству и аудируемая проверка run/report |
| BP-009 | Измерение эффекта против текущего процесса банка | FS-001, FS-019, FS-028, FS-030 | Протокол с согласованным порогом, активным временем и оценкой качества |

Свидетельства атомарной публикации поддерживаемого профиля выдач, текущих прав, parent, повторов и истории приведены в [приёмке 2.14](validation/step-2.14.md). Это проверка конкретного этапа; остальные виды источников и банковские условия допуска сохраняют свои критерии.

В 2.15 дополнены проверки FS-006/009/025/029: CSRF после обратного сдвига часов, сохранение прежнего абсолютного срока, погашение refresh и commit отзыва до отказа. [ADR-0040](decisions/0040-auth-clock-backsteps.md), [приёмка](validation/step-2.15.md). Это не подтверждение устойчивости к любым изменениям системного времени или готовности банковского deployment.
