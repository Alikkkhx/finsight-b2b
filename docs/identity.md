**Identity foundation — шаг 1.1**

Реализованы только две таблицы и tenant transaction boundary: [модель организации](../apps/api/app/modules/organizations/models.py), [модель филиала](../apps/api/app/modules/branches/models.py), [revision 0001](../apps/api/alembic/versions/0001_organizations_branches.py), [helper](../apps/api/app/db/tenant.py). Решение: [ADR-0016](decisions/0016-tenant-directory-schema.md). Пользователи, login, сессии, RBAC, branch grants, аудит пользовательских операций и admin/bootstrap CLI появятся отдельными шагами. Публичных organization/branch endpoints пока нет.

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

**Проверки.** [Tenant integration tests](../apps/api/tests/test_tenant_database.py) создают только собственные синтетические UUID, проверяют обе организации без repository filters, одинаковые branch codes, SELECT/join/lookup, чужие INSERT/UPDATE/DELETE, missing context и owner FORCE. Дополнительно проверяются constraints, FK/composite branch references, отсутствие права runtime на provision/DDL/TRUNCATE и тот же backend PID после commit/rollback. Fixtures удаляют только свои записи; техническая FK-таблица полностью откатывается транзакцией. [Database suite](../apps/api/tests/test_database.py) проверяет head=0001 и schema drift; [health test](../apps/api/tests/test_api_database.py) подтверждает, что API не меняет схему при startup/shutdown.

Обратимость 0001 проверяется только на новом отдельном PostgreSQL project без существующих контейнеров/volumes: upgrade head → current/check → downgrade base → проверить отсутствие app tables и version rows → upgrade head → check → полный backend suite. Downgrade удаляет данные таблиц. Это не обычная проверка общей БД и не стратегия production rollback; там используется новая forward migration. Фактические результаты и имя sandbox: [step-1.1](validation/step-1.1.md).

Alembic autogenerate не проверяет RLS/GRANT/CHECK полностью: зелёный drift check дополняется настоящими PostgreSQL negative tests. Seed и административные операции будут введены с правами, аудитом и собственными тестами, а не временными незашищёнными endpoints.
