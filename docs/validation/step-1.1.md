**Шаг 1.1 — организации, филиалы и tenant isolation в PostgreSQL**

Дата: 04.11.2026. Исходный commit: 3eeed4e. Разрешение владельца: обозначить объём, реализовать 1.1, проверить/исправить и закоммитить, затем остановиться. Объём: две таблицы, первая migration, транзакционный tenant context и реальная DB-проверка своего объёма. Требования: FS-002, часть FS-007, процесс FS-029; [ADR-0016](../decisions/0016-tenant-directory-schema.md), [инструкции](../identity.md).

**Изменения.** SQLAlchemy registry подключает модели только для migration metadata. Revision 0001 создаёт organizations/branches, UUID/time/status/currency/timezone/identifier constraints, уникальные ключи и FK, ENABLE/FORCE RLS с USING/WITH CHECK. Runtime читает свою organization и выполняет DML своих branches; административное provisioning не открыто runtime. Tenant helper принимает проверенный UUID, использует параметризованный transaction-local set_config и владеет commit/rollback. Публичные routes/OpenAPI, UI, зависимости/lockfiles не меняются. Check:db включает новую tenant suite; полный backend suite в существующем CI также автоматически включает её.

**Результаты.** На сохранённом finsight-step03 upgrade 0001 и полный Compose startup прошли, migrate exit 0 и семь services healthy. `stack.py check --project finsight-step03 --wsl Shannon`: backend 118 passed (39 новых tenant cases), queue 4, S3 14, actual HTTP 2 passed. `pnpm check`: версии/TS/Ruff, документы, readonly contracts, contracts 3, web 9, queue offline 11 и storage offline 17 — exit 0.

| Проверка | Фактический результат |
|---|---|
| Существующий project finsight-step03 | Миграция поверх foundation без сброса volumes/паролей, полный startup и live suites passed |
| Новый project finsight-step11-clean | До запуска не было контейнеров/volumes этого project; init с прежним CRLF runtime file прошёл, authenticated PG health successful |
| Alembic на чистой БД | upgrade head → current --check-heads (0001) → check → downgrade base → подтверждены пустые app schema/version table → upgrade head → check; exit 0, no new upgrade operations |
| Полный backend suite на новой БД | 118 passed, -W error, без skip; роль/constraints/RLS/tenant/pool и API checks |
| Проверка чувствительности тестов | Только в finsight-step11-clean временно отключён branch RLS: оба tenant read cases падают именно из-за чужого branch UUID. RLS восстановлен в finally, те же cases — 2 passed. Ожидаемая красная проверка не выдана за успех приложения |
| Закреплённые инструменты / зависимости | Node 24.22.2, pnpm 11.28.10, Python 3.14.10, uv 0.13.6; manifests/lockfiles зависимостей не изменены |
| Документы и diff | 1256 checks: structure 269, links 938, numeric oracles 49, failures=[]; git diff --check без ошибок. Проверка документов не является app test |

Проверки выполнялись на owned synthetic local Docker Engine 29.9.2 в WSL Shannon; offline tooling — Windows. UI/API contract не менялись, новый browser suite и image audit не запускались; существующий Next production build при полном startup прошёл. GitHub push/run в этот локальный шаг не включён.

Заключительный повтор pnpm check — exit 0; Ruff/check/format, документация и git diff --check также прошли после согласования документов. Все три собственных тестовых project остановлены; их volumes и файлы credentials сохранены. Отдельный failed sandbox не исправлялся сбросом данных или ротацией пароля.

**Найденный дефект запуска с нуля.** Новый изолированный project finsight-step11, до этого без containers/volumes, не прошёл PG health ещё до миграции. Runtime password file имеет CRLF, приложение/health его strip-нормализуют, а старый bootstrap SQL через cat сохранял CR в пароле роли. Исправлены только команды чтения file secrets в init SQL; существующие файлы/роль/volumes не ротируются. Неудачный sandbox сохранён и не считается успешной проверкой. Успешный повтор проведён в другом новом project finsight-step11-clean с теми же файлами credentials, включая CRLF. Regression case — настоящая первичная инициализация PostgreSQL, а не mock чтения SQL. Это не меняет значение роли на уже инициализированном ошибочном volume: такой контур требует отдельного решения, а не автоматического reset/rotation.

**Пределы.** RLS — защита доверенного backend от пропущенных tenant predicates; обладатель DB credential может сам выставить GUC, а owner изменить DDL. Login, сессии, RBAC/branch grants, customer evidence permission, audit пользовательских операций, bootstrap/admin CLI и банковские факты ещё впереди. Статус inactive пока не реализует отзыв сессий. Tenant lookup до login не обходится временным публичным endpoint. UI не менялся, финальная продуктовая проверка Shannon относится к завершению приложения; здесь её нет. Image audit 0.9 не повторялся и его остаточные ограничения не закрыты этим шагом.

Следующий шаг не начат. Commit определяется git history и приводится в отчёте задачи; результат банковского пилота этим журналом не подтверждается.
