**ADR-0011 — единый контракт FastAPI и TypeScript**

Статус: принято в шаге 0.5. Дата: 02.11.2026. Требование: FS-022, процесс FS-029; [ТЗ §12](../TECHNICAL_SPEC.md#section-12). Реализация и проверки: [contracts](../api/contracts.md), [step-0.5](../validation/step-0.5.md).

Контекст: перед Next.js shell нужен воспроизводимый клиент существующего health API. Ручная копия DTO расходится с backend; генерация из работающего URL требует server/credentials и может зависеть от локальных настроек.

Решение: экспортировать canonical OpenAPI из app factory с валидируемыми export-only настройками без operator sources/lifespan/I/O. Генерировать paths/components/operations через openapi-typescript, использовать openapi-fetch как небольшой typed transport. FastAPI остаётся владельцем DTO. JSON и TS коммитятся, build dist создаётся локально; read-only check сравнивает результаты с действующим backend и блокирует drift. Внешние refs запрещены. Response metadata описывает всегда сериализуемые поля и correlation headers.

Альтернативы: ручные interfaces создают вторую копию контракта. Большой SDK/собственный HTTP framework добавляет лишний код для двух GET routes. Один snapshot без сравнения с backend не обнаруживает устаревание. Глобальное понижение TypeScript и отключение peer/declaration checking скрыли бы несовместимость tooling вместо её ограничения workspace.

Последствия: build contracts обязателен перед workspace import; будущая web-команда учитывает порядок. Static types не заменяют runtime validation недоверенного JSON и backend permission checks. Клиент не хранит токены, не реализует преждевременные auth/retries и не выполняет расчёты. Генератор/build использует peer-compatible TS 5.9.3, потребитель проверяется корневым TS 6.0.3. Version-scoped Redocly packaging/security fixes и их пересмотр записаны в contracts; lockfile включает hashes пакетов и патча.

Проверки: независимость экспорта от environment/secrets/БД, byte-identical regeneration, сравнение экспортируемой и served схем, положительные и отрицательные TypeScript cases, HTTP success/503 и network rejection, read-only drift failures (schema/types/backend/missing output), strict build без skipLibCheck, dependency regression/audit и frozen install в чистой копии. Built workspace client проверяется на реальном FastAPI/PostgreSQL с отказом/восстановлением БД без перезапуска API. Будущие auth/financial endpoints в шаг не входят.
