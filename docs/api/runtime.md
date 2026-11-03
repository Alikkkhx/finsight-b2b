**Локальный FastAPI runtime — шаг 0.4**

**Текущий полный runtime 0.9:** [run](../run.md), [ADR-0015](../decisions/0015-compose-ci-readiness.md), [результаты](../validation/step-0.9.md). Ready требует PostgreSQL/Redis/S3; lifespan владеет всеми клиентами. В base Compose API не публикуется на host, web использует private api:8000. Команды host debug ниже сохраняют loopback и не заменяют полную интеграцию: для статуса ready нужны все три доступных сервиса и credential files.

Реализован HTTP foundation: application factory, проверяемые настройки, lifespan, health probes, ошибки и безопасные JSON logs. Предметные modules/auth/analytics ещё не реализованы. Результаты: [step-0.4](../validation/step-0.4.md); решения: [ADR-0010](../decisions/0010-api-runtime.md).

Версии: FastAPI **0.162.0**, Pydantic **2.14.2**, pydantic-settings **2.16.2**, Uvicorn **0.54.0**. Для TestClient используется HTTPX2 **2.16.0**, как требует текущий поддерживаемый путь Starlette; разрешённая lockfile версия Starlette — **1.10.0**. Устанавливаются точные root/API manifests и uv.lock, без FastAPI/Uvicorn standard/all extras. [Lifespan](https://fastapi.tiangolo.com/advanced/events/), [обработка ошибок](https://fastapi.tiangolo.com/tutorial/handling-errors/), [Starlette TestClient](https://starlette.dev/testclient/).

**Запуск.** Подготовьте инструменты по [development](../development.md), credential files и PostgreSQL по [database](../database.md). Для host-side API нужен loopback Compose override. На текущей Windows-машине используется рабочий Docker Engine в WSL Shannon; дистрибутив и project name сохраняются в Compose-командах соответствующего окружения. После этого из корня checkout:

```text
uv sync --locked --all-packages
pnpm dev:api
```

Эквивалентная команда, проверенная на реальном процессе: `uv run --locked --directory apps/api python -m app`. Server слушает `http://127.0.0.1:8000` по умолчанию; Ctrl+C завершает работу. Логи — stderr в JSON lines. Для поддерживаемого запуска используйте этот entry point: он отключает raw Uvicorn access logs, proxy-header trust и Server header, настраивает единый безопасный formatter. Произвольный внешний запуск uvicorn с другой logging configuration не наследует эти гарантии автоматически.

**Настройки environment.** `.env.example` перечисляет опции, но Python не загружает .env автоматически. Значения экспортируются в текущий процесс; Settings immutable и валидируются Pydantic. DB настройки едины для Alembic и API через DatabaseSettings/database_url; credentials читаются из отдельных файлов, не из URL в конфигурации.

| Опция | Значение по умолчанию / ограничение |
|---|---|
| FINSIGHT_ENVIRONMENT | development; поддерживаются только development/test |
| FINSIGHT_API_HOST | 127.0.0.1; допускается также ::1, остальные bind адреса пока отклоняются |
| FINSIGHT_API_PORT | 8000, integer 1…65535 |
| FINSIGHT_LOG_LEVEL | INFO; также WARNING/ERROR, без DEBUG dumps |
| FINSIGHT_DB_HOST / PORT / NAME | 127.0.0.1 / 55432 / finsight; валидируются длины и диапазон порта |
| FINSIGHT_DB_SECRET_DIR | .local/db относительно repository root; runtime читает только runtime-password |

Пример PowerShell: `$env:FINSIGHT_API_PORT = '8001'`; POSIX: `export FINSIGHT_API_PORT=8001`. Менять runtime role через environment нельзя. Production/staging deployment profile, внешний bind и auth/secrets для него ещё не введены и не объявляются готовыми. Подмена environment на production отклоняется, а не переключает приложение в фиктивный production mode.

Import app.main не читает password files и не открывает БД. В lifespan проверяется наличие корректного runtime credential file, создаётся ограниченный probe engine и закрывается при завершении. Миграции/create_all, seed и reset на startup не выполняются. Неправильная конфигурация или отсутствующий file останавливают startup с безопасным кодом. Временно недоступная БД не останавливает процесс: это состояние readiness, доступное через HTTP.

**Текущие HTTP contracts.**

| Запрос | Результат |
|---|---|
| GET /health/live | 200 `{"status":"alive"}`; не требует работающей БД |
| GET /health/ready | 200 `{"status":"ready","checks":{"postgresql":"up"}}` после реального запроса |
| GET /health/ready при отказе DB/permissions | 503 unified error, code DEPENDENCY_UNAVAILABLE, details [postgresql_unavailable] |
| GET /api/v1/openapi.json | JSON schema только существующих health endpoints и error models |
| Неизвестный путь / неподдерживаемый метод | 404 NOT_FOUND / 405 METHOD_NOT_ALLOWED |
| Request validation / неожиданная ошибка | 422 VALIDATION_ERROR / 500 INTERNAL_ERROR |

Health endpoints находятся вне /api/v1 согласно ТЗ. /docs и /redoc отключены; UI не добавлен. В шаге 0.5 создан [OpenAPI → TypeScript pipeline](contracts.md) для этих endpoints: offline export, generated types/client, drift check и live smoke. Response metadata уточняет обязательные serialized fields и headers; HTTP поведение этого документа сохранено.

Каждый app HTTP response имеет X-Request-ID (новый server-generated UUID, входное значение не доверяется) и Cache-Control: no-store. Ошибка имеет поля `code`, `message`, `request_id`, `details`; request_id совпадает с header, details — список безопасных кодов-строк. Сообщения фиксированы; данные из exception.detail, validation input/body и произвольные exception headers не возвращаются. В 405 сохраняется протокольный Allow. Детальные domain validation contracts будут добавляться вместе с реальными inputs соответствующих модулей.

Синхронный PostgreSQL probe выполняется через sync route в thread pool, не блокирует ASGI event loop. Используется роль finsight_runtime; проверяется current_user и отсутствие SUPERUSER/BYPASSRLS. Engine имеет pool_size=2/max_overflow=0, pool_timeout=1 s, connect_timeout=3 s и server statement/lock timeout 1 s. Это отдельный технический probe engine; его ограничения не являются политикой для будущих финансовых calculations. Полный end-to-end SLA и blackhole network behavior ещё не измерялись. После восстановления DB pool восстанавливает readiness без рестарта API.

**Логи и ошибки.** В app request logs только UTC timestamp, level, event, server request_id, разрешённый HTTP method, registered route template/unmatched, status и duration. Raw path, query, client IP, body, headers, cookies, SQL parameters и str(exception) не записываются. JSON formatter не использует произвольные library messages/args/traceback; внешние server events имеют только timestamp/level/event. Для оператора остаются фиксированные event/code и request_id; защищённый расширенный diagnostics sink в этом шаге не заявлен.

Unhandled HTTP exceptions до отправки headers превращаются в безопасный 500; ответ не зависит от debug mode (он выключен). Уже начатый streaming response нельзя переписать в новый JSON: соединение обрывается безопасной ошибкой. Ошибки HTTP parser/ограничений admission самого ASGI server находятся до приложения и не гарантируют app error envelope. Проверка этих технических ограничений не означает готовую банковскую безопасность или frontend/backend auth.

**Проверки из корня.**

```text
pnpm check:api
pnpm check:db
pnpm check:api-db
uv run --locked pytest -q -W error
pnpm check
```

check:api не требует БД; использует временные credential files и настоящий ASGI stack для ошибок/lifespan. check:db — существующие 16 real PostgreSQL cases; check:api-db — real readiness/role/schema assertion. Полный набор требует запущенную выделенную dev/test БД. Live HTTP smoke дополнительно проверяет отдельный процесс, неверный startup, 200→503→200 при остановке/старте DB с неизменным API process, реальные JSON logs и отсутствие private inputs. Конкретные наблюдения записаны в step-0.4, а не выдаются за свойства ещё не реализованных функций.
