**Архитектурные решения**

ADR-0001…0007 приняты в шаге 0.1 как рабочая база синтетического демо; ADR-0008 добавлен в 0.2 для workspace, ADR-0009 — в 0.3 для PostgreSQL/Alembic, ADR-0010 — в 0.4 для HTTP runtime, ADR-0011 — в 0.5 для contracts, ADR-0012 — в 0.6 для web shell, ADR-0013 — в 0.7 для системной очереди. Они фиксируют решения и ограничения; фактическая реализация и проверки отражаются отдельно в журнале шагов. Готовность к банковскому пилоту этим реестром не подтверждается. Изменение решения оформляется новым ADR со ссылкой на заменяемый и обновлением ТЗ/контрактов.

| ADR | Решение |
|---|---|
| [0001](0001-modular-monolith.md) | Modular Monolith, единый backend и минимальный стек |
| [0002](0002-versioned-analytics-data.md) | Неизменяемые версии, releases/runs и точная финансовая арифметика |
| [0003](0003-identity-and-data-access.md) | Tenant/branch isolation и отдельный доступ к клиентской детализации |
| [0004](0004-customer-and-kpi-semantics.md) | Разные единицы KPI/клиент/кредит, переходы и пределы объяснения |
| [0005](0005-durable-background-jobs.md) | PostgreSQL outbox, Celery/Redis и идемпотентный бизнес-эффект |
| [0006](0006-constrained-ai.md) | Детерминированное ядро и ограниченный AI |
| [0007](0007-storage-reports-deployment.md) | S3, воспроизводимые отчёты и локальный Compose |
| [0008](0008-workspace-toolchain.md) | Минимальные workspaces, точные версии и воспроизводимая установка |
| [0009](0009-postgresql-migrations.md) | PostgreSQL, отдельные роли, приватная сеть и Alembic harness |
| [0010](0010-api-runtime.md) | FastAPI lifespan, configuration, health и safe HTTP/logging contracts |
| [0011](0011-generated-api-contracts.md) | Offline OpenAPI export, generated TypeScript client и drift check |
| [0012](0012-web-shell.md) | Next.js Server Components, local health integration и UI состояния |
| [0013](0013-system-queue.md) | Redis/Celery, Linux shared-backend worker и техническая probe |
| [0014](0014-private-object-storage.md) | Private S3 adapter, SeaweedFS и TCP boundary для служебных ports |
| [0015](0015-compose-ci-readiness.md) | Общий Compose, тройной readiness, readonly CI и реальные failure/recovery checks |
| [0016](0016-tenant-directory-schema.md) | Организации/филиалы, первая migration и transaction-local tenant RLS |
| [0017](0017-user-accounts-passwords.md) | Tenant-owned users, canonical email, bounded Argon2id и safe projection |
| [0018](0018-tenant-audit-trail.md) | Append-only tenant audit, allowlisted payloads и atomic success / independent denial |
| [0019](0019-bank-access-control.md) | Банковский RBAC/branch scope, coherent reads и serialized/versioned audited mutations |
| [0020](0020-operator-bootstrap.md) | Operator-only bootstrap нового tenant/первого admin, скрытый ввод и атомарный аудит |
| [0021](0021-session-lifecycle.md) | Internal session family/JWT/refresh, DB revocation и atomic audit |

Нормативные детали: [ТЗ](../TECHNICAL_SPEC.md). Применимость решений и проверки: [requirements](../requirements.md). Шаги реализации: [PLAN](../PLAN.md).

[0022 — HTTP-аутентификация backend, signed CSRF и durable admission](0022-http-authentication.md).

[0023 — вход через адрес сайта и доверенная граница edge](0023-web-auth-edge.md).

[0024 — API управления сотрудниками организации](0024-staff-management-api.md).

[0025 — экран сотрудников и справочник филиалов](0025-staff-workspace.md).

[0026 — метаданные наборов данных и версий](0026-dataset-metadata.md).

[0027 — загрузка CSV и долговечный резерв](0027-csv-upload.md).

[0028 — проверяемый предпросмотр CSV](0028-csv-preview.md).

[0029 — неизменяемые версии сопоставления колонок CSV](0029-dataset-mappings.md).

[0030 — хранение фоновых заданий в PostgreSQL](0030-durable-job-storage.md).

[0031 — фоновый разбор CSV с восстановлением](0031-parse-job-execution.md).

[0032 — автоматический разбор загруженного CSV](0032-upload-parse-jobs.md).

[0033 — преобразование строк CSV выдач](0033-disbursement-row-mapping.md).

[0034 — отчёты качества CSV выдач](0034-dataset-quality-reports.md).

[0035 — транзакционный импорт выдач в промежуточные таблицы](0035-disbursement-staging.md).

[0036 — сверка выдач с явными версиями заявок и договоров](0036-disbursement-reconciliation.md).

[0037 — версионированные входы черновика выпуска](0037-data-release-drafts.md).

[0038 — валидация выпуска с независимым контролем покрытия](0038-release-validation.md).

[0039 — атомарная публикация и активный выпуск филиала](0039-release-publication.md).

[0040 — CSRF и session lifecycle при обратном сдвиге часов](0040-auth-clock-backsteps.md).
