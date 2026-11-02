**ADR-0007 — Объектное хранилище, отчёты и демо-контур**

Статус: принято для демо. Дата: 01.11.2026. Storage foundation реализована в 0.8 с уточнением [ADR-0014](0014-private-object-storage.md); PDF/pilot deployment остаются запланированными. Требования: [ТЗ §2](../TECHNICAL_SPEC.md#section-2), [§14–17](../TECHNICAL_SPEC.md#section-14).

Контекст: оригиналы файлов и PDF должны оставаться приватными и воспроизводимыми. Первый запуск — локальный synthetic demo; банковский production profile ещё не согласован.

Решение: S3 adapter и SeaweedFS single-node в Compose, credentials только серверу, private bucket, непубличные admin/внутренние ports. Обязательные acceptance operations: authenticated Put/Get/Head/Delete и anonymous denial. Конкретный image version/digest закрепляется после проверки в соответствующем шаге Phase 0.

PDF — server-owned escaped HTML, локальные fonts/SVG и Chromium/Playwright в worker без внешнего network fetch. Сохраняются готовый объект/checksum/template version/run/classification; повторный download проверяет текущие permissions. Regeneration создаёт отдельную версию, не обещает byte-identical новый render.

Альтернативы: local paths в бизнес-коде привязали бы приложение к конкретному host; public bucket нарушил бы доступ; render из mutable latest изменял бы исторический отчёт. MinIO community из первоначального предложения заменён после сообщения об архивировании. S3 interface сохраняет возможность другого согласованного backend. [MinIO](https://github.com/minio/minio), [SeaweedFS](https://github.com/seaweedfs/seaweedfs).

Последствия: нужно бэкапить и БД, и объекты согласованно, контролировать orphan cleanup/retention и auth на downloads. Single-node demo не имеет HA/SLA. Pilot profile отдельно требует TLS/encryption, approved perimeter, restore drill и требований банка. Выбор SeaweedFS для демо не подтверждает его банковскую пригодность.

Проверки: private storage, browser rendering без внешних ресурсов, кириллица/числа/PDF checksum, aggregate/customer_detail permissions, восстановление объектов по references БД. Пересмотр — по результатам реальных S3 compatibility/security checks или требованиям пилота.
