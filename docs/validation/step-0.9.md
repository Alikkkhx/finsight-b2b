**Шаг 0.9 — совместный Compose, CI и чистый запуск**

Дата начала: 02.11.2026; продолжение проверок: 04.11.2026. Указание владельца: «давай к 0.9 приступим». Граница: завершение технического фундамента Phase 0; без Identity, domain tables или следующей фазы. Требования: части FS-002/FS-022/FS-023/FS-025, процесс FS-029. Решение: [ADR-0015](../decisions/0015-compose-ci-readiness.md), команды: [run](../run.md).

Статус: техническая приёмка шага 0.9 завершена 04.11.2026. Обязательные local checks и полный GitHub CI прошли; artifacts проверены отдельно. Технический фундамент Phase 0 готов в своём ограниченном объёме. Это не приёмка банковского production; остаточные findings перечислены ниже. Phase 1 не начата.

**Результат реализации.** Общий Compose запускает Next standalone, FastAPI, shared worker, одноразовый Alembic migrate и private PostgreSQL/Redis/S3. API readiness требует всех трёх data dependencies; web показывает отдельные подтверждённые состояния. Сгенерированные OpenAPI/TypeScript contracts обновлены вместе с API. Secrets и data volumes сохраняются при обычном запуске/остановке. В base profile опубликован только loopback web port. Добавлены scope-checked local/WSL scripts, workflow с SHA-pinned actions, actionlint, dependency и image audits.

**Полученные локальные свидетельства.**

| Проверка | Фактический результат |
|---|---|
| `pnpm check` | Exit 0: версии, TS, Ruff, документы (1120 checks, 49 numeric oracles), readonly contracts, web lint/types/9 tests, queue 11 tests, storage 17 tests |
| Actionlint 1.7.12 | Verified archive SHA-256; exit 0 на Windows amd64 |
| Исходное окружение, `stack.py check` | Реальный PostgreSQL: 79 backend tests; queue 4, S3 14, actual HTTP 2 — passed |
| `verify_stack.py --browser`, исходное окружение | Up/DB-down/Redis-down/S3-down/API-down и восстановление; 18 browser tests, actual HTTP на каждом состоянии; queue 4 и S3 14 после восстановления; credential values в logs не найдены |
| Чистый каталог | Новый source copy без `.git`, `.local`, `.venv`, `node_modules`; собственные project/volumes/credentials. Миграции exit 0, семь services healthy; backend 79, queue 4, S3 14, HTTP 2 — passed |
| Custom port через WSL | После исправления forwarding `FINSIGHT_WEB_PORT` фактический bind 127.0.0.1:3019; browser suite 3 passed |
| `pnpm audit` / pip-audit 2.10.1 | Exit 0; известных уязвимостей в проверенных зависимостях приложения не найдено |
| Итоговые образы после gosu remediation | На прежних volumes: семь services healthy, migrate exit 0; backend 79, queue 4, S3 14, HTTP 2 — passed |
| Итоговый HTTP failure/recovery, чистое окружение | Все пять состояний passed; восстановление без сброса volumes, queue 4/S3 14 повторно passed; credential values в logs не найдены |
| Итоговый browser smoke | 3 passed на исправленных образах; desktop/mobile осмотрены, существующий UI сохранён |
| Invalid project scope | Отказ до Docker operations; отчёт в изолированном temporary каталоге содержит passed=false и пустой список состояний |
| Итоговый local image audit | Exit 0; complete=true, 6 непустых inventories, gate_passed=true; исправимых HIGH/CRITICAL 0 |
| Итоговый GitHub CI, Ubuntu 24.04 | [Run 41712228374](https://github.com/Alikkkhx/finsight-b2b/actions/runs/41712228374), code 32b671f, conclusion=success. Locked installs/lint/types/contracts, fresh startup, backend 79, queue 4, S3 14, HTTP 2, 18 browser tests, recovery, dependency audits и image gate passed |

**Полный локальный inventory после исправлений.** Trivy 0.76.1 по immutable image IDs, без advisory exclusions. «Без fix» означает отсутствие FixedVersion в текущем scanner feed для выбранного release, а не доказанную безопасность.

| Образ | Packages | Все findings | Исправимые HIGH/CRITICAL | HIGH/CRITICAL без fix |
|---|---:|---:|---:|---:|
| SeaweedFS 4.52 | 275 | 3 | 0 | 0 |
| Backend runtime | 140 | 240 | 0 | 38 |
| PostgreSQL 18.6 + rebuilt gosu | 151 | 401 | 0 | 49 |
| Next standalone | 109 | 216 | 0 | 33 |
| HAProxy 3.2.26-alpine | 24 | 0 | 0 | 0 |
| Redis 8.10.3 | 78 | 183 | 0 | 44 |

Оставшиеся 164 HIGH/CRITICAL записи повторяются между образами; среди них 6 CRITICAL записей по трём CVE. Полные JSON сохранены локально в `.local/security/`, summary — `.local/validation/image-audit.json`. CI хранит свои sanitized validation artifacts 7 дней. Это не отчёт «уязвимостей нет» и не разрешение на банковский production. До пилота нужны новый актуальный scan, package/reachability review и решение по residual risks.

Конкретные CRITICAL: CVE-2025-7458 в libsqlite3 (backend/PostgreSQL), CVE-2026-6653 в libxml2 (PostgreSQL), CVE-2023-45853 в zlib (три Debian images). Для SQLite Debian bookworm отмечает affected/no-dsa; SQLite/XML не используются реализованными health routes, но это ограниченная оценка текущего кода, не exploit test. Для zlib Debian отдельно объясняет, что соответствующий contrib/minizip не собирается в binary packages этого release; запись сканера всё равно сохранена без suppression. Первичные данные: [SQLite tracker](https://security-tracker.debian.org/tracker/CVE-2025-7458), [libxml2 tracker](https://security-tracker.debian.org/tracker/CVE-2026-6653), [zlib tracker](https://security-tracker.debian.org/tracker/CVE-2023-45853).

**GitHub CI.** [Первый run](https://github.com/Alikkkhx/finsight-b2b/actions/runs/41708810216) для 15efded: locked install, toolchain/code/contracts, fresh stack, real suites, все browser failure/recovery states и dependency audits прошли. Image scanner завершился ошибкой, поэтому весь run имеет conclusion=failure; он не засчитан как полный успех. Artifact подтверждает stack.passed=true и image-audit.complete=false. В 80ee84f добавлены bounded diagnostics scanner-контейнера без application secrets, исправлена запись failed report при invalid project scope, уточнены host debug instructions.

[Второй run](https://github.com/Alikkkhx/finsight-b2b/actions/runs/41710302967) также conclusion=failure и не засчитан: diagnostics установили permission denied при чтении exported tar. На Linux docker save создаёт файл 0600 владельца runner, а scanner root с cap_drop=ALL не обходит DAC permissions. Исправление: chmod 0444 только своего image tar, отдельный read-only file mount вместо всего каталога; в finally возвращается 0600 перед unlink, включая Windows read-only attribute. Capabilities, read-only root и gate сохранены. Независимый probe на Linux ext4 с UID 1001 подтвердил: 0600 не читается контейнером с cap_drop=ALL, 0444 позволяет настоящему Trivy scan получить непустой inventory (24 packages HAProxy).

[Успешный полный run](https://github.com/Alikkkhx/finsight-b2b/actions/runs/41712228374) для 32b671f завершился conclusion=success. Скачаны и проверены artifacts: stack.passed=true, пять состояний, recovery=true, secret_values_in_logs=false; image-audit.complete=true, gate_passed=true, шесть непустых inventories с нулём исправимых HIGH/CRITICAL. Package/finding counts совпали с локальной таблицей. Все шесть browser suite invocations прошли по три теста; после recovery реальные queue/S3 повторно passed. Заключительный локальный повтор scanner после permission fix также exit 0, tar-файлы удалены. Code checks/Ruff/actionlint/doc links и staged credential-material check прошли. Проверочные local services остановлены без удаления volumes; исходное окружение и credentials сохранены.

**Исправленные дефекты.** PG health раньше мог принять временный init-only Unix socket за готовый сервер; теперь authenticated TCP SELECT. Старые CRLF password files читаются без изменения значения. Доступ nonroot к отдельным read-only file mounts обеспечен правами файлов внутри закрытого каталога. Порт из PowerShell явно передаётся в WSL как проверенный аргумент, без shell. Readiness больше не скрывает Redis/S3 и не называет любой их отказ отказом БД.

Image scan выявил HIGH CVE-2026-116587 в SeaweedFS 4.51; закреплён 4.52 с go-jose 4.1.6. Также выявлены исправимые HIGH в vendored msgpack/setuptools/urllib3 неиспользуемого base pip и brace-expansion/undici неиспользуемого base npm. Удалены сами неиспользуемые package managers из образов, а не записи scanner database/metadata. Повторный local scan подтвердил устранение этих блокирующих записей. Образы и зависимости приложения проверяются раздельно: успешный lockfile audit не заменяет image scan.

Первые попытки scan завершились ошибками нехватки tmpfs и несовместимости chmod с NTFS. Для scanner cache/temp введены отдельные POSIX Docker volumes; tar подключён read-only, JSON сохраняется через stdout; Docker socket/банковские data volumes сканеру не передаются. Ошибочный/пустой scan не считается успехом, итоговый файл начинается со статуса incomplete/failed. Порог исправимых HIGH/CRITICAL не ослаблялся.

Первый полный image audit завершился с failure: SeaweedFS 1, backend 5, web 6, PostgreSQL/gosu 26 исправимых HIGH/CRITICAL; HAProxy и Redis — 0. Это число записей сканера, а не подтверждённых exploit paths. Для PostgreSQL пересобран только gosu 1.20 актуальным Go 1.27.3; server/data формат не меняется. Подробности и upstream reachability caveat — в ADR-0015. После исправлений полный реальный набор повторно прошёл: backend 79, queue 4, S3 14, HTTP 2.

**Границы.** Только owned local synthetic environment; Docker Engine 29.9.2 в WSL Shannon, native Windows checks и Edge для browser suite. Это не production deployment и не Shannon pentest. Нет пользователей/tenant tables, upload API, банковских фактов, KPI или AI conclusions; финальные RLS/auth/financial acceptance, performance, restore и Shannon scan полного продукта остаются в соответствующих фазах. Исходные volumes и credentials не удалялись/не ротировались.
