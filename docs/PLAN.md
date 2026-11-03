**План FinSight AI — один шаг за раз**

Рабочая база: [ТЗ v1.2](TECHNICAL_SPEC.md), [AGENTS](../AGENTS.md), [ADR](decisions/README.md). Ни одна строка плана не является самостоятельным разрешением к реализации. Для каждого шага нужны цель, критерии готовности, фактические проверки, исправления, отдельный commit и отчёт; затем остановка до подтверждения владельца.

**Текущая граница.** Техническая приёмка Phase 0 пройдена в 0.9: общий Compose, one-shot migrations, тройной readiness, полный CI и controlled HTTP/browser failure/recovery. Фактические свидетельства и ограничения: [step-0.9](validation/step-0.9.md), команды: [run](run.md). Продуктовые Identity/analytics/jobs/uploads ещё не реализованы. Phase 1 не начата и требует отдельного разбиения/указания владельца.

| Шаг | Ограниченный результат | Приёмка своего объёма | Зависимость |
|---|---|---|---|
| 0.1 | ТЗ v1.2, AGENTS, architecture/ADR, требования, численные oracle и журнал | Согласованы оба сценария, scopes, роли, API, порядок фаз; ссылки и арифметика проверены; нет app scaffolding | README и ТЗ v1.1 |
| 0.2 | Минимальная структура monorepo и инструменты зависимостей | Выбраны проверяемые runtime/package-manager versions, frozen install воспроизводится; нет будущих API | 0.1 + отдельное разрешение |
| 0.3 | PostgreSQL dev service и Alembic harness | Подключение к реальной БД, разделение runtime/migration roles, запуск пустого механизма миграций; без предметных таблиц | 0.2 |
| 0.4 | FastAPI shell, конфигурация, безопасные ошибки и health | Реальный live/ready для подключённых обязательных зависимостей, отказ БД виден; никаких business endpoints | 0.3 |
| 0.5 | OpenAPI → TypeScript pipeline для существующих endpoints | Генерация клиента воспроизводима, ошибки/типы соответствуют API | 0.4 |
| 0.6 | Next.js shell и вызов реального health API | Web build/typecheck и browser smoke; нет фиктивных финансовых данных | 0.5 |
| 0.7 | Redis/Celery техническая интеграция | Worker из того же backend-кода выполняет probe через реальную очередь; отказ диагностируется | 0.4 |
| 0.8 | Приватный S3 через SeaweedFS и adapter | Put/Get/Head/Delete технического объекта, anonymous denial, безопасные сетевые настройки | 0.4 |
| 0.9 | Совместный Compose, CI и инструкции чистого запуска | Все реализованные сервисы и проверки проходят; ready проверяет DB/Redis/S3; нет публичных чувствительных ports | 0.6–0.8 |

Это предварительные границы будущих шагов, не обещание выполнить их пачкой. В начале каждого уточняются файлы, совместимость и проверки; новый блокер может изменить разбиение с записью причины. Ранний health не утверждает готовность ещё не реализованных capabilities. Probe-задачи не подменяют бизнес-jobs Phase 2.

| Фаза | Объём после отдельного разбиения на шаги | Критерий результата |
|---|---|---|
| 1 | Identity, организации/филиалы, сессии, роли/grants/permissions, audit | Реальный вход, scope/refresh/CSRF и tenant isolation; никакого автоматического банковского доступа Platform Admin |
| 2 | Canonical facts, customer links/segments, payment sources, ingestion/releases и durable jobs | Атомарный import/publish, version lineage, recovery и synthetic files через реальные сервисы |
| 3 | KPI/targets/calculations, DPD/customer metrics, transitions и dashboard | Независимые numeric oracles, корректные populations/cohorts и scopes |
| 4 | Два investigation сценария, evidence, bridges, cohort/payment checks | Оба сценария работают без LLM и показывают ограничения источников |
| 5 | Provider adapters/tools, typed claims, budgets и fallback | Неподтверждённые данные отклоняются; основной deterministic путь сохраняется |
| 6 | Credit Risk UX, PDF/CSV, aggregate/customer_detail | Отчёты соответствуют run и доступны по текущим permissions |
| 7 | E2E, performance, backup/restore, security review и demo packaging | Полная synthetic acceptance и фактические измерения; готовность банковского пилота оценивается отдельно |

Никакая фаза сейчас не объявляется реализованной. Невыполненная обязательная проверка или блокирующий дефект останавливает переход. Исправления в уже разрешённом шаге выполняются до завершения без разрешения на каждый баг. Полное отсутствие неизвестных дефектов не обещается.

Первоначальная оценка трудозатрат v1.1 относилась к более узкому объёму. Перед предметной реализацией клиентской части нужна переоценка; тарифы/бюджет банка и требования диплома пока не определены и не угадываются.
