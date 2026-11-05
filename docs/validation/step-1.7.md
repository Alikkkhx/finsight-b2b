**Шаг 1.7 — HTTP-аутентификация backend**

Граница: [ADR-0022](../decisions/0022-http-authentication.md), [инструкция](../auth-http.md). Cookie login/csrf/refresh/logout/me, реальная credential verification, durable rate budgets и revision 0006. Public login UI/маршрутизация сайта и банковская аналитика не входят в шаг.

Локальная приёмка выполнена 05.11.2026. Команды ниже из корня repository; закреплённые Node/Python/pnpm/uv по development. CI должен завершиться success именно для отправленного HEAD; commit/run связываются в финальном отчёте задачи, pending не считается успехом.

| Проверка | Фактический результат |
|---|---|
| pnpm check | exit 0: toolchain, types/lint/format, docs/oracles, readonly generated contracts, web tests и offline identity/audit/access/bootstrap/sessions/queue/storage/auth |
| pnpm check:http-auth | 18 passed, включая 6 ASGI framing/deadline/bounds cases |
| pnpm build:web; повторный pnpm check:web | exit 0; Next build, ESLint/typegen/typecheck и 9 web unit tests |
| stack.py up/check --project finsight-step03 --wsl Shannon | exit 0; 547 backend, 4 real queue, 14 real S3, 2 private HTTP contract, 1 actual HTTP auth lifecycle и 4 Linux PTY tests |
| Real HTTP auth/PostgreSQL внутри полного backend | 37 passed: credentials/status/version/locks, cookie rotation/reuse/logout, audit failures, private tables/functions и concurrent durable budgets |
| Fresh migration sandbox | exit 0, PASS marker и дополнительно 37 auth PostgreSQL cases; identity/session/audit snapshot сохранён |
| verify_auth_browser.py --project finsight-step03 --wsl Shannon, Edge | 1 passed: real browser login/HttpOnly/CSRF/refresh/logout, cross-origin form 403; passed/fixture_removed/container_stopped=true |
| verify_stack.py --project finsight-step03 --wsl Shannon --browser, Edge | exit 0: 18 browser cases, up/db-down/redis-down/s3-down/api-down, recovery=true, secret_values_in_logs=false; main API без host port |

Base Compose runtime services после проверки running/healthy, temporary API удалён. Signing-key factory подтверждена в настоящем nonroot API без вывода материала ключа. Новых dependency versions нет; оба lockfiles неизменны. Работа велась на main от 16127137a7dc7996049789561f2861e6224ef93c; remote до commit совпадал, force push/reset не использовались.

Зафиксированные исправления: initial CSRF segment count уточнён тестами; тест cookie reuse восстанавливает cookie jar с domain/path через HTTPX2 Cookies, без duplicate domainless cookies. Независимое ревью обнаружило обход абсолютного body deadline продолжающимися chunks: regression сначала 204 вместо ожидаемого 400, затем remaining<=0 guard и 6/6 transport cases. Отдельное HTTP-test origin env не меняет secure Settings обычных backend tests.

Main upgrade и real PG suite уже применяли revision 0006. SHA-256 local bytes после применения F8C6C0434392BAA818CC4DA47EB38C7C5EB4BA6B622D73B9B49F70D48FBA80DA; applied migration не переписывается. Старые 0001–0005 и lockfiles сохраняются.

Fresh sandbox finsight-step17-verify использовал 10.254.17.0/24, выбранный после проверки 40 Docker networks и 70 host/WSL routes; network-only override после normalization совпал с base Compose по services/secrets/ports/internal flags. Проверены 0005→0006 backfill существующего tenant, восстановленный FORCE RLS, downgrade 0006→0005 и re-upgrade/check. Identity/password hash/roles/session/refresh/audit остались равны исходному snapshot; активный access сохранил работоспособность. Fixture tenants удалены; sandbox postgres остановлен, volumes сохранены. Основной volume и чужие сети/контейнеры не удалялись.

Первый stack HTTP прогон подтвердил равенство served OpenAPI и snapshot, но упал на старом assert «только два health paths». Expected set исправлен до ровно health+пять auth paths; повторный полный stack check успешен. Первые browser driver попытки остановились до fixture creation: published port не активировался для internal-only test API. Исправление ограничено временным owned test container: edge network attachment с проверкой project/network ownership и фактического binding 127.0.0.1. Canonical API isolation не менялась и затем отдельно прошла verify_stack. Temporary test API имел egress через edge; этот режим не объявлен air-gapped проверкой. Trace/video/screenshots отключены, private fixture file удалён; artifact содержит только safe pass/cleanup/stage fields.

Независимое read-only review не обнаружило critical/high auth bypass; исправлены выявленный body deadline и несовместимый inherited test origin. Reviewer не выполнял реальные PostgreSQL/browser/migration/CI suites; они проверяются основным агентом.

Ограничения: локальный HTTP cookie exception только loopback; API private, входа на публичном сайте пока нет. Image findings и финальная Shannon-проверка оцениваются отдельно; шаг не заявляет production/banking readiness. После commit/push/exact-HEAD CI остановиться.
