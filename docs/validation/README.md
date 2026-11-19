**Журнал проверок**

| Шаг | Отчёт | Что проверяется |
|---|---|---|
| 0.1 | [step-0.1](step-0.1.md) | Документы, ссылки/структура, согласованность требований, численные эталоны |
| 0.2 | [step-0.2](step-0.2.md) | Workspaces, версии, frozen/locked install, проверки tooling и отрицательные случаи |
| 0.3 | [step-0.3](step-0.3.md) | PostgreSQL/Alembic и роли; актуальный статус обязательных DB checks в отчёте |
| 0.4 | [step-0.4](step-0.4.md) | API/config/errors/logs, настоящий HTTP и DB outage/recovery |
| 0.5 | [step-0.5](step-0.5.md) | Offline export, generated types/client, strict consumer, drift и real API smoke |
| 0.6 | [step-0.6](step-0.6.md) | Next.js shell, build/type/lint, настоящий API в браузере и outage/recovery |
| 0.7 | [step-0.7](step-0.7.md) | Redis ACL, shared Linux Celery worker, реальная задача и outage/recovery |
| 0.8 | [step-0.8](step-0.8.md) | Private S3, реальные операции/denials/integrity и сетевой периметр |
| 0.9 | [step-0.9](step-0.9.md) | Общий Compose/CI, чистый запуск, triple readiness и реальные HTTP/browser outages |
| Продуктовое уточнение 04.11.2026 | [product-review](product-review-2026-11-04.md) | Конкурентные утверждения, приоритеты демо/пилота, согласованность документов; без начала Phase 1 |
| 1.1 | [step-1.1](step-1.1.md) | Organizations/branches, migration 0001, настоящие tenant RLS/constraints/pool tests, upgrade и отдельный пустой migration sandbox |
| 1.2 | [step-1.2](step-1.2.md) | Users/revision 0002, email/Argon2id/safe projection, настоящий PostgreSQL и upgrade/rollback собственного объёма |
| 1.3 | [step-1.3](step-1.3.md) | Tenant audit/revision 0003, append-only runtime, payload allowlist, atomic success/independent denial, реальная DB и отдельный migration round-trip |
| 1.4 | [step-1.4](step-1.4.md) | Bank RBAC/branch scope, revision 0004, versioned audited mutations, реальные RLS/FK и concurrency guards |
| 1.5 | [step-1.5](step-1.5.md) | Operator-only новый tenant/admin, hidden TTY/Argon2id, atomic audit, repeats/races и настоящий Linux PTY |
| 1.6 | [step-1.6](step-1.6.md) | Internal JWT/session family/refresh, FORCE RLS, real races/audit faults, key isolation и migration guard |

Для чистого checkout сначала следовать [development](../development.md), затем выполнить `pnpm check` и `git diff --check`. Отдельная проверка документов: `uv run --locked python docs/validation/check_documents.py`. Скрипт использует только стандартную библиотеку Python; он читает файлы и ничего не меняет. Это вспомогательное средство, не приложение и не бизнес-реализация.

[expected_acceptance.json](expected_acceptance.json) хранит заранее определённые значения sales/risk/customer/payment примеров. Проверка их арифметики не доказывает работоспособность будущего API, RLS, worker или UI. Mocks/fixtures не заменяют реальные интеграционные проверки последующих шагов.

Каждый будущий отчёт содержит цель/границы, requirement IDs, изменённые файлы, точные команды, фактические результаты, исправленные дефекты и ограничения. Ссылка на commit даётся в отчёте задачи; commit, содержащий запись, также определяется через git history. Не указывать выдуманный SHA или непроведённый тест.

[Шаг 1.7 — backend HTTP-аутентификация](step-1.7.md): credential/session atomicity, cookies/CSRF/Origin, durable limits, private routing projection, real PostgreSQL/HTTP/browser и migration round-trip.

[Шаг 1.8 — вход через сайт](step-1.8.md) включает edge, проверку доверенного IP, рабочее пространство и браузерную приёмку.

[Шаг 1.9 — API сотрудников](step-1.9.md) включает управление учётными записями, контроль версии прав и проверку отзыва сессий.

[Шаг 1.10 — экран сотрудников](step-1.10.md) включает браузерный сценарий управления доступом и справочник филиалов.

[Шаг 2.1 — учёт наборов данных и версий](step-2.1.md) включает миграцию 0007, ограничения метаданных и изоляцию на PostgreSQL.

[Шаг 2.2 — загрузка оригинала CSV](step-2.2.md) включает ревизию 0008 и проверку на HTTP, PostgreSQL и закрытом S3.

[Шаг 2.3 — разбор и предпросмотр CSV](step-2.3.md) включает ревизию 0009, проверку структуры оригинала и отдельное разрешение на образцы строк.

[Шаг 2.4 — сопоставление колонок CSV выдач](step-2.4.md) включает ревизию 0010, проверку заголовков, прав, ограниченных правил и конкуренции редакций.

[Шаг 2.5 — хранение фоновых заданий и чтение статуса](step-2.5.md) включает ревизию 0011, PostgreSQL outbox, атомарную постановку с аудитом и проверку доступа к истории.

[Шаг 2.6 — фоновый разбор CSV с восстановлением](step-2.6.md) включает миграцию 0012, диспетчер, попытки, отказ и повторную доставку.

[Шаг 2.7 — автоматический разбор CSV после загрузки](step-2.7.md) включает совместимость квитанций, атомарную постановку и реальные HTTP и Celery.

[Шаг 2.8 — применение сопоставления к CSV выдач](step-2.8.md) включает проверку точных сумм, времени UTC, редакции, доступа и ошибок строк.

[Шаг 2.9 — отчёт о качестве CSV выдач](step-2.9.md) включает миграцию 0014, ошибки значений, дубли и изоляцию отчётов.

[Шаг 2.10 — промежуточный импорт CSV выдач](step-2.10.md) включает повтор, права, проверку целостности и полный откат записи.

[Шаг 2.11 — сверка выдач с заявками и договорами](step-2.11.md) проверяет связи, версии источников, полноту отчёта и права доступа.

[Шаг 2.12 — черновик выпуска данных](step-2.12.md) проверяет фиксацию входов, доступ, повтор и атомарный аудит.

[Шаг 2.13 — валидация выпуска данных](step-2.13.md) проверяет исходники, покрытие, сохранение результата и безопасность.

[Шаг 2.14 — публикация выпуска](step-2.14.md) проверяет parent, повторы, конкуренцию и атомарное переключение с аудитом.

[Шаг 2.15 — CSRF и session lifecycle](step-2.15.md) проверяет обратный сдвиг часов, строгие сроки, погашение и отзыв сессии.
