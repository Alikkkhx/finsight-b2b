**Общий запуск и CI**

Локальный профиль предназначен для синтетических данных. Доступны вход, управление сотрудниками, загрузка, предпросмотр и сопоставление колонок CSV выдач через API. С шага 2.6 диспетчер отправляет внутренние задания на разбор CSV воркеру, а статус и попытки доступны по идентификатору. Автоматическая постановка после операций с CSV относится к следующим шагам. [Общий Compose](decisions/0015-compose-ci-readiness.md) · [API статуса](api/jobs.md) · [Приёмка 2.6](validation/step-2.6.md).

**Запуск с нуля.** Нужны работающий local Docker Engine/Compose и закреплённые [инструменты](development.md). Из checkout:

```text
pnpm install --frozen-lockfile
uv sync --locked --all-packages
uv run --locked python scripts/stack.py up
```

Up создаёт отсутствующие secrets, проверяет configuration, строит и запускает Compose с ожиданием health. Открыть http://127.0.0.1:3000. Migrate завершает работу с exit 0, runtime-сервисы продолжают работать. Единственный опубликованный порт принадлежит auth-edge и привязан к 127.0.0.1. При занятом порте задать FINSIGHT_WEB_PORT, например 3001, в environment текущей shell.

На текущей Windows-машине Engine находится в WSL distro Shannon, project прежнего окружения — finsight-step03:

Перед запуском оставить отдельный WSL terminal активным на всё время работы/проверок. Например, в отдельном терминале выполнить `wsl -d Shannon --exec sleep infinity`; завершать его через Ctrl+C только после stack.py stop. Иначе WSL может автоматически завершить distro и Docker между отдельными командами, несмотря на запущенные containers. Такой прерванный integration run необходимо повторить после восстановления сервисов.

```text
uv run --locked python scripts/stack.py up --project finsight-step03 --wsl Shannon
uv run --locked python scripts/stack.py check --project finsight-step03 --wsl Shannon
uv run --locked python scripts/verify_stack.py --project finsight-step03 --wsl Shannon --browser
uv run --locked python scripts/stack.py stop --project finsight-step03 --wsl Shannon
```

WSL --exec сохраняет аргументы и не передаёт пути через shell; conversion выполняется wslpath. CLI явно передаёт в WSL только проверенный FINSIGHT_WEB_PORT; остальные Windows environment variables туда автоматически не переносятся. Standalone WSL Engine должен оставаться запущенным (при необходимости оставить активный WSL terminal). Это не исправление Docker Desktop и не Shannon pentest. CLI отклоняет remote Docker endpoints и project, уже принадлежащий другому checkout. Project name одного окружения сохранять: другое имя создаёт другие volumes, а не переносит прежние данные.

**Что запускается.** Auth-edge направляет разрешённые маршруты авторизации, управления сотрудниками, работы с CSV и чтения статуса заданий в FastAPI. Web использует Next standalone и приватный origin http://api:8000 для health. Worker использует общий backend image, prefork и реальную probe. `job-dispatcher` запускает команду `python -m app.workers dispatch` из того же image. Он получает только сети и секреты PostgreSQL и Redis. Migrate применяет Alembic head `0012` перед запуском API, worker и диспетчера. PostgreSQL, Redis и private SeaweedFS сохраняют данные в named volumes. [Host override](../infra/docker/compose.host.yaml) предоставляет отдельный opt-in доступ к DB и Redis для host-side tests.

Root Config различает host/compose; 0.0.0.0 допустим только внутри compose profile. Browser не получает FINSIGHT_API_URL или secret files; backend credentials не передаются web. DB/queue/S3 file settings централизованы, а SDK adapters получают явные settings. API/worker mounts содержат runtime-password, queue-password, storage_credentials; migrator/bootstrap passwords им не выдаются. Worker /tmp теперь 64 MiB, что соответствует bounded 25 MiB staging текущего storage adapter.

**Секреты и health.** Init сохраняет существующие байты паролей/config, проверяет drift, не сбрасывает volumes. Private directories 0700 / Windows owner ACL; files 0444 внутри закрытого каталога, каждый file mount read-only в нужный процесс. Для старых DB files меняются только права чтения, не значение. CRLF допустим как окончание password file: application strip и PG health normalизуют строку. Local file secrets не заменяют encrypted vault/TLS/банковский perimeter.

PG health — authenticated TCP query, чтобы не принять init-only Unix socket за готовую БД. API live проверяет процесс; ready параллельно проверяет runtime role/без BYPASSRLS, authenticated Redis PING и S3 HeadBucket. 200 содержит postgresql/redis/s3=up; 503 содержит фиксированные коды только неуспешных checks и server-generated request_id. Ошибки и raw messages не возвращаются. Worker health отдельно выполняет очередь, storage live suite отдельно пишет/читает/удаляет объект. Один readiness запрос не подтверждает business jobs, bank SLA или доступность внешнего LLM.

**Проверки.**

Шаг 1.5 добавляет отдельный opt-in operators profile для [первого tenant/admin](bootstrap.md). Он не входит в обычный up; API/worker не получают migrator credential. stack.py check проверяет настоящий CLI через Linux PTY и --help в runtime image, verify — изоляцию resolved profile.

```text
pnpm check
uv run --locked python scripts/lint_workflow.py
uv run --locked python scripts/stack.py check
pnpm --filter @finsight/web exec playwright install --with-deps chromium
uv run --locked python scripts/verify_stack.py --browser
uv run --locked python scripts/scan_images.py
```

Stack check строит opt-in checks image и запускает полный backend Pytest на настоящем PostgreSQL, queue/S3 suites и actual HTTP/schema suite. Отдельная проверка фоновых заданий использует настоящий диспетчер, Redis, worker и S3. Она создаёт задания внутренним сервисом и проверяет разбор оригинала, безопасные отказы, повторную доставку, ограничение попыток и восстановление. Отсутствие сервиса считается ошибкой. Verify направляется только на своё synthetic окружение: проверяет nonroot/ports/secret mounts, по одному останавливает postgres/redis/storage-s3/api, проверяет HTTP и browser state, восстанавливает сервис и повторяет readiness. В конце повторяются queue/S3 checks и проверяются logs на значения своих credentials. При ошибке сервис восстанавливается в finally, отчёт .local/validation/stack.json остаётся failed; частичный список состояний не выдаётся за успех. [Приёмка 2.6](validation/step-2.6.md).

Browser URL — только loopback; default Chromium, на этой машине допустим FINSIGHT_BROWSER_CHANNEL=msedge при установленном Edge. Локальные настройки текущей shell не коммитятся. Playwright проверяет refresh/pending, keyboard/skip link, axe, 375px/200% text, 404, корректный state каждой зависимости и отсутствие внешних browser requests/private API origin. Шрифты локальны. UI сохраняет существующий бренд по unslop; финансовые карточки не добавлялись.

**CI и security policy.** [Workflow](../.github/workflows/ci.yml) запускается на main/PR/manual; tools/action refs закреплены. Проверяются readonly contract drift, lint/types/tests, Docker builds, настоящий свежий stack, browser/outages/recovery, dependency audits и image inventory. Actions token — contents:read, checkout не сохраняет credentials, untrusted metadata не интерполируется в shell. Нет deploy, push образов или доступа к банковским секретам. Живой статус — [GitHub Actions](https://github.com/Alikkkhx/finsight-b2b/actions/workflows/ci.yml).

Actionlint archive проверяется SHA-256 до запуска; поддержаны Linux/Windows amd64. Trivy image закреплён digest, получает только exported image tar и свой cache/temp, без Docker socket или data volumes. Cache и temp сканера — отдельные POSIX named volumes с checkout label; image tar подключён read-only, JSON возвращается через stdout. NTFS bind не используется как временный каталог сканера; RAM limit 2 GiB. Полный список находок сохраняется, gate блокирует исправимые HIGH/CRITICAL. Unfixed/low/medium остаются видны в отчёте и не объявляются отсутствующими. Пустой inventory, network/error или незавершённый scan дают failure. GHA artifact содержит только sanitized .local/validation JSON, не .local/secrets, tar, raw logs или customer data. Эта foundation policy не является одобрением банковского пилота; финальный Shannon/E2E/performance/restore относятся к Phase 7.

**Остановка и откат.** stack.py stop останавливает свой project и сохраняет volumes/credentials. Up с тем же project возвращает окружение. При rollback code/image сохранять применённые миграции. Downgrade `0012` предназначен для отдельной disposable тестовой БД и отклоняется при наличии истории публикации или исполнения. Для `0011` сохраняется защита заданий, попыток, событий outbox и связанных записей аудита. Не выполнять down -v, автоматический reset tenant или ротацию password files. Для воспроизведения чистого запуска использовать новый checkout без .local/.venv/node_modules и отдельное новое project name; старые volumes не удалять. Результаты конкретной среды и ограничения фиксируются в журнале. [ADR-0031](decisions/0031-parse-job-execution.md).

В 0.9 SeaweedFS обновлён до 4.52 по digest для устранения CVE-2026-116587. Из Python runtime удалён неиспользуемый pip с отдельными vendored dependencies; из Next runtime — npm/corepack. Установка остаётся в build stages через закреплённые uv/pnpm; standalone runtime использует готовые зависимости. Результат повторного аудита — в журнале приёмки.

PostgreSQL использует производный image finsight-postgres:dev из неизменённого official 18.6-bookworm digest. Gosu 1.20 пересобран Go 1.27.3 из закреплённого source commit; build compiler не входит в runtime. В 1.3 дополнительно обновлены apt/libapt до 2.6.2 через HTTPS для CVE-2026-109518. Backend и web применяют такое же точное обновление, Redis — 3.0.4 в derived finsight-redis:dev из прежнего pinned base; server versions/entrypoints сохранены. Это устраняет scanner findings старой embedded Go stdlib без изменения server/entrypoint/PGDATA. Обоснование и ограничения достижимости CVE — в ADR-0015. Данные и роли не переинициализируются при обновлении image.

Шаг 1.6: init/up создаёт отсутствующий .local/auth/access-key без ротации; secret mount и FINSIGHT_SESSION_KEY_FILE выдаются API/backend-check. Worker/web/migrate/operator bootstrap не получают signing key. Readiness/public routes/OpenAPI прежние; session factory загружается явно внутренним caller. Verify проверяет mounts и key material в logs. Схема head=0005; nonempty session/audit downgrade отклоняется. [Инструкция и границы](sessions.md).

Для входа открыть http://127.0.0.1:3000/login и указать slug организации, email и пароль учётной записи, созданной по инструкции [bootstrap](bootstrap.md). При изменении FINSIGHT_WEB_PORT использовать тот же порт в адресе браузера. Полный сценарий требует Compose с auth-edge.

После установки браузера выполнить `python scripts/verify_auth_browser.py --project <owned-project> [--wsl <distro>]`. Driver проверяет сайт и одноразовый API, удаляет fixture и временный контейнер. Отчёт .local/validation/auth-browser.json содержит результаты и статус очистки. [HTTP auth](auth-http.md) · [Приёмка 1.8](validation/step-1.8.md).
