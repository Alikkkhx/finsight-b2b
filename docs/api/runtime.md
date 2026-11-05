**Локальный FastAPI runtime — шаг 0.4**

**Текущий полный runtime 0.9:** [run](../run.md), [ADR-0015](../decisions/0015-compose-ci-readiness.md), [результаты](../validation/step-0.9.md). Ready требует PostgreSQL/Redis/S3; lifespan владеет всеми клиентами. В base Compose API не публикуется на host, web использует private api:8000. Команды host debug ниже сохраняют loopback и не заменяют полную интеграцию: для статуса ready нужны все три доступных сервиса и credential files.

Реализованы HTTP/health foundation и private backend [аутентификация 1.7](../auth-http.md): login/csrf/refresh/logout/me, cookies/CSRF, credential verification и durable admission. Публичная маршрутизация сайта/форма и analytics отсутствуют. История foundation: [step-0.4](../validation/step-0.4.md); текущая [приёмка 1.7](../validation/step-1.7.md).

Версии: FastAPI **0.162.0**, Pydantic **2.14.2**, pydantic-settings **2.16.2**, Uvicorn **0.54.0**. Для TestClient используется HTTPX2 **2.16.0**, как требует текущий поддерживаемый путь Starlette; разрешённая lockfile версия Starlette — **1.10.0**. Устанавливаются точные root/API manifests и uv.lock, без FastAPI/Uvicorn standard/all extras. [Lifespan](https://fastapi.tiangolo.com/advanced/events/), [обработка ошибок](https://fastapi.tiangolo.com/tutorial/handling-errors/), [Starlette TestClient](https://starlette.dev/testclient/).

**Запуск.** Для полной системы используйте [run](../run.md). Host entry point ниже предназначен для отладки live/errors, а не заменяет private Compose runtime. Подготовьте инструменты по [development](../development.md), все credential files и при необходимости DB/Redis loopback override. S3 endpoint `seaweedfs:8333` доступен только внутри Compose: host API по умолчанию не сможет подтвердить S3 и вернёт 503 ready. Не публикуйте storage ports ради обхода этой границы. Из корня checkout:

```text
uv sync --locked --all-packages
uv run --locked python scripts/init_local.py
pnpm dev:api
```

Эквивалентная команда, проверенная на реальном процессе: `uv run --locked --directory apps/api python -m app`. Server слушает `http://127.0.0.1:8000` по умолчанию; Ctrl+C завершает работу. Логи — stderr в JSON lines. Для поддерживаемого запуска используйте этот entry point: он отключает raw Uvicorn access logs, proxy-header trust и Server header, настраивает единый безопасный formatter. Произвольный внешний запуск uvicorn с другой logging configuration не наследует эти гарантии автоматически.

**Настройки environment.** `.env.example` перечисляет опции, но Python не загружает .env автоматически. Значения экспортируются в текущий процесс; Settings immutable и валидируются Pydantic. DB настройки едины для Alembic и API через DatabaseSettings/database_url; credentials читаются из отдельных файлов, не из URL в конфигурации.

| Опция | Значение по умолчанию / ограничение |
|---|---|
| FINSIGHT_ENVIRONMENT | development; поддерживаются только development/test |
| FINSIGHT_RUNTIME_PROFILE | host; compose явно разрешает внутренние service hosts и wildcard API bind |
| FINSIGHT_API_HOST | 127.0.0.1; также ::1; 0.0.0.0 разрешён только при runtime_profile=compose |
| FINSIGHT_API_PORT | 8000, integer 1…65535 |
| FINSIGHT_LOG_LEVEL | INFO; также WARNING/ERROR, без DEBUG dumps |
| FINSIGHT_DB_HOST / PORT / NAME | 127.0.0.1 / 55432 / finsight; валидируются длины и диапазон порта |
| FINSIGHT_DB_SECRET_DIR | .local/db относительно repository root; runtime читает только runtime-password |

Пример PowerShell: `$env:FINSIGHT_API_PORT = '8001'`; POSIX: `export FINSIGHT_API_PORT=8001`. Менять runtime role через environment нельзя. Production/staging deployment profile, внешний bind и auth/secrets для него ещё не введены и не объявляются готовыми. Подмена environment на production отклоняется, а не переключает приложение в фиктивный production mode.

Import app.main не читает credential files и не открывает соединения. Lifespan проверяет DB/queue/S3 files, создаёт ограниченные Engine/Redis/S3 clients и закрывает их при завершении, включая частичный startup. Миграции/create_all, seed и reset API не выполняет; в Compose migrations запускает отдельный one-shot service. Неправильная конфигурация или отсутствующий file останавливают startup с безопасным кодом. Временно недоступная зависимость не останавливает процесс: это состояние readiness, доступное через HTTP.

**Текущие HTTP contracts.**

| Запрос | Результат |
|---|---|
| GET /health/live | 200 `{"status":"alive"}`; не требует работающих data dependencies |
| GET /health/ready | 200 `{"status":"ready","checks":{"postgresql":"up","redis":"up","s3":"up"}}` только после трёх успешных реальных probes |
| GET /health/ready при отказе DB/Redis/S3 | 503 unified error, code DEPENDENCY_UNAVAILABLE; details содержит только неуспешные postgresql_unavailable/redis_unavailable/s3_unavailable |
| GET /api/v1/openapi.json | JSON schema реализованных health и пяти auth операций, DTO, POST CSRF/Origin и cookie security |
| Неизвестный путь / неподдерживаемый метод | 404 NOT_FOUND / 405 METHOD_NOT_ALLOWED |
| Request validation / неожиданная ошибка | 422 VALIDATION_ERROR / 500 INTERNAL_ERROR |

Health endpoints находятся вне /api/v1 согласно ТЗ. API /docs и /redoc отключены; Next status shell существует отдельно. [OpenAPI → TypeScript pipeline](contracts.md) включает offline export, generated types/client, readonly drift check и live smoke. В 0.9 обязательные Redis/S3 checks добавлены одновременно в models, snapshot, client, runtime guards и browser states.

Каждый app HTTP response имеет X-Request-ID (новый server-generated UUID, входное значение не доверяется) и Cache-Control: no-store. Ошибка имеет поля `code`, `message`, `request_id`, `details`; request_id совпадает с header, details — список безопасных кодов-строк. Сообщения фиксированы; данные из exception.detail, validation input/body и произвольные exception headers не возвращаются. В 405 сохраняется протокольный Allow. Детальные domain validation contracts будут добавляться вместе с реальными inputs соответствующих модулей.

Async readiness route параллельно выполняет синхронные PostgreSQL/Redis/S3 probes в thread pool, не блокируя ASGI event loop. SQL использует finsight_runtime и проверяет current_user без SUPERUSER/BYPASSRLS. Engine имеет pool_size=2/max_overflow=0, pool_timeout=1 s, connect_timeout=3 s и statement/lock timeout 1 s. Redis PING имеет connect/read timeout 2 s без retries; S3 HeadBucket использует bounded SDK timeouts по [storage](../storage.md). Эти параметры не являются будущим financial SLA. Полный end-to-end SLA и blackhole network behavior ещё не измерялись. Восстановление зависимостей проверяется без рестарта API.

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

check:api не требует работающих зависимостей: использует временные credential files и настоящий ASGI stack для ошибок/lifespan. check:db — 16 real PostgreSQL cases; check:api-db — узкая реальная SQL role probe/schema assertion. Полный backend набор требует выделенную dev/test БД; текущий поддерживаемый путь — `stack.py check`. Actual HTTP, тройной readiness и stop/recovery DB/Redis/S3/API проверяет `verify_stack.py` по run. Исторические проверки 0.4 сохранены в отдельном журнале и не заменяют текущую интеграцию.

Auth settings: FINSIGHT_SESSION_KEY_FILE (file-only), FINSIGHT_AUTH_PUBLIC_ORIGIN (canonical exact origin), FINSIGHT_AUTH_INSECURE_LOCAL (false по умолчанию, true только loopback development/test). Private Compose задаёт явное HTTP исключение; подробные protocol limits/cookies/error/DB grants и проверка browser — [HTTP auth](../auth-http.md). Нельзя открывать private API или доверять X-Forwarded-For ради логина через frontend.
