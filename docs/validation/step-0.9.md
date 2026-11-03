**Шаг 0.9 — совместный Compose, CI и чистый запуск**

Дата начала: 02.11.2026; продолжение проверок: 04.11.2026. Указание владельца: «давай к 0.9 приступим». Граница: завершение технического фундамента Phase 0; без Identity, domain tables или следующей фазы. Требования: части FS-002/FS-022/FS-023/FS-025, процесс FS-029. Решение: [ADR-0015](../decisions/0015-compose-ci-readiness.md), команды: [run](../run.md).

Статус: локальные проверки выполнены частично; повторный image audit после исправлений и фактический GitHub run ещё требуются. Эта запись пока не является финальной приёмкой. Phase 1 не начата.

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

**Исправленные дефекты.** PG health раньше мог принять временный init-only Unix socket за готовый сервер; теперь authenticated TCP SELECT. Старые CRLF password files читаются без изменения значения. Доступ nonroot к отдельным read-only file mounts обеспечен правами файлов внутри закрытого каталога. Порт из PowerShell явно передаётся в WSL как проверенный аргумент, без shell. Readiness больше не скрывает Redis/S3 и не называет любой их отказ отказом БД.

Image scan выявил HIGH CVE-2026-116587 в SeaweedFS 4.51; закреплён 4.52 с go-jose 4.1.6. Также выявлены исправимые HIGH в vendored msgpack/setuptools/urllib3 неиспользуемого base pip и brace-expansion/undici неиспользуемого base npm. Удалены сами неиспользуемые package managers из образов, а не записи scanner database/metadata. Повторный scan обязан подтвердить результат. Образы и зависимости приложения проверяются раздельно: успешный lockfile audit не заменяет image scan.

Первые попытки scan завершились ошибками нехватки tmpfs и несовместимости chmod с NTFS. Для scanner cache/temp введены отдельные POSIX Docker volumes; tar подключён read-only, JSON сохраняется через stdout; Docker socket/банковские data volumes сканеру не передаются. Ошибочный/пустой scan не считается успехом, итоговый файл начинается со статуса incomplete/failed. Порог исправимых HIGH/CRITICAL не ослаблялся.

Первый полный image audit завершился с failure: SeaweedFS 1, backend 5, web 6, PostgreSQL/gosu 26 исправимых HIGH/CRITICAL; HAProxy и Redis — 0. Это число записей сканера, а не подтверждённых exploit paths. Для PostgreSQL пересобирается только gosu 1.20 актуальным Go 1.27.3; server/data формат не меняется. Подробности и upstream reachability caveat — в ADR-0015. После первых исправлений полный реальный набор повторно прошёл: backend 79, queue 4, S3 14, HTTP 2.

**Границы.** Только owned local synthetic environment; Docker Engine 29.9.2 в WSL Shannon, native Windows checks и Edge для browser suite. Это не production deployment и не Shannon pentest. Нет пользователей/tenant tables, upload API, банковских фактов, KPI или AI conclusions; финальные RLS/auth/financial acceptance, performance, restore и Shannon scan полного продукта остаются в соответствующих фазах. Исходные volumes и credentials не удалялись/не ротировались.
