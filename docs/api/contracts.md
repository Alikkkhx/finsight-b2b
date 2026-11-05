**OpenAPI → TypeScript — шаг 0.5**

Backend-модели и зарегистрированные маршруты FastAPI определяют контракт. Из них экспортируется [openapi.json](../../packages/contracts/openapi.json), затем генерируется [schema.ts](../../packages/contracts/src/generated/schema.ts). Пакет `@finsight/contracts` предоставляет эти типы и createFinSightClient на базе openapi-fetch. Зарегистрированы health и пять auth операций 1.7 с strict DTO, cookie security и POST CSRF/Origin headers. Будущие финансовые DTO не регистрируются заранее. Решение pipeline: [ADR-0011](../decisions/0011-generated-api-contracts.md), foundation проверки: [step-0.5](../validation/step-0.5.md), текущая [HTTP auth](../auth-http.md).

**Команды из корня checkout.** После установки по [development](../development.md):

```text
uv run --locked --directory apps/api python -m app.export_openapi
pnpm contracts:generate
pnpm contracts:check
pnpm contracts:build
pnpm check:contracts
uv run --locked pytest apps/api/tests/test_openapi_export.py -q -W error
```

Первая команда выводит JSON в stdout и не меняет файлы. Экспорт использует app factory без lifespan, DB connections и чтения credential files. Специальные настройки экспорта проходят обычную валидацию defaults/init, но не читают environment/.env/secret sources: локальный runtime не влияет на публичную схему. Рабочий API продолжает валидировать environment settings.

contracts:generate обновляет два проверяемых файла: openapi.json и src/generated/schema.ts. JSON имеет отсортированные ключи, UTF-8/LF; генерация типов использует фиксированные параметры, без времени и абсолютных путей. Только внутренние `$ref` разрешены: pipeline не загружает внешние схемы. Генератор разбирает и проверяет ссылки OpenAPI через Redocly; это не формальное доказательство всех семантических свойств будущих контрактов.

contracts:check заново экспортирует backend и генерирует оба результата в памяти. Любой drift, включая пропавший файл, даёт ненулевой exit code; команда не исправляет и не создаёт outputs. check:contracts дополнительно собирает ESM/declarations, проверяет strict types tooling/consumer и запускает транспортные и dependency regression tests. Он входит в pnpm check. Требуются установленные Python/JS зависимости, но не API server, Docker, БД или runtime credentials.

contracts:build пишет JS/declarations в игнорируемый dist; это обязательный шаг перед импортом пакета по публичному workspace имени. Generated JSON/TS входят в Git, dist и node_modules — нет. Добавленные в 0.6 dev:web/build:web/check:web сначала собирают contracts; [web](../web.md) использует его на сервере без ручной копии DTO.

**Обновление контракта.** Менять FastAPI models/response metadata вместе с фактической реализацией → pnpm contracts:generate → просмотреть diff обоих generated files → проверки API и pnpm check:contracts → commit кода и контракта вместе. Generated files не редактируются вручную, DTO не дублируются в web. Не запускать генерацию, чтобы молча принять неизвестный drift.

Always-serialized status/details помечены обязательными в OpenAPI; readiness содержит точный объект checks.postgresql. X-Request-ID и Cache-Control описаны в response metadata. Это уточнение схемы существующего ответа, без изменения error envelope и HTTP поведения 0.4. Новые business routes добавляют свои inputs/errors/statuses и независимые contract cases.

**Использование клиента.** Перед использованием собрать пакет; пример в [README workspace](../../packages/contracts/README.md). baseUrl — origin, например http://127.0.0.1:8000, без /api/v1: health routes находятся вне префикса. GET выводит допустимые пути и типы success/error из схемы. Возвращаются data либо error и исходный Response; HTTP 503 не теряет code, details, request_id и status. Сетевая ошибка/abort отклоняет Promise и обрабатывается через try/catch отдельно от HTTP error.

Типизация проверяет код при компиляции; она не валидирует произвольный JSON во время исполнения и не добавляет auth, retries, refresh или хранение токенов. Будущий доступ через cookies и один origin проектируется вместе с identity-функцией. Отрицательные type cases отклоняют неизвестный путь, POST к GET-only endpoint, неподдерживаемое тело и неверный error shape.

**Проверка на настоящем API.** Запустить выделенную dev/test PostgreSQL и pnpm dev:api по [runtime](runtime.md), выполнить pnpm contracts:build, затем в другой PowerShell:

```powershell
$env:FINSIGHT_API_URL = 'http://127.0.0.1:8000'
$env:FINSIGHT_SMOKE_READY = 'up'
pnpm contracts:smoke
```

Smoke допускает только local HTTP origin; выполняет read-only GETs публичным built client и сравнивает served OpenAPI с checked-in JSON. После контролируемой остановки **своей тестовой** PostgreSQL задать FINSIGHT_SMOKE_READY=down и повторить: live=200, ready=503, request_id совпадает с header. Восстановить тот же контейнер без удаления volume, снова выбрать up: ready=200 без перезапуска API. Команда smoke сама не управляет Docker и не останавливает чужие сервисы.

**Закреплённые зависимости.** openapi-typescript 7.13.0, openapi-fetch 0.17.0, Redocly openapi-core 1.34.22. Генератор объявляет peer TypeScript ^5.x: внутри workspace для него и build закреплён 5.9.3; корневой strict consumer проверяется также TypeScript 6.0.3. Peer checking и проверка declarations не выключены.

Redocly публикует declarations со ссылками на свои dev-only packages: version-scoped packageExtensions добавляет @types/js-yaml 4.0.9 и json-schema-to-ts 3.1.1. Его minimatch 5.1.9 попал под [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249); закреплён minimatch 11.0.1 с однострочным [патчем named import](../../patches/@redocly__openapi-core@1.34.22.patch). Регрессия проверяет matching через публичный readFileFromUrl без сети. Это dev tooling; runtime клиента зависит только от openapi-fetch/openapi-typescript-helpers. При обновлении Redocly заново проверить необходимость patch/extensions, API matching, lockfile и audit; не переносить workaround автоматически на другую версию.
