**ADR-0002 — Версии данных и точные расчёты**

Статус: принято для демо. Дата: 01.11.2026. Реализация: запланирована. Требования: [ТЗ §5–8](../TECHNICAL_SPEC.md#section-5).

Контекст: отчёт должен воспроизводиться после исправления импорта или плана. Суммы и проценты не могут зависеть от округлений frontend или изменившегося mutable latest.

Решение: NUMERIC(20,2)/Decimal precision 38, decimal strings в API, согласованное HALF_UP на выходе. Неизменяемые dataset/mapping/definition/target versions; branch release manifest; frozen multi-branch manifest в run. SQL aggregates и registered functions возвращают calculations с источниками. Staging не виден аналитике; validated release публикуется атомарно с проверкой parent revision.

Альтернативы: обновление фактов in place проще хранить, но разрушает старую evidence цепочку. Прямая обработка произвольных файлов моделью не даёт финансовой точности. Отдельный warehouse/event-sourcing стек увеличивает объём без измеренной потребности.

Последствия: больше хранения, metadata и проверок ссылок/retention. Customer keys, loan histories и планы должны согласовываться между выбранными версиями. Branch-scoped факты не объединяются в «последние» строки без manifest. Кеш производен и содержит версии/scope в ключе.

Проверки: rollback, idempotency, concurrent publish, старый run после нового release, Decimal round-trip, обязательные ссылки и две даты customer comparison. Технология dataframe добавляется только после измерения потребности без потери точности. Смена стратегии хранения требует сохранения воспроизводимости опубликованных результатов.
