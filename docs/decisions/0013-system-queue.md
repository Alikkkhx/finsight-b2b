**ADR-0013 — Redis/Celery foundation без преждевременных business jobs**

Статус: принято в шаге 0.7. Дата: 02.11.2026. Требования: часть FS-026, FS-002/FS-025 и процесс FS-029. Инструкции: [queue](../queue.md), проверка: [step-0.7](../validation/step-0.7.md).

Контекст: длительные операции позже требуют очереди, но canonical facts, jobs/outbox и permissions ещё не реализованы. Техническая проверка не должна изображать готовый импорт/расследование. Celery не поддерживает native Windows worker, поэтому поддерживаемая среда исполнения — Linux container с тем же backend-кодом и Python 3.14.10.

Решение: Redis с authentication/ACL, AOF и noeviction; отдельная internal queue network, host port только через opt-in loopback override. Celery factory регистрирует только finsight.system.probe.v1; builtin canvas/control задачи исключены, remote control/gossip/events отключены. Только JSON, один prefork child, prefetch=1, soft/hard limits 5/10 s, visibility timeout 120 s, expiry probe 120 s, result TTL 300 s. Task late ACK безопасен для технической probe без бизнес-эффекта, но не доказывает exactly-once.

Redis broker DB 0 и result DB 1 имеют отдельные key prefixes, это транспортная изоляция, не tenant authorization. App ACL ограничивает key/channel namespaces и запрещает administrative/destructive commands. File-backed CredentialProvider передаёт AUTH при соединении; пароль не помещается в broker/result URLs. Локальный secret каталог private 0700, read-only files 0444 доступны nonroot container через bind secrets; Windows использует ACL пользовательского каталога. Runtime image не содержит secrets и dev dependencies, user 10001, read-only filesystem и bounded resources.

Health worker выполняет настоящую задачу и проверяет worker identity, а не Celery eager/memory transport или один PID. Этот профиль рассчитан на один worker с одной технической очередью; масштабирование потребует отдельной health/routing политики. CLI не считает PENDING успехом; таймаут результата не является доказательством единственной причины отказа. Worker/broker состояние проверяется отдельно от текущего PostgreSQL-only HTTP shell; общий readiness пересматривается в 0.9 с обязательными capabilities.

Альтернативы: native Windows/solo скрыли бы неподдерживаемую platform вместо проверки deployment. Fake/eager task не проверяет транспорт. Durable job tables/API/outbox до Phase 2 создавали бы пустую бизнес-архитектуру. Отдельный worker codebase нарушил бы Modular Monolith. RabbitMQ/Kafka/agent frameworks не нужны текущему объёму.

Последствия: Redis AOF everysec уменьшает потерю технической очереди при restart, но не заменяет PostgreSQL ledger/outbox/recovery. Нет business idempotency, authoritative job status, tenant payloads или пользовательского enqueue endpoint. TLS/банковский perimeter, общий Compose/CI и domain workers остаются последующими шагами. Stable версии Celery/Kombu/redis-py и image digests фиксируются вместе с lockfile, pre-release Kombu не используется.

Проверки: реальные AUTH/ACL denials, limits, задача через Redis и Linux prefork worker, queued-task recovery после stop/start worker, Redis outage/reconnect без рестарта worker, safe logs/credentials/image contents, runtime user и read-only/resource/network настройки, unit/backend regressions и проверка зависимостей. Точные результаты фиксируются после выполнения, будущий 0.8 не начинается автоматически.
