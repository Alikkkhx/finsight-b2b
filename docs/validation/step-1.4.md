**Шаг 1.4 — банковские роли и branch scope**

Дата: 05.11.2026. Исходный commit: 7037688. Разрешение владельца — реализовать 1.4, проверить/исправить, commit/push, дождаться успешного CI exact HEAD и остановиться. Требования: часть FS-006/007/008/009/027, процесс FS-029. [ADR-0019](../decisions/0019-bank-access-control.md), [access](../access.md).

Объём: пять RBAC tables/revision 0004, strict full-assignment commands, policy matrix и свежий scope reader, audited replace/deactivate services, version precondition и last-active-admin guard. Login/JWT/cookies/CSRF/bootstrap/HTTP/UI и банковские таблицы не вводятся. Dependencies/lockfiles/OpenAPI прежние, applied 0001–0003 не изменяются.

Независимые критерии: default deny; 4 bank roles без platform role; branch scope до доступа к детализации; Viewer-only без extra permission, Admin без implicit customer grant; union permissions без расширения scope; stale version не возвращает отозванные права; active/inactive и tenant-safe references; atomic audit/version; отказ переживает rollback; last-admin concurrency и coherent read под organization locks.

Фактические результаты локальной приёмки:

| Проверка | Результат |
|---|---|
| Offline access contracts/matrix | 27 passed, warnings as errors |
| Ruff access/migration/tests | Passed после форматирования generated frozen SQL и длинных строк |
| Первичный Compose upgrade | 0003 → 0004, migrate exit 0, семь runtime services healthy; existing volumes/credentials сохранены |
| Первый DB check | Запущен до готовности Compose: PostgreSQL unavailable, 187 setup errors; не принят за passed. Повтор после healthy обязателен |
| Первый DB check после healthy | 293 passed, 50 failed, 1 error: общий источник — read-only organizations не допускает row-level locking. Права сохранены, lock заменён на advisory; результат не принят за passed |
| Финальный backend на настоящем PostgreSQL | 345 passed, warnings as errors: прежние 247 и новые 27 offline/71 real DB access cases; exit 0 |
| Redis / S3 / HTTP | 4 / 14 / 2 passed после финальной пересборки; exit 0 |
| Общий pnpm check | Exit 0: pinned toolchain, Ruff, docs/oracles, generated contracts/build/types, web lint/types/9 tests, accounts 45, audit 20, access 27, queue 11, storage 17 |
| Read/write concurrency | Два конкурирующих снятия роли и две деактивации оставляют одного active admin; оба запроса реально ждут tenant mutex. Reader удерживает coherent assignment и блокирует writer, busy try-lock/старая isolation fail closed |
| Атомарность / no-op / revoke | Grants/status/version/audit фиксируются вместе; реальный DB trigger fault журнала откатывает весь change. Denial сохраняется отдельно; stale version не восстанавливает права, перестановка tuple не меняет version/event |
| AUTOCOMMIT / pool | Mutation и независимый denial принудительно используют READ COMMITTED, исходный engine/pool settings восстанавливаются; context/timeouts/locks не протекают |
| Fresh migration cycle | Новый finsight-step14-verify: upgrade 0003 → synthetic identity/audit → 0004/current/check → реальная access mutation → downgrade 0003 с сохранением names/hash/status/version/audit → upgrade 0004/check/default deny → 345 passed; exit 0/PASS marker |

Команды: `pnpm check`, `uv run --locked python scripts/stack.py up --project finsight-step03 --wsl Shannon`, затем `uv run --locked python scripts/stack.py check --project finsight-step03 --wsl Shannon`. Точные версии из development не менялись; Windows/PowerShell, Docker Engine 29.9.2 в WSL Shannon (это не запуск pentest scanner). WSL удерживается активной отдельной служебной сессией до stop. После актуальной пересборки семь runtime services healthy, migrate exit 0. Downgrade выполнялся только на новом sandbox; existing volumes/пароли не сбрасывались, fixtures удалили только свои UUID.

Первый fresh sandbox finsight-step14 не запустился: исчерпан default Docker subnet pool. Проверены 32 Docker networks и 60 host/WSL routes; для нового finsight-step14-verify выбран свободный 10.254.14.0/24, разделённый на /28 для пяти test networks. Временный `.local/step14-network.yaml` меняет только IPAM: canonical Compose services/secrets/ports и internal flags сравнены с base и совпали. Основной Compose/daemon/старые сети не изменялись. До запуска verify project не имел containers/volumes. Миграционные команды шли через одноразовые backend-check containers с теми же финальными кодом/образом. Старый неуспешный запуск не считается приёмкой.

Исправления review: добавлен expected_authorization_version против stale overwrite. Многошаговое чтение прав защищено shared advisory try-lock и READ COMMITTED; mutation держит exclusive advisory xact lock с новым snapshot после ожидания. Иная read isolation отклоняется, busy/error не превращается в разрешение. Команды повторно валидируются, audit failure откатывает mutation. Численные oracle финансовых сценариев остаются будущими проверками, не закрываются ролью/permission flag.

После реальной DB проверки row-lock заменён на transaction advisory без расширения SELECT-only organizations. В AUTOCOMMIT test исправлена подготовка expected version через обычную transaction; дополнительно проверен независимый denial через normalized READ COMMITTED engine. Все обнаруженные ошибки исправлены, проверки не ослаблены. Applied 0001–0003 не менялись; 0004 после первого применения не редактировалась.

Ограничения: trusted caller UUID не является login, role vocabulary не реализует business endpoint; branch predicates в банковских repositories ещё отсутствуют вместе с самими таблицами. Pure read helper требует caller denial audit. Audit хранит field labels без before/after ACL, unknown-tenant/platform journal и sessions остаются отдельными задачами. Runtime credential не выдаётся пользователю и может обходить service RBAC при компрометации; RLS обеспечивает tenant boundary. Existing image residuals из [1.3](step-1.3.md) не объявляются устранёнными. Полный Shannon pentest относится к завершению приложения.

Итоговый SHA/push/фактический CI run сообщаются в отчёте задачи; running/failed run не считается successful. Следующий шаг не разрешён.
