**PostgreSQL и Alembic — шаг 0.3**

Локальное окружение — synthetic development. Revisions 0001–0004 создают девять tenant-isolated tables: organizations/branches/users/audit_logs и roles/user_roles/user_scope/user_branch_grants/user_permissions. ENABLE/FORCE RLS, composite FK и узкие grants проверяются реальной БД; runtime audit append-only, role catalog immutable, assignment меняется DELETE/INSERT внутри сервиса. [Identity](identity.md), [audit](audit.md), [access](access.md), [ADR-0019](decisions/0019-bank-access-control.md). Общий startup/CI: [run](run.md), исторический foundation: [0.3](validation/step-0.3.md).

Версии: PostgreSQL **18.6**, базовый official Debian bookworm OCI digest `sha256:5c4783a8cc3f0074912164f94dfa1be4e043438f0f707cf968d7af9a0d31a2c8`; SQLAlchemy **2.1.6**, psycopg/binary **3.3.6**, Alembic **1.20.1**, Pytest **9.2.0**. В 0.9 производный image заменил gosu 1.20, пересобранный актуальным Go; в 2.15 сборочный Go обновлён до 1.27.4. В 1.3 добавлен точный security update apt/libapt 2.6.2 через HTTPS; server, entrypoint и PGDATA не меняются. Обоснование: [ADR-0015](decisions/0015-compose-ci-readiness.md), [приёмка 2.15](validation/step-2.15.md). Python-зависимости находятся в manifests и корневом uv.lock. [PostgreSQL image](https://hub.docker.com/_/postgres), [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html).

**Роли и схемы.**

| Роль | Назначение | Права |
|---|---|---|
| finsight_bootstrap | Только инициализация официального image | Cluster superuser; не используется backend/Alembic |
| finsight_migrator | Alembic и владелец схем app/migration | LOGIN, без SUPERUSER/BYPASSRLS/CREATEROLE/CREATEDB/REPLICATION и наследования ролей |
| finsight_runtime | Будущие запросы API/worker | CONNECT, USAGE app; DML будущих app tables и USAGE/SELECT sequences, без владения и DDL |

У PUBLIC отозваны права на database и schema public. Runtime не может создавать TEMP tables, schemas, изменять или удалять таблицы, TRUNCATE, переключаться в migrator или читать migration schema. `migration.alembic_version` отделена от будущих бизнес-таблиц. Default privileges применяются только к объектам, созданным migrator в app. EXECUTE функций не выдаётся PUBLIC автоматически. Новые domain migrations должны добавлять RLS и нужные узкие разрешения; сами по себе роли и пустая схема ещё не обеспечивают tenant isolation. [PostgreSQL default privileges](https://www.postgresql.org/docs/current/sql-alterdefaultprivileges.html).

**Первый запуск из корня checkout.** Сначала подготовьте закреплённые инструменты из [development](development.md) и запустите Docker с Linux engine.

```text
uv sync --locked --all-packages
uv run --locked python scripts/init_local_db.py
docker compose config --quiet
docker compose up -d --wait postgres
```

По умолчанию PostgreSQL доступен только во внутренней Docker network: ports на host не опубликованы. Для Alembic/Pytest, запускаемых с host, явно включите loopback override:

```text
docker compose -f docker-compose.yml -f infra/docker/compose.host.yaml up -d --wait postgres
uv run --locked alembic -c apps/api/alembic.ini upgrade head
uv run --locked alembic -c apps/api/alembic.ini current --check-heads
uv run --locked alembic -c apps/api/alembic.ini check
pnpm check:db
pnpm check
```

Это публикует только `127.0.0.1:55432`; другого внешнего bind нет. Можно сразу запустить с обоими файлами, без предварительного base-only запуска. В 0.9 container health выполняет authenticated TCP SELECT; полный набор полномочий отдельно проверяется подключениями тестов.

В override добавлена отдельная обычная bridge network host_access: без неё Docker Engine в проверенном окружении не создавал port forwarding у сервиса только на internal network. Она создаётся только при явном подключении override; base профиль остаётся полностью внутренним. В host профиле появляется стандартная исходящая связность bridge, поэтому он предназначен только для local synthetic development. Публичный bind этим не включается.

**Вариант Windows с отдельным Docker Engine в WSL.** На текущей машине рабочий Engine 29.9.2 находится в WSL-дистрибутиве `Shannon`; сам Docker Desktop не запускается из-за ошибки своего Inference manager. Использование этого Docker Engine для PostgreSQL не запускает Shannon pentest. Compose команды в этом случае выполняются через WSL, а uv/Pytest остаются на host:

```powershell
$repositoryInWsl = (wsl -d Shannon -- wslpath -a (Get-Location).Path).Trim()
wsl -d Shannon --cd $repositoryInWsl -- docker compose -f docker-compose.yml -f infra/docker/compose.host.yaml up -d --wait postgres
```

В среде с рабочим Docker Desktop или обычным Linux Engine достаточно команд docker compose выше. При проверке 0.3 использован отдельный project name `finsight-step03` (флаг `-p finsight-step03`), чтобы не затронуть другие проекты. В дальнейших командах одного окружения нужно сохранять его project name. Ошибка Desktop не объявляется исправленной и не обходится изменением публичных сетевых настроек.

Для standalone Engine в этой WSL-среде во время проверок удерживалась активная сессия WSL. Если окружение останавливает фоновые сервисы после выхода, оставьте открытый WSL terminal на время работы; не принимайте исчезнувший контейнер за успешную проверку. Все DB assertions выполняются только при реально доступном сервисе.

При занятом порте задайте `FINSIGHT_DB_PORT` в окружении текущей shell: PowerShell `$env:FINSIGHT_DB_PORT = '55433'`, POSIX `export FINSIGHT_DB_PORT=55433`. Одно значение должно быть у Compose и host-side Python. Остальные опции: FINSIGHT_DB_HOST/NAME/SECRET_DIR, перечислены в .env.example. Host-side Python читает environment и password files; `.env` автоматически им не загружается. Compose читает .env по своим стандартным правилам.

**Пароли и данные.** init_local_db.py создаёт отсутствующие значения, не выводит и не ротирует существующие. Private directory 0700 / Windows owner ACL; файлы 0444 внутри него позволяют читать отдельные read-only bind mounts nonroot процессам. API/worker получают только runtime-password, migrate — только migrator-password; каталог с bootstrap credentials целиком не монтируется. Изменение прав старых files не меняет их содержимое. CRLF нормализуется при чтении; PG health выполняет настоящий authenticated TCP SELECT. Local file secrets не заменяют банковский vault/TLS, значения не хранятся в YAML/URL/CLI/.env.

Данные хранятся в named volume, смонтированном в `/var/lib/postgresql` согласно формату official image 18. Скрипт init запускается **только для нового PGDATA**. Изменение password files или init SQL не меняет уже созданный кластер: ротация требует согласованных ALTER ROLE и обновления соответствующих файлов. Не удаляйте volume ради обычного обновления конфигурации и не заменяйте пароли при каждом старте.

Остановить окружение с сохранением данных можно через `docker compose -f docker-compose.yml -f infra/docker/compose.host.yaml down`. Удаление volume — отдельное разрушительное действие с явным подтверждением; команды reset автоматически не выполняются. Init credentials и volume должны оставаться согласованными.

**Проверки.** `pnpm check:db` требует доступную настоящую PostgreSQL и не делает skip при её отсутствии. Проверяет роли, актуальный Alembic head и отсутствие schema drift, Decimal round-trip, DML/DDL/escalation boundaries и tenant integration suite из [identity](identity.md). Сюда входят missing context, межорганизационные read/write/join/FK, owner FORCE и pool reuse. Technical probe tables имеют случайные имена и удаляются finally/rollback; synthetic organization fixtures удаляют только свои UUID. Запускать на выделенной dev/test БД, не в банке/production и не параллельно с чужими миграциями. Исходное условие пустой app schema из 0.3 заменено проверкой фактических таблиц и head в 1.1; runtime не использует create_all.

Pytest driver traceback может включать пароль в локальных аргументах независимо от URL masking. В test harness credential values удаляются из failed reports, а connection preflight выдаёт безопасное сообщение. Полные необработанные driver tracebacks не следует публиковать. Если тестовый секрет уже попал в отчёт, требуется его согласованная ротация в БД и credential file, а не только правка отображения.

Новая migration создаётся командой `uv run --locked alembic -c apps/api/alembic.ini revision -m "description"` и затем реализуется/проверяется. До этого шаблон поднимает ошибку вместо фиктивной успешной операции. Applied migrations не редактируются задним числом. `metadata.create_all()` не используется для запуска приложения. Offline SQL mode пока явно отклоняется: его пригодность потребует отдельной проверки, когда возникнет задача.

В 1.3 head — 0003; audit RLS/privileges/atomicity включены в check:db. Alembic check сравнивает DDL моделей, а RLS/grants доказываются отдельными PostgreSQL tests. Downgrade 0003 удаляет audit history и проверяется только на новом disposable sandbox; существующие identity данные сохраняются. См. [audit](audit.md) и [приёмку 1.3](validation/step-1.3.md).

Ревизия 0004 добавила RBAC configuration. Её downgrade удаляет эту конфигурацию, сохраняя accounts/directory/audit и authorization_version. Проверять только на новом отдельном sandbox. Read/write locks и end-user rules — часть access service, а RLS — tenant defense in depth, не замена пользовательской авторизации. [Приёмка 1.4](validation/step-1.4.md).

В 1.5 head и applied revisions не меняются. [Operator bootstrap](bootstrap.md) использует существующие таблицы, tenant transaction и migrator role; runtime grants прежние. Реальные DB tests проверяют atomic create/audit, конфликт повторов/concurrency и rollback при настоящем audit trigger fault. Отдельный downgrade для этого шага не требуется, поскольку DDL отсутствует.

Ревизия 0006 ввела private global auth_routes/auth_rate_limits и узкие fixed SECURITY DEFINER functions. Это infrastructure routing/admission, без raw финансовых данных, runtime table access и tenant-owned classification. Backfill восстанавливает FORCE organizations до commit; [ADR-0022](decisions/0022-http-authentication.md), [HTTP auth](auth-http.md), [приёмка](validation/step-1.7.md). Revision 0005/session RLS и ограничения nonempty session/audit downgrade сохраняются; 0006→0005 удаляет только routing/budgets/functions и сохраняет прежние бизнес-строки. Applied revisions/данные не переписываются.

Ревизия 0007 добавила метаданные наборов данных. Upgrade ограничивает ожидание блокировок пятью секундами. Downgrade в отдельной тестовой БД удаляет только пустой каталог и отклоняется при наличии данных или занятых таблицах. [ADR-0026](decisions/0026-dataset-metadata.md) · [Приёмка 2.1](validation/step-2.1.md).

Ревизия 0008 добавляет резерв загрузки с tenant RLS и расширяет проверяемый словарь аудита. Runtime читает и вставляет резервы и обновляет только ссылку на версию. Downgrade отклоняется при занятых таблицах, резервах или записях аудита загрузки. [ADR-0027](decisions/0027-csv-upload.md) · [Приёмка 2.2](validation/step-2.2.md).

Ревизия 0009 добавляет событие `dataset.preview`. Миграция ограничивает время ожидания блокировки и проверки ограничений. Откат сохраняет историю и отклоняется при занятом журнале или наличии записей предпросмотра в любой организации. [ADR-0028](decisions/0028-csv-preview.md) · [Приёмка 2.3](validation/step-2.3.md).

Ревизия 0010 добавляет `dataset_mappings` и событие `dataset.map`. Составные внешние ключи связывают редакцию с версией того же филиала и автором той же организации. Таблица использует FORCE RLS. Runtime может читать и вставлять редакции. Откат отклоняется при занятости таблиц или наличии сопоставлений либо истории их аудита в любой организации. [ADR-0029](decisions/0029-dataset-mappings.md) · [Приёмка 2.4](validation/step-2.4.md).

Ревизия 0011 добавляет задания, попытки, outbox и аудит `job.queue`. Составные внешние ключи и FORCE RLS защищают принадлежность данных. Runtime читает все три таблицы и вставляет только разрешённые столбцы задания и outbox. Откат блокируется при занятости таблиц или наличии истории заданий либо их аудита. [ADR-0030](decisions/0030-durable-job-storage.md) · [Приёмка 2.5](validation/step-2.5.md).

Ревизия 0012 добавляет расписание маршрутов и внутренние счётчики разбора. `job_routes` доступна через ограниченные функции. Переходы состояния проверяют контекст организации и используют блокировку задания и идентификатор попытки. Откат отклоняется при наличии истории исполнения или публикации. [ADR-0031](decisions/0031-parse-job-execution.md) · [Приёмка 2.6](validation/step-2.6.md).

Ревизия 0013 связывает квитанцию загрузки с заданием того же филиала и организации. Откат защищает сохранённые ссылки. [ADR-0032](decisions/0032-upload-parse-jobs.md).

Ревизия 0014 хранит отчёты качества с FORCE RLS и составным FK к точной редакции сопоставления. Откат защищает отчёты и историю аудита. [ADR-0034](decisions/0034-dataset-quality-reports.md).

Ревизия 0015 добавляет квитанции и промежуточные строки с FORCE RLS и составными внешними ключами. Runtime сохраняет строки и читает квитанции. [ADR-0035](decisions/0035-disbursement-staging.md).

Ревизия 0016 добавляет чтение шести столбцов промежуточных выдач для сверки: `organization_id`, `branch_id`, `import_id`, `row_number`, `loan_key`, `application_key`. FORCE RLS действует при чтении. [ADR-0036](decisions/0036-disbursement-reconciliation.md).

Ревизия 0017 добавляет `data_releases` с FORCE RLS, составными ссылками на импорт и версии источников и аудитом `release.create`. Runtime читает и создаёт черновики. Идентификатор, время и состояние выставляет PostgreSQL. Откат останавливается при наличии черновика или события аудита. [ADR-0037](decisions/0037-data-release-drafts.md).

Текущий head 0018 добавляет `coverage_controls`, `release_validations` и составной ключ области выпуска. Runtime читает контроли и сохраняет вердикт с аудитом. Откат блокируется при наличии истории контролей или проверок. [ADR-0038](decisions/0038-release-validation.md).
