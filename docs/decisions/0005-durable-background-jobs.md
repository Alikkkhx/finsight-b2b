**ADR-0005 — Надёжные фоновые задания**

Статус: принято для демо. Дата: 01.11.2026. Хранение и чтение статуса реализованы на [шаге 2.5](0030-durable-job-storage.md). Диспетчеризация и выполнение `parse_file` реализованы на [шаге 2.6](0031-parse-job-execution.md). Требования: [ТЗ §12](../TECHNICAL_SPEC.md#section-12), [§16](../TECHNICAL_SPEC.md#section-16).

Контекст: импорт/run/report может длиться дольше HTTP-запроса. Между commit в БД и enqueue есть окно отказа; broker delivery может повторяться.

Решение: jobs, attempts и outbox в PostgreSQL; transaction создаёт job+event вместе с бизнес-записью. Dispatcher с lease публикует минимальный job_id в Redis/Celery; recovery восстанавливает потерянную публикацию. Worker claim, уникальные результаты и атомарная публикация обеспечивают идемпотентный бизнес-эффект. Actor/scope повторно проверяются сервером.

Альтернативы: синхронный импорт блокирует HTTP и плохо отменяется; простой enqueue после commit теряет задания при сбое; Redis-only result backend не сохраняет всю бизнес-историю. Новый брокер не устраняет потребность в идемпотентности.

Последствия: необходимы state machine, leases, recovery, concurrency limits и наблюдаемость. Exactly-once delivery не обещается. Retry только safe transient failures; cancel кооперативный, terminal result публикуется один раз. Domain partial run отличается от succeeded job.

Проверки: crash до/после enqueue, Redis loss, duplicate delivery, worker failure, exhausted retries и cancel/complete race. Технические probes Phase 0 не объявляются готовой реализацией durable jobs Phase 2.
