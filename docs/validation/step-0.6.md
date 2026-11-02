**Шаг 0.6 — Next.js shell и настоящий health API**

Дата: 02.11.2026. Основание: явное указание владельца реализовать 0.6, проверить/исправить, закоммитить и остановиться. Граница: web shell и чтение существующего health API. Части FS-002/FS-022/FS-023, процесс FS-029. Решение: [ADR-0012](../decisions/0012-web-shell.md), воспроизводимые команды: [web](../web.md).

Статус: проверки собственного объёма пройдены. Следующий шаг не начат.

Реализация: Next.js App Router/React Server Components, server-only adapter через generated contracts, no-store/timeout/redirect denial, loopback configuration, runtime guards и безопасные presentation states; local font, Tailwind/CSS tokens, Lucide, refresh/loading/error/404. Введены web type/lint/unit/build и browser smoke команды; manifests/lockfiles и документация обновляются вместе. Предметные endpoints, auth, dashboard, queue/storage/CI не добавляются.

**Проверки реализации.**

| Проверка | Фактический результат |
|---|---|
| pnpm check:web | ESLint без warnings; Next typegen и strict TS/declarations с skipLibCheck=false passed; 7 Node tests passed |
| pnpm check | Полный tooling/type/Ruff/docs/contracts/web набор passed; 3 contracts + 7 web Node tests, backend OpenAPI drift отсутствует |
| Негативный lint probe | Временный TSX с conditional Hook и обычным img отклонён rules-of-hooks/no-img-element; файл удалён после проверки |
| pnpm build:web | Production Turbopack build passed, главная route dynamic; API/БД не требуются, шрифты локальны |
| pnpm install --frozen-lockfile | Успешно; manifest/lock согласованы, lifecycle scripts не включены |
| pnpm check:web-e2e на production server | 3 tests × 5 actual states = 15 passed: up → DB-down → up → API-down → up; web process не перезапускался |
| Browser assertions в каждом состоянии | Корректный результат/refresh и pending feedback, новая checkedAt, подтверждённый DB error/request_id или неизвестная доступность; desktop/375px, 200% текст без overflow; keyboard/skip link; 404→home |
| axe WCAG 2 A/AA + 2.1 AA | 0 violations в проверенных состояниях; page errors и внешние page requests отсутствуют |
| Real PostgreSQL regression: uv run --locked pytest apps/api/tests/test_api_database.py -q -W error | 1 passed; runtime readiness/role boundary сохранены |
| pnpm audit --json после fixes | 0 reported vulnerabilities, 285 dependencies; audit не заменяет pentest |
| pnpm audit --prod --json | 0 reported runtime vulnerabilities |
| Visual review | Desktop и 375px проверены вручную через Chrome DevTools; font loaded, documentWidth=viewport=375, статус читается без одного лишь цвета |
| Browser confidentiality checks | API origin отсутствует в rendered document; в 14 static JS/CSS assets нет server setting/реального API origin/значений локальных credential files |
| Lifecycle | Собственные web/API процессы остановлены, тестовая PostgreSQL остановлена; volume/пароли сохранены |
| git diff --cached --check и staged review | Whitespace errors нет; 42 файла своего шага, без credential values, .local/.next/dist/node_modules и browser traces |

Browser: установленный Chrome 156.0.8078.76 на Windows через Playwright channel chrome, изолированные временные test profiles. Core backend tests 0.5 (49) не выдаются за заново выполненный полный набор: API-код в 0.6 не менялся, проверены реальный runtime/DB regression и вся новая browser integration. Исходные tests/fixtures не подменяют integration: все состояния получены от настоящих FastAPI/PostgreSQL. Для проверки pending test задерживает настоящий RSC request на 750 ms, не заменяя payload.

**Исправления во время проверки.**

- Full eslint-config-next привёл к peer конфликту с ESLint 10. Переход на ESLint 9 подтвердил совместимость, но версия deprecated и preset тянул legacy minimatch. Финальное решение — официальный Next plugin, JS/TypeScript recommended и React Hooks на ESLint 10; ненужные legacy dependencies удалены. Browser accessibility проверяется axe, наличие полного JSX-a11y legacy preset не заявляется.
- Минимальные version-scoped overrides обновили named-API consumers minimatch до 11.0.1; audit стал нулевым. Redocly patch 0.5 сохранён. Автоматическое release-age исключение для globals 17.14.0 удалено, используется 16.4.0 без новых policy exceptions.
- Next typegen предложил skipLibCheck=true; зафиксировано false. Найденное отсутствие PromiseWithResolvers устранено ES2024 lib/target, соответствующими Node 24 и текущим Next declarations, без собственного фиктивного типа.
- Исправлен anonymous default export PostCSS config. Runtime guards не считают malformed/non-JSON/неполный body и некорректный correlation header успехом; raw upstream values не попадают в UI.
- Загрузка отдельного headless-shell достигла сетевого timeout; полный Chromium скачался, но launch завершился spawn UNKNOWN на этом Windows host. Неудачный запуск не засчитан. Проверен установленный Chrome, выполнены все 15 browser cases; default Chromium mode и optional chrome/msedge документированы. Wrapper вывода одноразового прогона переведён на UTF-8 после ошибки Windows cp1251, результаты не выданы за успешные до повторного выполнения.

**Границы.** Это технический status shell, не реализованная банковская аналитика или готовность к пилоту. Проверены Windows/Chrome и указанные viewport, но не Firefox/Safari/другие OS; load/SLA и banking perimeter не измерены. Финальный Shannon scan полного продукта остаётся Phase 7; инфраструктурная приёмка 0.6 не выдаётся за его успешный отчёт. Docker Desktop по-прежнему недоступен, использован уже согласованный isolated Docker Engine в WSL distro Shannon; это имя дистрибутива, не pentest. Новые сервисы, identity, CI и следующий 0.7 не начинались.
