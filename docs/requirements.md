**Трассировка требований FinSight AI v1.2**

Таблица описывает требования MVP и запланированные проверки полного domain поведения. Выполненные части foundation перечисляются отдельно ниже со ссылками на код/тесты; они не означают завершение всего требования. Наличие строки или oracle не означает готовую функцию. При реализации шаг добавляет фактический код/тест и запись validation, сохраняя ID требования.

В 0.2 добавлена основа FS-002/FS-022 (workspaces и закреплённые инструменты) и выполнен процесс FS-029. Фактические tooling checks: [step-0.2](validation/step-0.2.md); они не закрывают будущие проверки приложения в таблице.

В 0.3 проверены real PostgreSQL role boundaries и Alembic foundation (часть FS-002/FS-007), NUMERIC/Decimal round-trip (часть FS-003), выполнен процесс FS-029. Код/проверки: [database tests](../apps/api/tests/test_database.py), [step-0.3](validation/step-0.3.md). Tenant/branch RLS и остальные domain assertions таблицы всё ещё запланированы, их прохождение не заявляется.

В 0.4 проверены HTTP/config/error/OpenAPI foundation (часть FS-022), отсутствие private inputs в штатных JSON logs и отказ/восстановление readiness; выполнен FS-029 для своего шага. Код/проверки: [API tests](../apps/api/tests/test_api.py), [real DB/API test](../apps/api/tests/test_api_database.py), [step-0.4](validation/step-0.4.md). Auth/RLS, financial metrics, UI, provider tools и полный MVP ещё не реализованы.

В 0.5 добавлен generated OpenAPI/TypeScript pipeline (часть FS-022): [export tests](../apps/api/tests/test_openapi_export.py), [consumer type cases](../packages/contracts/tests/consumer.types.ts), [real HTTP smoke](../packages/contracts/tests/live-client.ts), read-only drift checks и [ADR-0011](decisions/0011-generated-api-contracts.md). Результаты и FS-029 своего шага: [step-0.5](validation/step-0.5.md). Business version/idempotency/decimal DTO и auth остаются будущими частями FS-022.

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
