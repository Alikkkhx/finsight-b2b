**Шаг 1.5 — операторское создание новой организации и первого администратора**

Дата: 05.11.2026. Исходный commit: 0429ad4. Разрешение владельца: реализовать 1.5, всё проверить/исправить, commit/push, дождаться успешного CI отправленного HEAD и остановиться. Требования: provisioning-часть FS-006/007/009/027, процесс FS-029. [ADR-0020](../decisions/0020-operator-bootstrap.md), [инструкция](../bootstrap.md).

Объём: strict BootstrapSpec, operator-only internal service и hidden-input CLI, host helper/opt-in operators Compose profile. Новая organization, первый active admin, fixed role/scope и user.create/system audit создаются атомарно. Global unique slug защищает повторы/concurrency; существующие users/roles/passwords не обновляются. Login/JWT/сессии/CSRF/HTTP/UI не вводятся. Head=0004: applied migrations, grants, dependencies/lockfiles и OpenAPI прежние.

Критерии: complete state/defaults/Argon2id; отсутствие implicit customer permission; runtime credential не подходит для bootstrap; password не принимается из argv/env/file/pipe, не эхо-выводится; repeat не меняет existing state; concurrent single winner; actual audit failure откатывает весь tenant, retry с тем же slug проходит; pool context/isolation/timeouts/locks не протекают. CLI success только после commit, fixed errors без raw inputs.

Фактические результаты локальной приёмки:

| Проверка | Результат |
|---|---|
| Compose up | Exit 0, семь runtime services healthy, migrate exit 0; credentials/volumes сохранены |
| Offline bootstrap | 26 passed, warnings as errors |
| Backend на настоящем PostgreSQL | 387 passed: прежние 345, новые 26 offline/16 real DB cases |
| Atomicity / races / no overwrite | Actual audit trigger failure откатывает всю transaction; retry с тем же slug успешен. Два конкурентных запуска дают одного winner; repeat сохраняет org/user/hash/version/rights/audit |
| Least privilege / isolation | Runtime bootstrap denied; canonical admin без customer permission; unrelated tenant невидим, один email допустим в разных tenants |
| Pool / AUTOCOMMIT | Bootstrap принудительно READ COMMITTED; context/timeouts/advisory locks не остаются, исходная isolation/autocommit восстанавливается |
| Linux PTY | 4 passed на настоящем CLI/PG: echo выключен на обоих prompts, Unicode password точно проверяется, repeat exit 3, mismatch exit 2/EOF 130, pipe rejected без prompt |
| Redis / S3 / HTTP | 4 / 14 / 2 passed |
| Runtime operator CLI | После исправления entrypoint --help в настоящем runtime container exit 0 |
| pnpm check / workflow lint | Exit 0: pins/Ruff/docs/oracles/contracts/types/web/account/audit/access/bootstrap/queue/storage; 1625 documentation checks, 151 Python files formatted |
| Browser / failure recovery | verify_stack.py --browser exit 0: 18 Playwright/axe checks, HTTP up/db-down/redis-down/s3-down/api-down и recovery; queue/S3 повторно 4/14 passed |
| Resolved Compose / logs | Opt-in operator profile только database/migrator, API/worker/web не меняются; ports/nonroot/secret mounts проверены. stack.json passed=true, recovery=true, secret_values_in_logs=false |

Первый stack check завершился failure после успешно пройденных backend/queue/S3/HTTP/PTY: Compose run заменял command аргументом --help. У bootstrap задан явный entrypoint и пустой command, затем runtime --help прошёл. Полный повтор stack check после исправления завершился exit 0: 387 backend, 4 Redis, 14 S3, 2 HTTP, 4 PTY и runtime help. Первоначально также исправлен неверный cwd subprocess test. Проверки/привилегии не ослаблялись.

Перед commit проверены 34 файла текущего шага: git diff --cached --check без ошибок; значения шести local credentials и их SHA-256 отсутствуют в staged blobs, local/generated paths и applied migrations/lockfiles не включены. Commit/push и отдельный успешный exact-HEAD CI остаются обязательными; окончательный run проверяется по GitHub и sanitized artifacts.

Команды: pnpm check, stack.py up/check --project finsight-step03 --wsl Shannon, verify_stack.py --project finsight-step03 --wsl Shannon --browser. Linux PTY запускает настоящий CLI с очищаемой синтетической учётной записью, без mocks getpass/DB. Offline terminal-boundary tests не подменяют этот прогон. Постоянный demo/admin с известным агенту password не создаётся.

Проверки используют существующий synthetic project без удаления volumes/ротации credentials. Нового DDL нет, поэтому migration downgrade в этом шаге не выполняется; общий head/drift/clean CI startup и прежние RLS/constraints tests сохраняются. Удаляются только fixture tenants по UUID. WSL distro Shannon — среда Docker, не запуск pentest scanner.

Ограничения: оператор с Docker/migrator credential доверенный; CLI не подтверждает email ownership, не создаёт sessions и не восстанавливает потерянный доступ. Audit фиксирует initial user.create и field labels, не отдельный organization.create/полный ACL snapshot. При потерянном commit acknowledgement generic failure не доказывает rollback. Терминальная запись/память процесса не объявляются защищёнными от локального владельца. Image findings сохраняются в audit artifact; финальный Shannon scan полного приложения остаётся Phase 7.

Итоговый SHA/push/фактический CI run сообщаются в отчёте задачи. Running/failed CI не считается passed. К следующему шагу не переходить.
