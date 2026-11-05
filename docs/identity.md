**Identity foundation — шаги 1.1–1.2**

В 1.1 реализованы [organization](../apps/api/app/modules/organizations/models.py), [branch](../apps/api/app/modules/branches/models.py), [revision 0001](../apps/api/alembic/versions/0001_organizations_branches.py) и [tenant helper](../apps/api/app/db/tenant.py); решение: [ADR-0016](decisions/0016-tenant-directory-schema.md). В 1.2 добавлены [User](../apps/api/app/modules/auth/models.py), [revision 0002](../apps/api/alembic/versions/0002_user_accounts.py), [email](../apps/api/app/modules/auth/emails.py), [passwords](../apps/api/app/modules/auth/passwords.py) и [safe summary](../apps/api/app/modules/auth/schemas.py); решение: [ADR-0017](decisions/0017-user-accounts-passwords.md). HTTP login и публичные RBAC/branch adapters появятся отдельными шагами; внутренний session lifecycle добавлен в [1.6](sessions.md); внутренний access foundation добавлен в 1.4, operator-only [bootstrap CLI](bootstrap.md) — в 1.5. Публичных identity endpoints пока нет.

**Учётные записи 1.2.** Users принадлежат одной organization; RLS распространяется на чтение и запись также для owner. Email хранится как normalized_email: ASCII syntax validation без DNS, обрезка только внешнего ASCII whitespace и lowercase всего адреса по политике account identity. Quoted local, display name, domain literal, Unicode email/domain не принимаются. Unique (organization_id, normalized_email) допускает один адрес в разных банках, но не дубликат внутри банка; SQL CHECK запрещает неканоническую форму. Авторитетная полная syntax validation — normalize_email; DB CHECK не проверяет существование ящика.

Status active/inactive, по умолчанию inactive; authorization_version начинается с 1; с 1.6 они проверяются при каждом access/refresh внутренним session service. Публичного/автоматического provision аккаунтов нет. Полномочия runtime на таблицу не являются RBAC пользователя. Только synthetic integration fixtures создают временные записи и удаляют свои UUID.

Passwords — точные 15…128 Unicode code points, без обрезки/нормализации; hash_password не сохраняет/логирует пароль, verify_password не выполняет login. Argon2id v19/65536 KiB/t3/p4, salt16/hash32, случайная соль. Hash profile проверяется до crypto call и закреплён DB envelope; для изменения параметров нужна forward migration. Невалидный/чужой profile возвращает False, повреждённый credential не раскрывается. UserSummary содержит только id, organization_id, normalized_email, status и created_at; хеша и версии прав в ней нет. CPU/concurrency/rate limits, blocklist и uniform auth errors должны быть реализованы до открытия login, а не имитироваться здесь.

Установить зависимости: `uv sync --locked --all-packages`. Новые direct pins: argon2-cffi 25.1.0 и email-validator 2.3.0, транзитивные версии/hashes — uv.lock. Offline crypto/email/projection checks: `pnpm check:accounts` (входит в pnpm check). Real DB checks: `pnpm check:db` с явным host override либо полный container `stack.py check` по командам ниже. Проверки и результаты: [step-1.2](validation/step-1.2.md).

**Схема и права.** Organization.id — tenant key; slug уникален глобально, lowercase ASCII slug до 63 символов. Branch содержит UUID, обязательный organization_id, branch_code до 64 ASCII символов (буквы/цифры/underscore/hyphen, первый символ — буква или цифра), непустое имя, optional непустой region, status и UTC created_at. Branch code регистрозависим и уникален внутри организации; одинаковый `17` в двух организациях допустим. (organization_id, id) уникален для будущих composite FK. Имена допускают кириллицу. Статусы active/inactive, currency=KZT и timezone=Asia/Almaty — ограничения демо, не готовая session policy. Удаление организации с филиалами блокируется FK, каскадного удаления нет.

RLS с ENABLE/FORCE применяется и к owner: отсутствующий/пустой tenant context скрывает строки и запрещает INSERT; WITH CHECK запрещает перемещение строки в другой tenant. Runtime читает свою organization, выполняет DML своих branches, не создаёт/изменяет/удаляет organization и не получает DDL/TRUNCATE. Эти DB grants не заменяют будущий пользовательский RBAC и branch scope. Helper принимает UUID, уже проверенный доверенным серверным caller, и устанавливает set_config(..., true) внутри принадлежащей ему транзакции. После commit/rollback соединение возвращается без текущего tenant. Не использовать session-wide SET или UUID из непроверенного запроса. DB credential остаётся доверенной границей: его обладатель может самостоятельно установить GUC; RLS не является проверкой личности пользователя.

**Применение.** Обычный полный запуск по [run](run.md) сам выполняет `upgrade head` отдельным migrator до API/worker. На существующем synthetic окружении сохраняются credentials и volumes, добавляются только таблицы/политики. Не запускать downgrade или reset на сохраняемой БД. Начальные банковские записи не создаются startup hook.

При явном host override по [database](database.md), из корня checkout:

```text
uv run --locked alembic -c apps/api/alembic.ini upgrade head
uv run --locked alembic -c apps/api/alembic.ini current --check-heads
uv run --locked alembic -c apps/api/alembic.ini check
pnpm check:db
pnpm check
```

Без host ports использовать `uv run --locked python scripts/stack.py check` с именем своего project и при необходимости `--wsl Shannon`. Он запускает полный backend suite внутри контейнера с настоящим PostgreSQL. В текущем окружении project — finsight-step03. `pnpm check` выполняет offline checks и не заменяет real DB suite.

**Проверки.** [Tenant integration tests](../apps/api/tests/test_tenant_database.py) создают только собственные синтетические UUID, проверяют обе организации без repository filters, одинаковые branch codes, SELECT/join/lookup, чужие INSERT/UPDATE/DELETE, missing context и owner FORCE. Дополнительно проверяются constraints, FK/composite branch references, отсутствие права runtime на provision/DDL/TRUNCATE и тот же backend PID после commit/rollback. Fixtures удаляют только свои записи; техническая FK-таблица полностью откатывается транзакцией. [Database suite](../apps/api/tests/test_database.py) проверяет head=0002 и schema drift; [health test](../apps/api/tests/test_api_database.py) подтверждает, что API не меняет схему при startup/shutdown.

Историческая обратимость 0001 проверена в [step-1.1](validation/step-1.1.md). Для 0002 новый отдельный PostgreSQL project: upgrade 0001 → собственные directory fixtures → upgrade head → current/check → downgrade 0001 → подтвердить отсутствие users и сохранность directories → upgrade head → check → полный backend suite. Downgrade удаляет данные users; это не обычная проверка сохраняемой БД и не стратегия production rollback. Обратные операции допустимы только на отдельно созданном disposable development окружении. Результаты: [step-1.2](validation/step-1.2.md).

Alembic autogenerate не проверяет RLS/GRANT/CHECK полностью: зелёный drift check дополняется настоящими PostgreSQL negative tests. Seed и административные операции будут введены с правами, аудитом и собственными тестами, а не временными незашищёнными endpoints.

В 1.3 добавлен [audit foundation](audit.md): tenant audit_logs и внутренний writer с atomic success/independent denial. Его готовность не означает подключения ещё отсутствующих login/management producers. См. [приёмку 1.3](validation/step-1.3.md).

В 1.4 добавлены [bank access services](access.md)/revision 0004: роли/grants, coherent scope, versioned audited mutations и last-active-admin guard. Публичных login/management adapters ещё нет; operator-only bootstrap добавлен в 1.5; [приёмка](validation/step-1.4.md).
