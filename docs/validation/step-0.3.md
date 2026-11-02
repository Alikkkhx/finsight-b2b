**Шаг 0.3 — PostgreSQL и Alembic**

Дата: 02.11.2026. Исходный commit `ae6832390f036f4ff5c180a989ce96892898adcd`; working tree был чистым, main совпадал с origin. Пользователь разрешил начать только 0.3. Требования FS-002/FS-003/FS-007/FS-029 в части database foundation; tenant/domain acceptance остаётся следующим объёмом.

Статус: шаг 0.3 выполнен и проверен. Реальные DB integration tests, сетевые ограничения, отказы и restart/persistence checks пройдены. Предметных таблиц и FastAPI нет; 0.4 не начат.

Созданы PostgreSQL 18.6 image pin, private Compose с opt-in loopback override, отдельные роли и схемы, credential files generator, SQLAlchemy connection/metadata, пустой Alembic harness, тесты и инструкции. Секреты не включены в исходники. Подробности: [database](../database.md), [ADR-0009](../decisions/0009-postgresql-migrations.md).

Окружение: Python 3.14.10 / uv 0.13.6 / Node 24.22.2 / pnpm 11.28.10 на Windows; реальный PostgreSQL 18.6 в Linux container, Docker Engine 29.9.2 в WSL-дистрибутиве Shannon. Использован новый изолированный Compose project `finsight-step03`; чужие контейнеры и данные не изменялись. Docker Desktop имеет самостоятельную ошибку initialization Inference manager / dockerInference socket; повторный запуск не исправил её. Desktop не используется для результата 0.3 и не объявляется починенным.

**Исправления по результатам проверок.** При первой попытке DB suite 14 случаев остановились на недоступном TCP connection, два file/config случая прошли. Найдены две причины: контейнер прекращал работу при завершении короткоживущих WSL sessions; полностью internal Docker network не давала фактический port forwarding. На время проверки удержана отдельная WSL session; host override получил отдельную bridge network, сохранив только loopback bind. Base profile остался internal без host ports.

В traceback драйвера первого неудачного прогона оказался сгенерированный dev runtime password, несмотря на masked SQLAlchemy URL. Добавлены безопасное preflight сообщение и редактирование credential values в failed Pytest reports. Тестовый runtime password ротирован через bootstrap connection в БД и private file; контейнер пересоздан с тем же volume и обновлённым secret mount. Старое значение больше не является действующей учётной записью. Повторный намеренный отказ с длинным traceback проверен на отсутствие всех трёх действующих secret values в output.

**Фактически выполнено.**

| Проверка / команда | Наблюдаемый результат |
|---|---|
| `docker buildx imagetools inspect postgres:18.6-bookworm` | Проверен OCI digest, закреплённый в Compose |
| `uv lock`, `uv sync --locked --all-packages`, `uv lock --check` | Точные зависимости разрешены и установлены, lock согласован |
| `pnpm install --frozen-lockfile` | Exit 0, pnpm-lock не изменился |
| Base и host `docker compose config --quiet` + JSON assertions | Конфигурации валидны, image закреплён, base internal/no ports, override loopback only |
| `docker compose ... up -d --wait postgres` через WSL | Fresh volume init с ролями/схемами; healthy, реальные TCP logins проходят |
| `pnpm check:db` | **16 passed**, exit 0, 19.02 s; без SQLite/mocks/skips |
| Alembic CLI `upgrade head`, `current --check-heads`, `check` | Все exit 0; пустой revision graph, technical version table, no schema drift |
| Runtime DML/Decimal | INSERT/SELECT/UPDATE/DELETE и sequence работают; NUMERIC(20,2) возвращается Decimal без потери точности |
| Runtime DDL/escalation/metadata denial | CREATE app/public/temp/schema, SET ROLE, ALTER/DROP/TRUNCATE, чтение migration version table отклонены с SQLSTATE 42501 |
| Неверный пароль и отсутствующий credential file | Подключение / конфигурация отклоняются |
| Остановленная БД + один Pytest case, --tb=long | Ожидаемый exit 1; не skip/успех, действующих секретов в report нет |
| Реальное переключение base/host профилей и Docker inspect | Base: Ports=none, internal=true; host: фактический binding только 127.0.0.1:55432 |
| `restart postgres`, `up --wait`, повторное чтение metadata | Роли/credentials сохранены, migration.alembic_version доступна migrator, app остаётся пустой |
| Повторный `init_local_db.py` и сравнение хешей secret files | Существующие пароли не заменены, значения не выводятся |
| `pnpm check`, `uv pip check`, `git diff --check` | Пройдены TypeScript/toolchain/Ruff/doc checks; 15 установленных Python packages совместимы |
| `git check-ignore .local/db/...` | Все private credential files исключены из Git |

Общая проверка документации и численных эталонов выполняется отдельно от DB tests; её счётчики не являются количеством тестов приложения. Итоговый staged diff просматривается перед commit. В файлах и Git сохраняются только конфигурация, код, тесты и документы — без паролей, volumes и локальных окружений.

Итоговая документация: 158 структурных проверок, 456 проверок внутренних ссылок/якорей, 49 численных сверок; 663 всего, failures пуст. Просмотрены 35 staged файлов, diff --cached --check пройден; сравнение staged diff с фактическими credential values подтвердило отсутствие этих значений и локальных окружений в commit.

После проверок только наш контейнер finsight-step03-postgres-1 остановлен; volume и credential files сохранены, данные не сбрасывались. Временная WSL keepalive session завершена. При продолжении нужно снова поднять нужный Compose project по инструкции database.

**Границы.** Tenant/branch RLS, предметные модели и бизнес-операции ещё не реализованы и не объявляются проверенными. App schema intentionally empty, migration.alembic_version — техническая таблица. Защищённый банковский deployment, TLS, restore RPO/RTO и достижение NFR остаются следующими фазами. Shannon scan не запускался: web application/HTTP target в этом шаге отсутствует; использование одноимённого WSL-дистрибутива не является scan. Предпочтения владельца unslop/Shannon сохранены в AGENTS для соответствующих этапов.

Следующий шаг 0.4 не начат. Идентификатор commit определяется по git history этой записи и сообщается в итоговом ответе.
