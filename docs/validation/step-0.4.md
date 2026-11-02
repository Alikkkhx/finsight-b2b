**Шаг 0.4 — FastAPI foundation**

Дата: 02.11.2026. Исходный commit `f8cd14f18e33385e1211a00a77403b8258ddd440`, main совпадал с origin, working tree был чистым. Пользователь разрешил выполнить только 0.4, проверить, исправить и зафиксировать результат. 0.5 не начат.

Статус: критерии шага 0.4 выполнены. Unit/config/HTTP checks, real PostgreSQL integration и отдельный live process/outage smoke пройдены. Программный объём ограничен HTTP foundation; 0.5 не начат.

Реализованы app factory/lifespan, environment-only settings, runtime DB probe, live/ready endpoints, typed errors, per-request UUID и безопасные JSON logs. Версии: FastAPI 0.162.0, Pydantic 2.14.2, pydantic-settings 2.16.2, Uvicorn 0.54.0, test HTTPX2 2.16.0. [Команды и contracts](../api/runtime.md), [ADR-0010](../decisions/0010-api-runtime.md).

Выполнено: uv lock/sync, Ruff, API tests, real database/HTTP integration. Первоначальный HTTPX 0.28.1 вызывал StarletteDeprecationWarning; транспорт заменён на HTTPX2 согласно текущей Starlette, затем полный набор запущен с -W error. Итог: **44 passed**, exit 0, 53.98 s, без предупреждений. После усиления assertions о фактическом dispose/recreation pool повторён затронутый API/API-DB набор: **28 passed**, exit 0, 59.52 s, -W error. Это реальные запуски тестов, не результат одной collection.

Live process проверен через поддерживаемую команду `uv run --locked --directory apps/api python -m app` на Windows; PostgreSQL 18.6 работал в Docker Engine 29.9.2 WSL Shannon, project finsight-step03, с сохранённым volume/credentials 0.3. Временная активная WSL session обеспечивала работу standalone Engine; Docker Desktop для проверок не использовался и его неисправность не объявляется исправленной. Shannon pentest не запускался в рамках этого шага и не объявляется пройденным; итоговая проверка завершённого продукта остаётся отдельным этапом.

**Наблюдаемые проверки.**

| Команда / сценарий | Результат |
|---|---|
| `uv lock --check`, `uv sync --locked --all-packages`, `pnpm install --frozen-lockfile` | Exit 0; manifests/lockfiles согласованы, pnpm-lock не изменён |
| `uv run --locked pytest -q -W error` | 44 passed: config/HTTP/lifespan/logging и PostgreSQL integration |
| API/API-DB повторная проверка с усиленными lifecycle assertions | 28 passed: возвращённые соединения физически закрыты при dispose, engine pool пересоздан |
| Неверный FINSIGHT_API_PORT с private sentinel, отдельный CLI process | Startup отклонён, ненулевой exit; JSON logs имеют configuration_invalid, значение не выведено |
| Отсутствующий runtime credential file, отдельный CLI process | Startup отклонён с безопасным кодом, без пути/credential value/traceback в logs |
| Рабочий отдельный API process | Bind loopback, live=200, ready=200, typed JSON и server-generated request_id |
| Реальный PostgreSQL runtime role | Readiness выполняет запрос finsight_runtime без SUPERUSER/BYPASSRLS; statement timeout 1 s |
| DB/API schema integrity | App schema остаётся пустой; startup не создаёт tables, revisions или data |
| 404/405/422/500 | Единый envelope; заголовок request_id совпадает с body, private exception/validation input не возвращается |
| 12 параллельных live requests в TestClient | 12 отдельных correlation IDs, без смешения контекста |
| Реальная остановка PostgreSQL при работающем Uvicorn | live=200, ready=503 DEPENDENCY_UNAVAILABLE, API process остаётся тем же |
| Повторный запуск PostgreSQL | ready снова 200, API не перезапущен |
| Private marker в raw path/query/Authorization/Cookie/X-Request-ID | В actual JSON logs и HTTP responses marker отсутствует; чужой request ID не используется |
| Actual JSON logs, scan трёх действующих dev credential values | JSONL валиден, ни одного значения в output нет; raw library messages/tracebacks не выводятся |
| OpenAPI JSON | Только /health/live и /health/ready, существующие response/error models; TS generator не создавался |
| `pnpm check`, `uv pip check`, `git diff --check` | TypeScript/toolchain/Ruff/doc checks пройдены; 33 установленных Python packages совместимы |

Live smoke содержит восемь успешно проверенных групп; сводка сохранена локально в work, JSONL — в .local/step04, не в Git. Fault routes для 422/500 существуют только в test fixture, не в рабочем приложении. Реальный процесс использован для startup/network/outage/logging, а не подменён TestClient-ом в этих сценариях. TestClient в остальных cases исполняет настоящий ASGI pipeline; DB acceptance не использует SQLite или fake results.

Для ручного воспроизведения live части: запустить API командой выше, запросить live/ready/OpenAPI на выбранном loopback порте, затем в другой shell выполнить `docker compose ... stop postgres`, повторить live/ready, выполнить `docker compose ... up -d --wait postgres` и повторить ready при неизменном API process. Для WSL все Compose-команды оборачиваются по инструкции database с тем же project name. Ожидаемые статусы указаны в таблице; stdout/stderr процесса проверяется как JSONL без private markers и действующих password values.

Первичный formatter расширен безопасной обработкой неструктурированных event attributes сторонних log records: они игнорируются и не вызывают fallback logging с raw args. Валидируются поля и profile/config; входные данные validation error и exception detail никогда не копируются в error body. Исправления не потребовали auth/business stubs или новых инфраструктурных сервисов.

Ограничения: существуют только local/test profile и технический API. Auth/RBAC, tenant RLS, business modules, frontend, Redis/S3, TLS/production deployment и performance SLA ещё не реализованы/не приняты. Синхронный probe вынесен в thread pool и имеет отдельный pool/timeouts; blackhole network SLA не заявляется. HTTP parser/admission/начатый streaming response находятся за границей app JSON error contract. Финальный Shannon scan готового продукта и UI unslop применяются на соответствующих последующих этапах.

Итоговая проверка документов: 173 structural, 508 link/anchor и 49 numeric assertions — 730 всего, failures пуст. Это отдельные doc/oracle checks. Перед commit просмотрены 31 staged файл, diff --cached --check пройден; staged diff не содержит локальных окружений, logs или фактических generated password values. Проверочные API process, наш PostgreSQL container и WSL keepalive после тестов остановлены; volume/credentials сохранены, reset и ротация в этом шаге не выполнялись.

Идентификатор commit определяется по git history этой записи и сообщается в итоговом ответе. Шаг 0.5 требует нового явного указания владельца.
