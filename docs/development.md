**Локальная разработка — шаг 0.2**

Сейчас можно воспроизвести установку инструментов и проверки workspace. Web/API ещё не запускаются. Границы следующих работ: [PLAN](PLAN.md); результат текущей проверки: [step-0.2](validation/step-0.2.md).

| Инструмент | Версия | Фиксация |
|---|---|---|
| Node.js | 24.22.2 | `.node-version`, `package.json` engines и проверка runtime |
| pnpm | 11.28.10 | `packageManager`, engines, `engineStrict` |
| CPython | 3.14.10 | `.python-version`, workspace требует minor 3.14 |
| uv | 0.13.6 | `tool.uv.required-version` в корневом pyproject |
| TypeScript | 6.0.3 | Точная devDependency и pnpm-lock.yaml |
| @types/node | 24.19.2 | Точная devDependency и pnpm-lock.yaml |
| Ruff | 0.17.3 | Точная dev group и uv.lock |

Node 24 выбран из поддерживаемой LTS-линии; Python 3.14 — из поддерживаемой bugfix-линии. Эти решения фиксируют проверенное окружение текущего шага, а не совместимость всех будущих пакетов. [Node releases](https://nodejs.org/en/about/previous-releases), [Python lifecycle](https://devguide.python.org/versions/).

**Подготовка инструментов.** Установите указанные версии Node, pnpm и uv и убедитесь, что именно они выбраны в PATH. Используйте официальный [Node 24.22.2](https://nodejs.org/dist/v24.22.2/), [pnpm 11.28.10](https://www.npmjs.com/package/pnpm/v/11.28.10) и [uv 0.13.6](https://github.com/astral-sh/uv/releases/tag/0.13.6). Node-архив проверяется по опубликованному `SHASUMS256.txt`. Уже установленный Node позволяет установить точный pnpm командой `npm install --global pnpm@11.28.10`; способ установки uv описан в [официальной инструкции](https://docs.astral.sh/uv/getting-started/installation/). Глобальная установка не обязательна: допустимы отдельный каталог инструментов и PATH текущей shell.

Команды из корня checkout одинаковы для PowerShell и shell на Linux; Make не требуется:

```text
node --version
pnpm --version
uv --version
uv python install
pnpm install --frozen-lockfile
uv sync --locked --all-packages
pnpm check
git diff --check
```

`uv python install` использует `.python-version`, `uv sync` создаёт корневую `.venv`; активация не нужна. `uv --version` должен показать 0.13.6. Не заменяйте команды на обычный `pip install` или `npm install` внутри repo: это создало бы другое дерево зависимостей и lockfiles.

На Windows при несовпадении версий проверьте `Get-Command node,pnpm,uv` и фактический вывод `pnpm check:toolchain`. Wrapper pnpm может запускать собственный Node; одного изменения PATH для команды `node` тогда недостаточно. В проверке 0.2 инструменты выбраны локально, без замены системных установок.

**Зависимости и границы.** `pnpm-workspace.yaml` включает `apps/web` и `packages/contracts`; все JS packages private. Корневой uv workspace включает `apps/api`; root/API имеют `package=false`, пока отсутствует устанавливаемый Python-пакет. Один lockfile на экосистему хранится в корне. API и worker будут использовать общие backend-зависимости.

В lockfiles сейчас только инструменты проверок и их транзитивные зависимости. TypeScript проверяет настоящий скрипт версии Node/pnpm; Ruff — Python-проверки документации и workspace. Next.js, FastAPI, DB drivers, Alembic, Redis/Celery, S3 SDK, UI и AI libraries добавляются в соответствующих шагах вместе с использующим их кодом. Docker image tags/digests пока не выбираются: сервисов нет.

Lifecycle scripts зависимостей pnpm выключены через `ignoreScripts: true`; это не выключает явно запускаемые `pnpm run` проверки. При добавлении пакета с обязательной native build процедурой нужно отдельно проверить необходимость и доверенную процедуру установки; не включать все scripts ради устранения ошибки. Точные прямые версии и hashes транзитивных артефактов фиксируются реальными lock-командами. Lockfiles не редактируются вручную.

`pnpm install --frozen-lockfile` отклоняет рассогласование manifest/lock. `uv sync --locked` также проверяет актуальность manifest; один `uv sync --frozen` такой проверки не делает. Если нужен именно frozen sync, сначала выполняется `uv lock --check`, затем `uv sync --frozen --all-packages`. См. [uv locking](https://docs.astral.sh/uv/concepts/projects/sync/).

Обновление версии — отдельное осознанное изменение pins/manifests и lockfiles с проверками. После изменения Python minor синхронизируются root/API `requires-python` и Ruff target; после изменения Node — `.node-version`, engines и соответствующие typings. `latest`, диапазоны прямых JS-зависимостей и незаметное обновление lock при обычной проверке не используются.

**Доступные проверки.**

| Команда | Что действительно проверяет |
|---|---|
| `pnpm check:toolchain` | Фактические Node/pnpm/Python/uv, согласованность pins, приватность JS workspaces и прямые версии |
| `pnpm check:types` | Strict TypeScript для tooling script, без фиктивного web build |
| `pnpm check:python` | Ruff lint/format Python helpers |
| `pnpm check:docs` | Структура документации, внутренние ссылки, численные эталоны |
| `pnpm check` | Все перечисленные проверки последовательно; ошибка останавливает выполнение |

Приложение, БД, миграции, browser smoke и security integration пока не существуют; эти команды не подменяют их тесты. Никакого `test` script с фиктивным успехом нет.
