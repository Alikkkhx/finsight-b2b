**Локальная разработка**

Текущий полный local workflow описан в [run](run.md): общий Compose, fresh startup, CI и controlled failures. Отдельные компоненты: [database](database.md), [API](api/runtime.md), [contracts](api/contracts.md), [web](web.md), [queue](queue.md), [storage](storage.md). Фактический статус: [step-0.9](validation/step-0.9.md). Бизнес-модули ещё не реализованы; порядок — [PLAN](PLAN.md).

| Инструмент | Версия | Фиксация |
|---|---|---|
| Node.js | 24.22.2 | `.node-version`, `package.json` engines и проверка runtime |
| pnpm | 11.28.10 | `packageManager`, engines, `engineStrict` |
| CPython | 3.14.10 | `.python-version`, workspace требует minor 3.14 |
| uv | 0.13.6 | `tool.uv.required-version` в корневом pyproject |
| TypeScript | 6.0.3 | Точная devDependency и pnpm-lock.yaml |
| TypeScript contracts tooling | 5.9.3 | Workspace-local peer-compatible generator/build; root consumer проверяется 6.0.3 |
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

**Общий runtime 0.9.** `pnpm stack:up/check/verify/stop` вызывают контролируемые local scripts; для WSL — параметры --project/--wsl по run. `pnpm check:ci` запускает pinned actionlint. API resources из lifespan проверяют три сервиса, settings централизованы, HTTP schema/client обновляются вместе. Web image: Node 24.22.2-bookworm-slim по digest, Next standalone. CI actions закреплены full SHA; Trivy 0.76.1, actionlint 1.7.12, pip-audit 2.10.1.

**Зависимости и границы.** `pnpm-workspace.yaml` включает `apps/web` и `packages/contracts`; все JS packages private. Корневой uv workspace включает `apps/api`; root/API имеют `package=false`, пока отсутствует устанавливаемый Python-пакет. Один lockfile на экосистему хранится в корне. API и worker используют общие backend-зависимости. Worker image содержит тот же app code; отдельный checks target добавляет dev deps для проверок в Linux, runtime остаётся без них.

В lockfiles находятся database и API зависимости: SQLAlchemy 2.1.6, psycopg/binary 3.3.6, Alembic 1.20.1, FastAPI 0.162.0, Pydantic 2.14.2, pydantic-settings 2.16.2, Uvicorn 0.54.0, Pytest 9.2.0 и HTTPX2 2.16.0. PostgreSQL image закреплён отдельно в Compose. TypeScript проверяет скрипт версии Node/pnpm; Ruff — Python-код. Версии реализованных web/queue/storage компонентов перечислены ниже; предметные UI и AI libraries добавляются вместе с их реализацией.

Lifecycle scripts зависимостей pnpm выключены через `ignoreScripts: true`; это не выключает явно запускаемые `pnpm run` проверки. При добавлении пакета с обязательной native build процедурой нужно отдельно проверить необходимость и доверенную процедуру установки; не включать все scripts ради устранения ошибки. Точные прямые версии и hashes транзитивных артефактов фиксируются реальными lock-командами. Lockfiles не редактируются вручную.

В 0.5 добавлены openapi-typescript 7.13.0, openapi-fetch 0.17.0 и Redocly 1.34.22. Peer TypeScript генератора удовлетворён локальным 5.9.3 без изменения root 6.0.3. Узкие Redocly packageExtensions и patch/override minimatch 11.0.1 фиксируются в pnpm-workspace.yaml, patches и lockfile; причины и regression test описаны в [contracts](api/contracts.md). Не удалять их ради уменьшения diff или отключать declaration checking.

При закрытии 2.13 добавлены version-scoped picomatch patches, `pnpm check:dependency-security` и `pnpm audit:dependencies`. Первый входит в общий check, второй сохраняет полный registry audit и отдельно подтверждает защиту фактического исходного кода. Возможности ограничены и срок пересмотра закреплён в [политике](security/dependency-remediation.md); исходная версия по-прежнему отмечается прямым `pnpm audit`. Не заменять gate игнорированием CVE или аудитом только production-зависимостей.

`pnpm install --frozen-lockfile` отклоняет рассогласование manifest/lock. `uv sync --locked` также проверяет актуальность manifest; один `uv sync --frozen` такой проверки не делает. Если нужен именно frozen sync, сначала выполняется `uv lock --check`, затем `uv sync --frozen --all-packages`. См. [uv locking](https://docs.astral.sh/uv/concepts/projects/sync/).

Обновление версии — отдельное осознанное изменение pins/manifests и lockfiles с проверками. После изменения Python minor синхронизируются root/API `requires-python` и Ruff target; после изменения Node — `.node-version`, engines и соответствующие typings. `latest`, диапазоны прямых JS-зависимостей и незаметное обновление lock при обычной проверке не используются.

**Доступные проверки.**

| Команда | Что действительно проверяет |
|---|---|
| `pnpm check:toolchain` | Фактические Node/pnpm/Python/uv, согласованность pins, приватность JS workspaces и прямые версии |
| `pnpm check:types` | Strict TypeScript для tooling script, без фиктивного web build |
| `pnpm check:python` | Ruff lint/format Python helpers |
| `pnpm check:docs` | Структура документации, внутренние ссылки, численные эталоны |
| `pnpm contracts:generate` | Обновляет canonical OpenAPI и generated TypeScript; не требует server/БД/credentials |
| `pnpm contracts:check` | Read-only сравнение JSON/типов с backend; drift или пропавший output дают ошибку |
| `pnpm contracts:build` | ESM JS/declarations для публичного workspace import; dist игнорируется Git |
| `pnpm check:contracts` | Drift check, build, strict tooling/consumer types (TS 5.9/6.0), Node transport/dependency tests |
| `pnpm contracts:smoke` | Built client против настоящего local API: live/ready и served schema; env по contracts |
| `pnpm check` | Все перечисленные проверки последовательно; ошибка останавливает выполнение |
| `pnpm check:db` | Отдельный обязательный набор 0.3 на выделенной реальной PostgreSQL; нет skip при недоступной БД |
| `pnpm check:api` | API/config/errors/lifespan через TestClient без обязательной работающей БД |
| `pnpm check:api-db` | Узкий PostgreSQL probe на настоящей БД/runtime role; full readiness — stack checks |
| `pnpm check:queue` | Offline queue config/security/polling tests с временными credentials |
| `pnpm check:queue-live` | Docker profile checks: реальный Linux Redis/worker, AUTH/ACL/limits/result TTL; подготовка по queue |
| `pnpm check:storage` | Offline config/keys/limits/integrity/error mapping и initializer drift |
| `pnpm check:storage-live` | Docker profile checks: реальные private S3 operations/denials и closed control ports; подготовка по storage |
| `pnpm dev:api` | Локальный Uvicorn/FastAPI server по инструкции runtime |
| `pnpm dev:web` | Next.js development server на loopback; сначала собирает contracts |
| `pnpm check:web` | Contracts build, ESLint, Next typegen/strict TS и runtime/config Node tests |
| `pnpm build:web` | Production build с contracts; backend и credentials не нужны |
| `pnpm start:web` | Запуск production-compiled local web shell |
| `pnpm check:web-e2e` | Playwright/axe на настоящих local API/DB; target/state по web instructions |

Общий tooling check не требует сети сервисов. Полная приёмка foundation — stack.py check и verify_stack.py на настоящих private Docker services по [run](run.md). Основной backend Pytest можно запускать на host только с доступной dev/test DB и соответствующим override; queue/storage/HTTP integration выполняется отдельно в Linux. Mocks из unit cases не заменяют эти live suites. Финальный Shannon scan полного продукта относится к Phase 7, текущий статус UI не является готовым банковским продуктом.

Storage versions 0.8: boto3/botocore 1.43.123, SeaweedFS 4.52, HAProxy 3.2.26-alpine с image digests. SDK требует python-dateutil <3: shared lock выбрал 2.9.0.post0 вместо прежнего 4.0.0, с six 1.17.0; также jmespath 1.1.0, s3transfer 0.19.3 и urllib3 2.8.0. Поэтому regression проверяются API/DB/queue/storage, а не только новый adapter. JS dependencies не менялись. S3 host port не публикуется; explicit Linux suite и CLI выполняются в private network, credentials не пересылаются из browser.

Queue versions 0.7: Celery 5.6.3, Kombu 5.6.2, redis-py 6.4.0; Redis server 8.10.3 и Python/uv builder images закреплены digest. Lockfile не содержит экспериментального Kombu 5.7.0rc1, выбран stable-compatible client. В 0.7 изменились транзитивные зависимости, включая tzdata 2026.4 после resolver; backend regressions и runtime проверяются с итоговым lockfile.

В шаге 2.12 Next.js и его ESLint-плагин обновлены до 16.4.5. [Приёмка 2.12](validation/step-2.12.md).

Web versions 0.6: Next 16.4.3, React/DOM 19.3.1, @types/react/DOM 19.3.0, Tailwind/postcss adapter 4.3.3, Lucide 1.66.0, IBM Plex Sans Variable 5.3.0, server-only 0.0.1, ESLint 10.14.0, @eslint/js 10.0.1, @next/eslint-plugin-next 16.4.3, typescript-eslint 8.72.1, react-hooks plugin 7.1.1, globals 16.4.0, Playwright 1.64.1, axe 4.14.0; TS 6.0.3. Прямые версии закреплены в manifests/lockfile, package metadata и совместимость проверены. API/DB/OpenAPI зависимости этого шага не менялись. Lifecycle scripts по-прежнему выключены; необходимые SWC/oxide platform binaries приходят как optional packages, браузер ставится явной командой или выбирается из установленных по web instructions.

Перед использованием contracts в другом workspace выполнить contracts:build. После изменения API регенерировать файлы, проверить diff и добавить тесты поведения API; один generated snapshot их не заменяет. Отдельный offline набор экспорта: `uv run --locked pytest apps/api/tests/test_openapi_export.py -q -W error`.

В 1.2 добавлен `pnpm check:accounts`: real Argon2id/email/projection tests без БД, входит в общий pnpm check. `pnpm check:db` также включает real users suite; для него нужен PostgreSQL/явный host override либо полный stack.py check внутри контейнеров. Политика и границы: [identity](identity.md).

В 1.3 добавлен `pnpm check:audit`: offline strict audit contracts, входит в общий pnpm check. `pnpm check:db` и полный container backend suite включают настоящий audit PostgreSQL набор. Новых зависимостей/lockfile изменений нет. Transaction/permission policy и ограничения: [audit](audit.md).

В 1.4 добавлен `pnpm check:access` (независимая role matrix/strict commands/scope), входит в общий check. check:db/container suite включают реальный [access PostgreSQL suite](../apps/api/tests/test_access_database.py), включая concurrency/actual audit fault. Новых зависимостей и generated HTTP DTO нет; [access](access.md).

В 1.5 добавлен pnpm check:bootstrap (offline input/error/terminal contracts), входит в общий check. check:db включает [bootstrap PostgreSQL suite](../apps/api/tests/test_bootstrap_database.py). stack.py check также запускает [настоящий Linux PTY](../apps/api/tests/integration/bootstrap_terminal.py) и --help из runtime operator image; verify проверяет resolved operators profile. pnpm bootstrap — интерактивная операторская команда по [инструкции](bootstrap.md), не тест и не автоматический seed. Новых dependency pins/lockfile изменений нет.

В 1.6 добавлен pnpm check:sessions: real PyJWT/strict claims/refresh/key file tests; входит в общий pnpm check. check:db/container backend включают настоящий [session PostgreSQL suite](../apps/api/tests/test_sessions_database.py). PyJWT 2.15.1 закреплён в API manifest/uv.lock; остальные locked versions прежние. Init добавляет отдельный session key, не заменяет existing secrets. [Сессии](sessions.md), [приёмка](validation/step-1.6.md).

В 1.7 pnpm check:http-auth проверяет offline CSRF/origin/ASGI framing/body deadline и входит в pnpm check; check:db включает реальный HTTP-auth PostgreSQL suite. Stack check отдельно проверяет настоящий private HTTP. Browser: python scripts/verify_auth_browser.py --project <owned-project> [--wsl <distro>], устанавливать pinned Playwright browser либо явно выбрать msedge. Temporary fixture/key-bearing runtime не попадают в artifacts, trace/video/screenshots выключены. [Инструкция](auth-http.md), [приёмка](validation/step-1.7.md). Dependency versions/lockfiles не менялись.

В 2.14 ревизия 0019 добавляет публикации и активный указатель. Общий stack check включает `apps/api/tests/integration/release_publication_http.py`; контракт проверяет `apps/api/tests/test_release_publication.py`. Проверять цикл миграции 0019 → 0018 → 0019 на пустом изолированном стенде и запрет отката при истории. [Контракт](api/data-release-publication.md) · [Приёмка](validation/step-2.14.md).
