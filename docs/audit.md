**Audit foundation — шаг 1.3**

Реализованы [модель](../apps/api/app/modules/audit/models.py), [контракты](../apps/api/app/modules/audit/schemas.py), [writer](../apps/api/app/modules/audit/service.py) и [revision 0003](../apps/api/alembic/versions/0003_audit_trail.py). Решение и ограничения: [ADR-0018](decisions/0018-tenant-audit-trail.md), фактические проверки: [step-1.3](validation/step-1.3.md). Это внутренний tenant-known журнал. Подключённые события описаны ниже по шагам.

Запись содержит organization_id, actor_kind и optional actor_id, optional branch_id, action, resource_type/id, outcome, request_id и metadata. UUID события и occurred_at назначает PostgreSQL; runtime не может их передать. Composite FK запрещают ссылаться на actor/branch другой организации. Resource ID обозначает цель или попытку и не удостоверяет существование объекта. Request ID создаёт доверенный caller; он связывает события, но не является уникальным ключом идемпотентности.

Каталог этого шага:

| Action | Outcome | Ограничения |
|---|---|---|
| user.create / user.update | succeeded | Resource user, actor user либо system |
| access.check | denied | Resource user/organization/branch, обязательный reason_code; anonymous без actor_id допустим |

Metadata — только changed_fields (до шести уникальных имён: status, normalized_email, password, roles, branch_grants, permissions) и optional reason_code (NOT_AUTHORIZED, NOT_AUTHENTICATED, INVALID_STATE, VALIDATION_FAILED). Это имена полей, без их значений. Свободные сообщения, email, пароли/хеши, токены, headers, SQL/exception text и банковские строки не допускаются. Наличие roles в каталоге не означает реализацию назначения ролей. Pydantic и независимые DB CHECK проверяют shape/allowlists; уникальность labels массива дополнительно проверяет сервис.

**Использование доверенными сервисами.** Установить зависимости через `uv sync --locked --all-packages`. Caller получает tenant/actor/scope после собственной проверки полномочий. Один UUID из request не доказывает авторизацию; tenant helper не реализует её. Внешний endpoint для передачи AuditEvent отсутствует.

1. Для успешной операции открыть обычную `tenant_transaction(runtime_engine, organization_id)`, выполнить mutation и вызвать `record_success(connection, event)` в этой же transaction. Writer не коммитит. Любая обработанная ошибка валидации/context/DB откатывает всю transaction и возвращает фиксированный AuditWriteError. Даже если caller перехватил исключение, уже выполненная mutation не сохранится. Returned UUID долговечен только после commit caller. AUTOCOMMIT запрещён.
2. Для отказа откатить business transaction и вызвать `record_denial(runtime_engine, event)`. Он использует отдельное соединение/commit и работает также при aborted SQL в первом соединении. Organization/actor/branch должны быть уже committed. FK lock ожидание ограничено 1 с, SQL statement — 3 с; pool/connect timeout задаётся отдельно. Pool должен позволять отдельное соединение, если первое ещё занято.
3. Ошибку аудита не скрывать и не превращать в разрешение доступа. Нет автоматического retry или обещания exactly-once: неизвестный результат commit требует отдельной политики producer. Журнал сам не доказывает, что действие caller выполнено; интеграция проверяется с каждым будущим producer.

**Права и хранение.** ENABLE/FORCE RLS действует для runtime и owner; без tenant context чтение пустое и insert запрещён. Runtime получает tenant SELECT и column-level INSERT, без UPDATE/DELETE/TRUNCATE/DDL. Это append-only для application role. Migrator/owner/superuser остаются доверенной административной границей; криптографическая неизменяемость/WORM не реализованы. IDs и история действий чувствительны, даже без PII. Будущему reader нужны отдельные permissions и branch predicates; tenant RLS не заменяет branch authorization. Foreign keys препятствуют удалению связанных identity; cleanup/retention требует отдельного проекта с сохранением целостности.

**Проверки.** `pnpm check:audit` — offline contracts, входит в `pnpm check`. `pnpm check:db` включает [настоящий PostgreSQL suite](../apps/api/tests/test_audit_database.py) и не пропускается при недоступной БД. В общем Docker environment: `uv run --locked python scripts/stack.py check --project finsight-dev` (на Windows при необходимости `--wsl Shannon` по [run](run.md)). Проверяются роли/прямой SQL, cross-tenant/owner, composite FK, immutable server fields, metadata bypass, atomicity, denial survival и pool/lock cleanup. Миграция применяется `stack.py up`; current head — 0003, drift — Alembic check. Downgrade 0003 удаляет историю аудита и допустим только на отдельном новом disposable sandbox; existing volumes и applied migrations не сбрасывать.

Unknown-organization/platform events, multi-branch scopes, дополнительные actions и политика чтения и хранения вводятся отдельными согласованными шагами и forward migrations.

В 1.4 [access services](access.md) стали реальными внутренними producers user.update и access.check: assignment/deactivation и success audit атомарны, denial после rollback сохраняется отдельно. Публичные login/admin adapters остаются будущими. Metadata содержит field labels, не before/after ACL snapshots.

В 1.6 catalog расширен session.create/refresh/revoke/reuse с resource=session и пустым metadata.changed_fields. Success/credential consumption/security revocation атомарны с event; достоверный session denial пишется после rollback. Payload не содержит token/hash/key. Unknown credential attempts требуют будущего HTTP/platform producer. [Sessions](sessions.md), [ADR-0021](decisions/0021-session-lifecycle.md); исторические rows не изменяются.

В 2.2 ревизия 0008 добавляет `dataset.upload` для ресурса `dataset_version`. Событие включает сотрудника, филиал и ID версии. Версия, завершение резерва и событие сохраняются одной транзакцией. Повтор успешного запроса возвращает прежнюю версию и использует исходную запись аудита. Отказ аутентифицированному сотруднику сохраняется отдельно как `access.check` с ресурсом его организации и причиной `NOT_AUTHORIZED`. [ADR-0027](decisions/0027-csv-upload.md).

В 2.3 ревизия 0009 добавляет `dataset.preview` для ресурса `dataset_version`. Успешное чтение связывается с сотрудником, филиалом и версией, metadata содержит пустой `changed_fields`. Отказы 403 и 404 записываются в журнал организации сотрудника с общим кодом причины. [ADR-0028](decisions/0028-csv-preview.md).

В 2.4 ревизия 0010 добавляет `dataset.map` для ресурса `dataset_mapping`. Событие связывает новую редакцию с сотрудником и филиалом. В `metadata` хранится пустой `changed_fields`. Аудит записи и редакция сохраняются одной транзакцией. [ADR-0029](decisions/0029-dataset-mappings.md).

В 2.5 ревизия `0011` добавляет `job.queue` для ресурса `job`. Событие содержит идентификаторы задания, сотрудника и филиала. `changed_fields` остаётся пустым. Событие фиксируется вместе с новым заданием и outbox. При точном повторе используется исходная запись аудита. Успешное чтение статуса не пишет событие. Аутентифицированные отказы 403 и 404 записываются отдельно как `access.check` с ресурсом организации сотрудника и кодом `NOT_AUTHORIZED`. Такой отказ не содержит запрошенного идентификатора задания. Ошибка записи отказа приводит к 503. [ADR-0030](decisions/0030-durable-job-storage.md) · [API статуса](api/jobs.md).
