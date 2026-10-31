**Шаг 0.2 — минимальная структура и зависимости**

Дата: 01.11.2026. Исходный commit: `e406744a9d814ef8f29ca46d47f941081ae6ae45`; main совпадал с origin, working tree был чистым. Разрешено создать минимальный monorepo, настроить зависимости/версии, проверить, исправить и закоммитить. Шаг 0.3 не разрешён этой задачей.

Статус: критерии шага 0.2 выполнены. Установка воспроизведена в отдельной чистой копии исходников без node_modules/.venv; проверки инструментов и документации прошли. Найденные замечания исправлены. Это готовность workspace/tooling, не приложения.

Добавлены private pnpm workspaces web/contracts, uv workspace API, точные pins и реальные lockfiles; конфигурация Git/editor и проверки tooling. Приложений, business endpoints, БД, миграций, Compose и CI нет. Требования: FS-002/FS-022 в части основы контрактов и инструментов, FS-029 в части процесса; app acceptance этих требований остаётся будущей работой.

Версии/воспроизводимые команды: [development](../development.md). Обоснование: [ADR-0008](../decisions/0008-workspace-toolchain.md).

Выявлено и исправлено: системный wrapper pnpm запускал другой Node и не соответствовал exact engines; установка была остановлена. Для проверки выбран локальный pnpm с нужным Node. Из workspace configuration удалены устаревшие параметры packageManagerStrict/packageManagerStrictVersion/managePackageManagerVersions, которые текущий pnpm не поддерживает; обязательные версии контролируются engines/engineStrict и исполняемой проверкой.

Ruff обнаружил порядок импортов и длинные строки в существующем check_documents.py: импорты/формат исправлены без изменения формул и expected values. Проверка документов расширена на workspace README и сверку реестра ADR вместо прежнего жёсткого числа семь. Добавлены проверки приватности JS packages, exact dependencies и согласованности runtime pins. Бизнес-логика не создавалась и не заменялась.

В проверке использован официальный Node Windows x64 archive 24.22.2 с SHA256 `ca1bff5d8ead13c9f2ea404a176db46bd430704d5b5113734049fa365e7799e2`, совпавшим с опубликованным SHASUMS256. Python установлен через uv. Системные Node/Python/pnpm/uv не заменены; PATH выбран для процесса проверки.

**Фактические проверки: Windows x64, PowerShell; Node 24.22.2 / pnpm 11.28.10 / Python 3.14.10 / uv 0.13.6.**

| Команда / сценарий | Результат |
|---|---|
| `uv python install` | Выбрана закреплённая Python 3.14.10 |
| `pnpm install --frozen-lockfile` в чистой копии | Exit 0, установлены три workspace и три внешних JS tooling package |
| `uv lock --check` | Exit 0, manifests соответствуют lock |
| `uv sync --locked --all-packages` в чистой копии | Exit 0, создана новая .venv и установлен Ruff |
| `uv sync --frozen --all-packages` после lock check | Exit 0 |
| `pnpm check` в рабочем checkout и чистой копии | Exit 0: toolchain, strict TypeScript, Ruff lint/format, документы |
| `uv pip check` | Exit 0, конфликтов установленных Python-зависимостей нет |
| `pnpm audit --audit-level high` | Exit 0, registry не сообщил известных уязвимостей JS dependency graph на момент проверки |
| `git check-ignore` для .env/.env.local/.venv/node_modules/generated data | Все перечисленные локальные пути исключены |
| `git diff --check` | Без замечаний |

Итоговая проверка документов дала 143 структурных проверки, 406 проверок ссылок/якорей и 49 численных сверок; 598 всего, failures пуст. Это не тесты приложения. Совместимость Linux, web/API build, БД, миграций, контейнеров, бизнес-сценариев и security integration в этом шаге не проверялась: соответствующей реализации ещё нет. Registry audit не является полным аудитом безопасности, Python runtime или будущих зависимостей.

**Отрицательные проверки в отдельной копии.** Каждое изменение manifest восстановлено из исходных байтов; рабочий checkout не менялся.

| Изменение / команда | Ожидаемый и полученный результат |
|---|---|
| TypeScript 6.0.3 → 6.0.2 без изменения lock; `pnpm install --frozen-lockfile` | Exit 1, OUTDATED_LOCKFILE |
| Ruff 0.17.3 → 0.17.2 без изменения lock; `uv sync --locked --all-packages` | Exit 1, требуется обновление lockfile |
| Node 24.14.1 запускает check-toolchain.ts с правильным pnpm user agent | Exit 1, ожидается Node 24.22.2 |
| uv 0.12.3 выполняет `uv lock --check` | Exit 2, не выполнено required-version ==0.13.6 |
| Восстановленные manifests: `pnpm check:toolchain`, `uv lock --check` | Оба exit 0 |

12 запусков isolated verification, включая четыре ожидаемых отказа, дали ожидаемые результаты. SHA256 обоих lockfiles одинаков до установки, после установки и после отрицательных сценариев:

```text
pnpm-lock.yaml  358fdbf43727a84a0a18cf055e848944990c2861b57fc98e194df84f66fcce84
uv.lock         b7a759f5809ef7a2ec648124aeea2b7d994d3385193afbc7fe38973943e14a00
```

Команды обычной установки/проверок приведены в development; для повторения отрицательных случаев использовать отдельную копию без изменения исходного checkout и не разрешать обновление lock в проверяющих командах. Перед commit просмотрены 36 изменённых/добавленных файлов; `git diff --cached --check` прошёл. Локальных окружений в составе изменений нет, поиск распространённых маркеров credentials/private keys совпадений не дал. Этот поиск не заменяет security review будущего приложения.

Идентификатор финального commit записывается в отчёт задачи и доступен через `git log -1 --format=%H -- docs/validation/step-0.2.md`. К шагу 0.3 перехода нет.
