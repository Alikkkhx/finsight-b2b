**Шаг 0.8 — приватное S3 хранилище**

Дата: 02.11.2026. Разрешение владельца: «начинаем тогда 0.8». Граница: SeaweedFS/private S3 adapter и технические операции, без upload/download business API, domain tables, CI или общего запуска 0.9. Требования: часть FS-002/FS-025 и процесс FS-029. Решение: [ADR-0014](../decisions/0014-private-object-storage.md), инструкции: [storage](../storage.md).

Статус: обязательные проверки реализованного объёма пройдены. Следующий 0.9 не начат.

Изменены app/storage (config, typed keys/metadata, SDK adapter, diagnostic CLI), storage initializer, safe log events и test redaction; добавлены offline/Linux live tests. Compose получил storage-core/storage-s3/storage-check, private network/volume/secrets и TCP proxy config. Обновлены backend manifest/uv.lock, Docker build cache/ignore, команды и документация. HTTP/OpenAPI, web source и предметные таблицы не менялись.

| Проверка | Фактический результат |
|---|---|
| uv run --locked pytest -q -W error | 77 passed за 274.35 s на Windows/Python 3.14.10 с реальной PostgreSQL: прежние 60 и новые 17 storage cases |
| pnpm check | Toolchain, strict TS, Ruff/format 81 файлов, документы, OpenAPI drift/client build/types, 3 contracts + 7 web Node tests, 11 queue + 17 storage tests passed |
| Linux storage-check default suite | 14 passed за 3.63 s на настоящем SeaweedFS: probe, empty и ровно 25 MiB, streamed round-trip, conditional conflict, bad transport MD5, anonymous GET/HEAD/LIST/PUT/DELETE, wrong signature, policy mutation/foreign bucket denial, corruption/size и closed ports |
| Linux storage-check: pytest apps/api/tests/test_storage.py | 17 passed за 1.83 s; config/keys/error mapping/integrity/limits и POSIX initializer permissions |
| Linux queue-check default suite | 4 passed за 0.90 s на настоящих Redis/Linux worker с итоговым общим lockfile |
| Linux queue-check: pytest apps/api/tests/test_queue.py | 11 passed за 1.17 s с итоговым общим lockfile |
| Docker runtime/checks builds | Оба target построены; последующая cached rebuild прошла за 8.47 s. Runtime UID 10001/Python 3.14.10, boto3/botocore 1.43.123; pytest/Ruff, .local и app bytecode отсутствуют |
| Версии server/proxy и config | SeaweedFS 4.51 ffa87c25f linux amd64; HAProxy 3.2.26-3e0f11a, config check exit 0. Оба third-party images закреплены digest |
| Actual network/permissions inspection | Core UID 1000; nonroot core/proxy, read-only FS, cap_drop ALL, bounded memory, no host bindings. Только TCP 8333 доступен клиенту, остальные listeners на loopback; proxy не получает secret mounts |
| Normal stop + force-recreate storage-core/storage-s3 | Прежде сохранённый unique technical object прочитан с теми же bytes/SHA-256 из прежнего named volume. Собственный объект после проверки удалён |
| Stop proxy + CLI check + recovery | CLI returned failed/STORAGE_UNAVAILABLE, exit 2; весь проверочный container run занял 4.632 s. После старта proxy полный probe completed |
| Missing credential file | CONFIGURATION_INVALID/exit 2 до SDK request, без AWS credential discovery fallback |
| Logs/credentials | Actual core/proxy logs и diagnostic stdout/stderr проверены на локальные SDK/DB/queue credential values; значений не обнаружено. App CLI uses allowlisted JSON, third-party startup logs не объявляются JSON |
| Initializer повторно / Windows ACL | Значения credentials/config сохранены без ротации. Actual private directory ACL допускает owner/SYSTEM/Administrators; broad user grants отсутствуют |
| uv lock --check / uv pip check | Lock актуален, 52 установленных host packages совместимы; shared dateutil version учтена регрессией |
| pnpm install --frozen-lockfile | Manifest/lock согласованы, JS dependency tree не изменился |
| pip-audit по uv export --all-packages --no-dev | Непустой список 43 runtime packages, 0 known advisories |
| pnpm audit --json | 0 reported vulnerabilities, 285 dependencies |
| Финальная документация / diff | 1051 проверка, 0 failures; git diff --check без ошибок |
| Остановка своего тестового окружения | Worker/PostgreSQL/Redis/storage-core/storage-s3 завершены с exit 0; три named data volumes и прежние credentials сохранены |

Docker команды выполнялись через WSL distro Shannon, project finsight-step03; это не Shannon pentest. Основные воспроизводимые команды — [storage](../storage.md). Проверки stop/recreate/outage выполнялись только на своём synthetic dev node; Docker socket в проверочные контейнеры не монтировался. Data volumes и существующие пароли не сбрасывались.

Исправления по результатам проверок:

- Прямой S3 gateway выставил wildcard gRPC 18333: port.grpc=0 означает вычисляемый порт, не отключение. После проверки исходника и netstat все SeaweedFS listeners перенесены на loopback; TCP-only HAProxy оставляет клиенту 8333. Проверены actual listeners и отрицательные подключения к HTTP/gRPC/Admin/WebDAV/Iceberg/Lance/debug ports.
- Первичная Docker-сборка завершилась network timeout скачивания anyio при 30 s. Добавлены bounded 120 s timeout, concurrency 4 и locked BuildKit uv cache, без ослабления TLS/lock hashes; повторная сборка прошла. Host SDK download также занял около 12 минут. Зависимый Compose startup затем выполнялся после успешного initializer, а не до появления secret files.
- SDK требует python-dateutil <3: resolver выбрал 2.9.0.post0 вместо прежней 4.0.0; совместимость подтверждена полным backend/queue regression и audit. Не создавался отдельный набор зависимостей для worker.
- Тест закрытия StreamingBody первоначально проверял wrapper.closed, который не отражает закрытие underlying stream в этом SDK; проверка исправлена на actual raw stream.closed и сохранена для success/integrity failure. Raw boto3 clients в live tests закрываются через contextlib.closing, а не несуществующий client context manager.
- GetBucketPolicy использует Read и возвращает NoSuchBucketPolicy/404 при отсутствующей политике; это не administrative denial. Негативная проверка использует DeleteBucketPolicy: фактический AccessDenied/403; текущая политика отсутствует и data objects не затрагиваются. Неверная подпись и foreign-bucket LIST также дали 403.
- Docker context отдельно исключает __pycache__/pyc, несмотря на allowlist app/tests; runtime image проверен после rebuild. Исправлены lint/format/EOF замечания, затем повторены затронутые проверки.

Ограничения: это local synthetic single-node foundation без HA/SLA/TLS/банковского encryption perimeter. Normal container recreation не доказывает power-loss/disaster recovery или полный backup/restore. Нет business upload/download API, parser/antivirus/ZIP checks, retention jobs, PDF, tenant/branch ownership checks или presigned URLs; namespace не является авторизацией. SHA-256 metadata не заменяет будущую lineage/checksum запись БД и защиту от администратора storage. HTTP readiness остаётся PostgreSQL-only; подключение всех обязательных capabilities относится к 0.9. Dependency audit не является OS image scan или pentest; финальный Shannon scan полного продукта остаётся Phase 7. 0.9 не начат.
