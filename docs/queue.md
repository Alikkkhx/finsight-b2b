**Системная очередь и хранение заданий**

**Хранение заданий 2.5.** PostgreSQL хранит задания `parse_file`, попытки и события outbox в `app.jobs`, `app.job_attempts` и `app.outbox_events`. Внутренний сервис сохраняет задание с конкретной версией CSV, событие `job.requested` и аудит в одной авторизованной транзакции. Повтор с тем же серверным идентификатором и параметрами использует сохранённое задание. Через `GET /api/v1/jobs/{job_id}` текущий владелец задания или администратор организации с `data:import` и доступом к филиалу видит статус и сохранённые попытки. [ADR-0030](decisions/0030-durable-job-storage.md) · [Контракт статуса](api/jobs.md) · [Приёмка 2.5](validation/step-2.5.md).

**Исполнение и восстановление 2.6.** Ревизия `0012` добавляет закрытое расписание `app.job_routes`. `job-dispatcher` использует общий backend image, только сети и секреты PostgreSQL и Redis и читает не более 16 готовых записей за выборку. В Celery отправляется UUID задания. Диспетчер прекращает отправку при 16 ожидающих сообщениях в Redis и повторяет проверку по расписанию PostgreSQL. После ошибки отправки запись становится доступной для следующей публикации через 3 с. Если после принятия сообщения брокером задание остаётся в очереди, запись снова становится доступной через 30 с.

Воркер закрепляет за собой попытку на 45 с и проверяет доступ инициатора до чтения S3 и до фиксации результата. Разбор использует общий CSV-парсер с проверкой целостности оригинала. В результате сохраняются только число строк и число столбцов. Просроченную попытку завершает диспетчер, а её запоздавший результат отклоняет PostgreSQL. Повтор допускается для `SOURCE_UNAVAILABLE` и `PROCESSING_TIMEOUT`, всего до трёх попыток с задержками до 2 и 4 с со случайным разбросом. Остальные ошибки завершают задание. GET статуса сохраняет прежний контракт. С шага 2.7 загрузка автоматически ставит задание и возвращает его идентификатор. [Контракт загрузки](api/dataset-uploads.md). [ADR-0031](decisions/0031-parse-job-execution.md) · [Приёмка 2.6](validation/step-2.6.md).

**Транспорт 0.7 и общий запуск 0.9.** Перед раздельными командами ниже выполнить init_local.py, чтобы существовали все credential files. Worker получает runtime DB/S3 mounts и private networks из общего Compose и использует общий набор backend dependencies. Migrate/S3/DB dependencies стартуют вместе с worker, API/web для отдельной queue probe по-прежнему не нужны. [Общий запуск](run.md).

Техническая интеграция Redis/Celery: одна задача проверяет реальный путь producer → Redis → Linux worker → result backend. Она не импортирует данные, не выполняет банковские расчёты и не создаёт долговечные business jobs. Решение: [ADR-0013](decisions/0013-system-queue.md), фактический статус: [step-0.7](validation/step-0.7.md).

**Подготовка и запуск.** Из корня checkout с инструментами [development](development.md):

```text
uv sync --locked --all-packages
uv run --locked python scripts/init_local_queue.py
docker compose config --quiet
docker compose build worker
docker compose up -d --wait redis worker
docker compose run --rm --no-deps worker python -m app.workers probe
```

Probe должна вернуть completed, тот же probe_id, worker identity и PID реального child. Выполнение происходит в Linux prefork pool; native Windows worker явно отклоняется. API и web менять/запускать для этой проверки не требуется. Redis/Celery не объявляются реализованным ingestion/investigation engine.

На этой машине используется прежний isolated Docker Engine в WSL distro Shannon, так как Desktop недоступен. Это название дистрибутива, а не pentest. Выполнять Docker команды через WSL, сохраняя прежний project name finsight-step03:

```powershell
$repositoryInWsl = (wsl -d Shannon -- wslpath -a (Get-Location).Path).Trim()
wsl -d Shannon --cd $repositoryInWsl -- docker compose -p finsight-step03 up -d --wait redis worker
wsl -d Shannon --cd $repositoryInWsl -- docker compose -p finsight-step03 run --rm --no-deps worker python -m app.workers probe
```

Для host-side integration tests явно добавить -f docker-compose.yml -f infra/docker/compose.host.yaml при up. Только этот override публикует Redis на 127.0.0.1:56379; PostgreSQL override остаётся прежним. Переменная FINSIGHT_REDIS_PORT должна совпадать у Compose и host test process, default 56379. В container используются host redis/port 6379 и secret mount /run/secrets/queue-password. Для host допускаются только literal loopback; production/shared network profile пока отсутствует. При idle shutdown WSL держать активный terminal на время работы по [database](database.md).

Основные live проверки выполняются в Linux private network. На текущем Windows/WSL host после restart Redis внешний localhost forwarding начинал принимать соединение без ответа даже на нативный PING; внутри Docker network Redis/worker работали. Публичный bind для обхода этого не включается. Host override необязателен, для проверки очереди использовать Linux commands/checks ниже.

**Секреты.** init_local_queue.py создаёт .local/queue/queue-password и users.acl, не печатает значения, не меняет существующие пароли/ACL и обнаруживает drift. ACL содержит SHA-256 пароля; default Redis user отключён, application user — finsight_queue. Каталог private 0700; файлы 0444 внутри него позволяют nonroot container читать bind secrets без host UID/chown workaround. Другой host user не должен иметь traversal private directory; на Windows требуется закрытый ACL пользовательского каталога. Local Compose secrets — file mounts, не encrypted vault. CredentialProvider читает пароль только для AUTH; broker/result URL его не содержат. Пароль не передавать через CLI args или .env.

Volumes не удаляются и credentials не ротируются автоматически. При изменении ACL скрипт останавливается вместо молчаливого расширения прав. Обычная остановка: docker compose stop worker redis; возврат: docker compose up -d --wait redis worker с тем же project/volume. Не выполнять down -v. После изменения исходников выполнить docker compose build worker и recreate worker; монтирование исходников поверх runtime image не требуется.

**Контракты и ограничения.** Worker регистрирует `finsight.system.probe.v1` и `finsight.jobs.parse_file.v1` на одной очереди с JSON-сериализацией и выключенным remote control. Обе задачи принимают UUID. Для probe мягкий и жёсткий лимиты составляют 5 и 10 с, сообщение истекает через 120 с, TTL результата составляет 300 с. Для parse_file лимиты составляют 25 и 35 с, диспетчер задаёт срок сообщения 30 с, результат в Redis не сохраняется. Общие настройки транспорта задают visibility 120 с и prefetch 1. Успешная CLI проверка удаляет результат probe. Redis max bulk 1 MiB и query buffer 2 MiB; maxmemory/noeviction и container resource limits не заменяют будущие business quotas.

Broker DB 0/prefix finsight_broker:, result DB 1/prefix finsight_result:. ACL запрещает чужие keys и administrative/destructive commands. Полномочия сотрудника и филиала воркер проверяет в PostgreSQL. AOF everysec может потерять последнюю секунду при жёстком отказе, а доставка допускает повторы. Состояние задания и расписание для восстановления находятся в PostgreSQL.

CLI broker-check подтверждает только аутентифицированный Redis PING. Probe/health требуют реального результата; health дополнительно проверяет identity этого контейнера. RESULT_TIMEOUT означает, что результат не наблюдался до deadline, и не доказывает сам по себе остановку worker. Queue transport errors возвращают безопасные коды без raw exception/password. Логи используют общий allowlisted JSON formatter; task body/result/traceback и произвольные library messages не публикуются. При расследовании отказа сопоставлять status контейнеров, broker-check, probe и lifecycle events.

Submit позволяет получить probe_id без ожидания; wait --probe-id UUID --timeout 15 ожидает именно его, не публикуя повторно. Submitted означает подтверждённую отправку в транспорт, не выполненную задачу. Redis PENDING одинаков для неизвестного, истёкшего и ещё не обработанного probe ID. API статуса 2.5 читает только сохранённые задания PostgreSQL. При transient connection/timeout polling переподключается только до deadline; authentication failures не ретраятся. Deadline ограничивает polling, отдельные network calls дополнительно ограничены socket timeouts. Celery при SIGTERM печатает одну фиксированную строку worker: Warm shutdown (MainProcess) вне logging; она безопасна, но не JSON. Этот известный lifecycle marker допускается отдельно от JSON records, остальные raw строки не игнорируются.

**Проверки.**

```text
pnpm check:queue
docker compose --profile checks build queue-check
pnpm check:queue-live
pnpm check
uv run --locked pytest -q -W error
```

check:queue — offline unit/config/security cases с временными secrets. check:queue-live запускает отдельный Linux queue-check container/profile checks на настоящих Redis/worker, включая AUTH/ACL/oversize rejection и round-trip/result TTL; отсутствие сервисов даёт failure, не skip. Проверочный image использует тот же uv.lock и добавляет dev/test dependencies, исключая только не нужный внутри него Ruff; обязательный lint остаётся pnpm check на host. Runtime image test dependencies не содержит. Для WSL выполнять соответствующий docker compose -p finsight-step03 --profile checks build/run через прежний WSL prefix, а не native Docker Desktop.

Linux live suite транспорта запускает `redis_queue.py` проверочным контейнером. Общая команда `uv run --locked python scripts/stack.py check` дополнительно запускает `jobs_worker.py` с настоящими PostgreSQL, диспетчером, Redis, worker и S3. Для сценариев восстановления тесты воспроизводят потерю публикации и истечение попытки на изолированных данных. Сценарий probe отдельно использует контролируемый stop/start своих сервисов с сохранением volumes и одного probe_id. [Запуск проверок](run.md) · [Приёмка 2.6](validation/step-2.6.md).

Версии: Celery 5.6.3, Kombu 5.6.2, redis-py 6.4.0; Redis server 8.10.3; backend Python 3.14.10 и build uv 0.13.6. Python dependencies имеют один общий uv.lock, bases закреплены digest. С 1.3 Redis использует finsight-redis:dev из [Dockerfile](../infra/docker/redis.Dockerfile): прежний server/base, HTTPS bootstrap и security update apt/libapt 3.0.4; [ADR-0015](decisions/0015-compose-ci-readiness.md). Более новый redis-py 8 потребовал pre-release Kombu, поэтому выбран stable-compatible набор. [Celery platform support](https://docs.celeryq.dev/en/stable/getting-started/introduction.html), [Redis transport/credential provider](https://docs.celeryq.dev/en/stable/getting-started/backends-and-brokers/redis.html), [Redis ACL](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/). Финальная готовность банковского контура этим шагом не заявляется.
