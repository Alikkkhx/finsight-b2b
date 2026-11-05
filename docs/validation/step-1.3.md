**Шаг 1.3 — tenant audit foundation**

Дата: 05.11.2026. Исходный commit: 5d6ba7f. Разрешение владельца — выполнить 1.3, проверить/исправить, commit/push/CI и остановиться. Требования: часть FS-027, FS-002/007 и процесс FS-029. [ADR-0018](../decisions/0018-tenant-audit-trail.md), [инструкции](../audit.md).

**Объём.** AuditLog/revision 0003, строгие AuditEvent/AuditMetadata, внутренние record_success/record_denial, tenant RLS/FK и runtime append-only. Текущий каталог ограничен user.create/user.update succeeded и access.check denied. Метаданные содержат только allowlisted имена changed_fields и reason_code; без raw inputs/свободного текста. Runtime не назначает id/time, не меняет/удаляет записи. Новых зависимостей и OpenAPI endpoints нет; 0001/0002 не изменены.

**Среда.** Windows/PowerShell, WSL distro Shannon с настоящим Docker Engine 29.9.2; primary Compose project finsight-step03 с прежними volumes/credentials. Node 24.22.2, pnpm 11.28.10, Python 3.14.10, uv 0.13.6. Отдельные новые migration sandboxes finsight-step13 и finsight-step13-verify используют только собственные synthetic fixtures. Это WSL runtime, не запуск security scanner Shannon.

| Проверка | Результат |
|---|---|
| pnpm check | Exit 0: pinned toolchain, Ruff lint/format, 1421 doc/link/oracle checks, generated contract drift/build/types, web lint/types/9 tests, accounts 45, audit 20, queue 11, storage 17 |
| Upgrade существующего окружения | finsight-step03: 0002 → 0003, migrate exit 0, семь runtime services healthy; volumes/credentials сохранены, production web build passed |
| Полный backend на настоящем PostgreSQL | 247 passed, warnings treated as errors. В том числе 20 offline audit и 33 audit DB cases |
| Strict contracts/privacy | Extra fields/PII names, неразрешённые значения, actor/action/outcome/reason inconsistency и duplicate field labels отклоняются; ошибки не содержат input values |
| Прямой SQL / права | Unfiltered tenant/owner read/join, missing context, cross-tenant actor/branch FK, UPDATE/DELETE/TRUNCATE/DDL/escalation и подмена id/occurred_at; passed |
| Независимые DB CHECK | Произвольные JSON keys/значения, не-object/не-array, JSON null/missing и oversized arrays отклонены даже в обход Pydantic; passed |
| Транзакции | Commit/rollback success, caught audit validation/context/FK failure откатывает mutation; denial сохраняется после application rollback и aborted SQL; passed |
| Блокировки/pool | FK row lock даёт bounded AuditWriteError, AUTOCOMMIT/no transaction запрещены, single physical connection не переносит tenant/timeout state; passed |
| Изолированный migration round-trip | Новый finsight-step13-verify: upgrade 0002 → собственные org/user/branch → upgrade 0003/current/check → запись реального audit → downgrade 0002 → audit отсутствует, directory/account/password сохранены → upgrade 0003/check → identity сохранена → 247 passed. Exit 0, PASS marker получен |
| Redis / private S3 / HTTP | В полном stack check: 4 / 14 / 2 passed соответственно |

**Команды из корня checkout.** Использовались закреплённые инструменты через PATH текущего процесса. Общие проверки: `pnpm check`, `git diff --check`. Реальные сервисы: `uv run --locked python scripts/stack.py up --project finsight-step03 --wsl Shannon`, `uv run --locked python scripts/stack.py check --project finsight-step03 --wsl Shannon`. Upgrade/current/check/downgrade на новом sandbox выполнялись одноразовыми backend-check containers того же checks image; fixtures проверяли сохранность id/name/email/status/version и реальный Argon2id verify после rollback/re-upgrade. Сценарий не удаляет volumes и не ротирует credentials. Полные команды writer/tests и migration policy: [audit](../audit.md), [database](../database.md).

**Исправления при проверке.** Добавлена повторная валидация forged/copied Pydantic instances перед SQL, подавлены serializer warnings с потенциальными inputs, ошибки аудита принудительно откатывают caller transaction. SQL JSON CHECK защищён от null/missing/non-array. Denial timeout и AUTOCOMMIT rejection проверены отдельными реальными cases. Ruff formatting/line length исправлены; критические проверки не отключались.

**Границы.** Это foundation для tenant-known операций, а не подключённые login/management producers, RBAC/branch predicates или публичный audit reader. Unknown-tenant/platform events, job/multi-branch scope, retention, полноценная auth и банковская аналитика ещё не реализованы. Resource UUID не доказывает существование/доступ, request_id не dedup key, runtime append-only не защищает от owner/superuser. Denial требует committed references/доступного отдельного соединения; pool/connect и SQL timeouts различны. Нет exactly-once/автоматического retry и фиктивного успеха при недоступности журнала.

Image/dependency audit и полный browser failure/recovery suite запускает CI отправленного HEAD. Сохранённые HIGH/CRITICAL без FixedVersion из [0.9](step-0.9.md) не объявляются устранёнными этим шагом. Итоговый SHA/push и фактический CI run сообщаются в отчёте задачи; этот файл не выдаёт ещё не выполненный remote run за успешный. Полный продуктовый Shannon pentest относится к завершению приложения, не заменяется foundation checks. Следующий шаг не разрешён.
