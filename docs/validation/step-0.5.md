**Шаг 0.5 — OpenAPI → TypeScript client**

Дата: 02.11.2026. Основание: явное указание владельца «приступаем к 0.5». Граница: контракт существующих live/ready endpoints, генерация и проверка клиента. Requirement IDs: часть FS-022, процесс FS-029. Следующий 0.6 и другие компоненты Phase 0 не реализуются.

**Изменения.** Добавлены backend offline exporter и 5 tests, canonical OpenAPI JSON, generated TypeScript schema, ESM workspace client/build, strict consumer cases, Node tests, read-only drift check и local live smoke. Уточнена OpenAPI metadata обязательных serialized fields и headers без изменения HTTP envelope 0.4. Обновлены manifests/lockfile, [инструкции](../api/contracts.md), README/ТЗ/PLAN/AGENTS/трассировка и [ADR-0011](../decisions/0011-generated-api-contracts.md). Handwritten финансовых DTO и фиктивных endpoints нет.

**Проверки.** Все команды выполняются из корня после установки закреплённых инструментов; подробная подготовка в [development](../development.md). Результаты относятся к текущему объёму, а не к полному MVP.

| Команда / проверка | Фактический результат |
|---|---|
| `uv run --locked pytest apps/api/tests/test_openapi_export.py apps/api/tests/test_api.py -q -W error` | 32 passed; warnings не скрываются, env/credentials independence и served schema equality проверены |
| `uv run --locked pytest apps/api/tests/test_database.py apps/api/tests/test_api_database.py -q -W error` | 17 passed на реальной PostgreSQL; runtime/migrator boundary и readiness сохранены |
| `pnpm check:contracts` | Build/declarations, strict TS 5.9.3 tooling и TS 6.0.3 consumer passed; 3 Node tests passed |
| Повторный `pnpm contracts:generate` | Оба generated files byte-identical |
| Негативные `pnpm contracts:check` | Изменённые JSON и TS, удалённый JSON и временно изменённый backend version отклонены; check ничего не переписал/не создал; после восстановления positive check passed |
| Экспорт с невалидными FINSIGHT settings и отсутствующими credentials | Результат неизменен, работающий API продолжает валидировать собственные settings |
| `pnpm contracts:smoke` на настоящем local API | Built public client: live=200 во всех состояниях, ready=200→503→200 при stop/start PostgreSQL на одном API process; request_id ошибки совпадает с header; served schema равна checked-in JSON |
| Проверка operational logs live прогона | JSON records корректны; событие dependency_unavailable есть; значения локальных credentials отсутствуют |
| `uv lock --check`, `uv pip check` | Lock актуален; 33 Python packages совместимы; Python зависимости шага не менялись |
| `pnpm audit --json` после исправления | 0 reported vulnerabilities, 43 dependencies; это проверка базы advisories, не pentest |
| `pnpm check` в рабочем checkout и чистой копии | Все toolchain/type/Ruff/document/contract checks passed; чистая копия изначально без node_modules/.venv/.local/dist |
| `pnpm install --frozen-lockfile`, `uv sync --locked --all-packages` в чистой копии | Установка завершилась успешно; оба lockfiles побайтно совпадают с исходными после установки/проверок; credentials и server не нужны |
| `git diff --cached --check` и проверка staged diff | Whitespace errors отсутствуют; значения локальных DB credentials, .local/.venv/node_modules/dist в commit не входят |

**Исправления по результатам проверок.**

- OpenAPI раньше допускала отсутствие status/details с defaults, хотя API всегда их сериализует; добавлена точная serialization schema. checks.postgresql теперь описан структурной моделью, headers документированы.
- Генератор требует TS ^5.x: выделен workspace pin 5.9.3 с отдельным root TS 6.0 consumer; peer checks сохранены.
- Опубликованные Redocly declarations ссылались на недоставленные dev-only packages; исправлено version-scoped packageExtensions без skipLibCheck.
- Audit обнаружил moderate minimatch advisory. Закреплена исправленная 11.0.1 и однострочный named-import compatibility patch для Redocly; отдельный test проверяет matching с/без протокола и несовпадающий host через custom transport без сети. [Обоснование и advisory](../api/contracts.md).
- Первый install в чистой копии достиг лимита 300 секунд после копирования 43 packages; этот запуск не засчитан успешным. После выхода исходного installer повторный frozen install завершился с exit 0, затем locked Python sync и полный pnpm check прошли. Для установки использован package cache; воспроизводимость загрузки на машине без cache и скорость внешнего registry отдельно не измерялись.

**Окружение и ограничения.** Использованы закреплённые Windows Node/pnpm/uv/Python и изолированная PostgreSQL 18.6 в прежнем dev/test Compose project finsight-step03. Docker Desktop остаётся недоступен; реальный Docker Engine в WSL distro Shannon использован для DB tests, как в 0.3/0.4. Это имя WSL, а не запуск Shannon pentest. Volumes/пароли не сбрасывались. Тестовый API остановлен после smoke, тестовый PostgreSQL — после DB проверок; файлы/volume сохранены. Общий check в чистой копии успешно завершён уже при остановленной PostgreSQL.

Типы не являются runtime JSON validator. Сетевой отказ отличается от структурной HTTP ошибки. Денежные decimal strings, auth/CSRF/RLS, tenant/branch objects, UI/browser, Redis/worker/S3 и CI ещё не входят в реализованный объём. Финальный продуктовый security scan Shannon не выполнялся на этом infrastructure increment и не объявляется завершённым. Следующий 0.6 требует отдельного указания владельца.
