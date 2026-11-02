**Шаг 0.7 — Redis/Celery integration**

Дата: 02.11.2026. Основание: явное указание владельца «к 0.7 приступаем». Граница: shared backend worker, private Redis и technical probe, без business jobs/API или следующего 0.8. Требования: часть FS-026, FS-002/FS-025 и процесс FS-029. Решение: [ADR-0013](../decisions/0013-system-queue.md), команды: [queue](../queue.md).

Статус: проверки реализованного объёма пройдены. Следующий шаг не начат.

Изменения: app/workers factory/config/diagnostic CLI, file credentials и Redis ACL initializer, shared backend Dockerfile/runtime/checks targets, private Redis/worker Compose и host override, queue tests, safe logging events, manifests/uv.lock и согласованная документация. HTTP/OpenAPI и web source не менялись; ни одного business endpoint/job/table не добавлено.

| Проверка | Фактический результат |
|---|---|
| uv run --locked pytest -q -W error | 60 passed на Windows/Python 3.14.10 с реальной PostgreSQL; включает прежние 49 backend cases и 11 queue unit cases |
| Linux checks image: pytest apps/api/tests/integration/redis_queue.py | 4 passed на настоящих Redis/Linux prefork worker: default/wrong AUTH denial, admin/foreign-key denial, real result/TTL и oversized request rejection |
| Linux checks image: pytest apps/api/tests/test_queue.py | 11 passed; повторены config/JSON/credentials/polling cases на поддерживаемой платформе, проверен POSIX private secret directory |
| pnpm check | Toolchain, strict TS, Ruff, документы, OpenAPI drift/build/consumer, 3 contracts + 7 web Node tests и 11 queue tests passed; после усиления MIME-проверки queue cases повторены |
| docker compose build worker / --profile checks build queue-check | Оба target построены из того же backend/uv.lock; third-party image digests закреплены, runtime без pytest/Ruff, процесс UID 10001 |
| docker compose config / inspect | Base Redis/worker не имеют host ports, queue network internal; worker read-only, cap_drop ALL, memory 512 MiB, отдельный private network, без DB credential mounts |
| Настоящий Linux round-trip | Completed с matching probe_id, worker identity и PID child; eager/memory transport не использовался |
| Worker stop + Redis normal stop/start | Submit при остановленном worker не стал успехом; wait вернул RESULT_TIMEOUT, затем тот же ID выполнен после восстановления; AOF/volume сохранены |
| Redis stop при работающем worker | broker-check завершился QUEUE_UNAVAILABLE менее чем за 15 s без raw exception/секретов; после восстановления probe выполнена, worker State.StartedAt не изменился |
| Missing credential file | CONFIGURATION_INVALID до отправки задачи; secret value в stdout/stderr не появился |
| Logs/confidentiality | Проверены actual worker JSON events, CLI diagnostic и отсутствие значений локальных паролей. Единственная non-JSON строка — фиксированный Celery warm-shutdown marker; произвольные строки не игнорировались |
| uv lock --check / uv sync --locked --all-packages / uv pip check | Lock актуален, 46 host packages совместимы |
| pnpm install --frozen-lockfile | Manifest/lock согласованы, JS dependencies не менялись |
| pip-audit 2.10.1 по полному non-dev export всех workspace packages | Проверены 37 runtime packages, 0 known advisories. Empty root-only export не засчитан; использован --all-packages и проверен непустой список |
| pnpm audit --json | 0 reported vulnerabilities, 285 dependencies |
| Финальная проверка документов / diff | 972 проверки, 0 failures; git diff --check без ошибок |
| Остановка тестового окружения | Worker, Redis и PostgreSQL остановлены с exit 0; named volumes и существующие credentials сохранены |

Runtime/outage команды выполнялись через Docker Engine в WSL distro Shannon, project finsight-step03; это не Shannon pentest. Проверочный profile использует отдельный краткоживущий Linux container, без Docker socket или bank data. CLI submit/wait не является авторитетным job API: неизвестный/истёкший ID может оставаться PENDING до deadline.

Исправления по результатам проверки:

- Redis-py 8.1.0 привёл resolver к pre-release Kombu 5.7.0rc1; закреплены стабильные Celery 5.6.3, Kombu 5.6.2 и redis-py 6.4.0. Транзитивная tzdata стала 2026.4; итоговый lock проверен regression suite и audit.
- Исправлены YAML quoting для tmpfs options и hostname прямого app.Worker запуска; без этого контейнер не стартовал/identity не соответствовала health policy.
- Redis oversized bulk может возвращать protocol ResponseError с закрытием writer socket; negative test проверяет отказ и отсутствие key через независимое соединение, а не ослабляет лимит.
- Polling восстанавливает transient connection/timeout только до deadline и не публикует задачу повторно; authentication error не ретраится. Добавлены отдельные regression cases, expiry technical probe увеличен до 120 s для bounded restart window.
- После Redis restart Windows→WSL localhost forwarding принимал TCP без ответа даже на native Redis PING; внутри Linux private network Redis/worker продолжали работать. Live suite перенесён в Linux checks profile, public bind/AUTH не ослаблены. Неудачные host-side outage прогоны не засчитаны успешными.
- Celery signal handler печатает фиксированную warm-shutdown строку вне logging; она явно учтена и документирована. Остальные worker records валидированы как JSON с allowlisted fields. Docker exec diagnostic проверяется отдельно от PID1 container log.
- Первичная загрузка Redis image прервалась connection reset, повторный pull того же digest прошёл. Docker build заново не скачивает зависимости при обычном изменении app source. Checks target не устанавливает не нужный ему Ruff; обязательный host lint выполнен.

Ограничения: technical probe не доказывает business idempotency, tenant/branch enforcement, exactly-once, аварийную потерю питания или банковский SLA. Redis AOF everysec не заменяет PostgreSQL outbox/jobs Phase 2. Проверены Linux worker и Windows backend tooling; native Windows Celery worker не поддерживается. Docker Desktop/host forwarding в этой среде не объявляются исправленными. Audit библиотек не является OS image scan/pentest; финальный Shannon прогон полного продукта остаётся последующей обязательной приёмкой. 0.8 не начат.
