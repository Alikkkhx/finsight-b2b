**План FinSight AI — один шаг за раз**

Рабочая база: [ТЗ v1.2](TECHNICAL_SPEC.md), [AGENTS](../AGENTS.md), [ADR](decisions/README.md). Ни одна строка плана не является самостоятельным разрешением к реализации. Для каждого шага нужны цель, критерии готовности, фактические проверки, исправления, отдельный commit и отчёт; затем остановка до подтверждения владельца.

**Текущая граница.** Шаг 2.11 сверяет промежуточные выдачи с явно выбранными версиями CSV заявок и договоров. Публикация для аналитики остаётся отдельным шагом. [ADR-0036](decisions/0036-disbursement-reconciliation.md) · [Приёмка](validation/step-2.11.md).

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
| 1.1 | SQLAlchemy organizations/branches, migration 0001, tenant transaction и RLS | Реальная DB: upgrade, head/drift, missing/cross-tenant SELECT/INSERT/UPDATE/DELETE, FK/constraints, owner FORCE, pool reuse; свежая БД и обратимость на отдельном пустом sandbox | 0.9 + явное указание владельца |
| 1.2 | Tenant-owned users/revision 0002, email normalization, Argon2id, safe projection | Real crypto/Unicode/input bounds; real DB tenant/owner/constraints/defaults; upgrade поверх 0001, свежая БД и отдельный rollback; code/contracts checks, commit/push/CI | 1.1 + явное указание владельца |
| 1.3 | Tenant audit/revision 0003, typed writer, append-only runtime, metadata allowlist | Real PostgreSQL RLS/FK/grants/server fields, success atomicity и denial survival, bounded lock/pool errors, fresh upgrade/rollback с сохранением identity; checks, commit/push/CI | 1.2 + явное указание владельца |
| 1.4 | Банковские роли/branch grants/extra permission, revision 0004 и внутренние access services | Independent role matrix; real PostgreSQL RLS/FK/grants, current scope/revoke, stale writes, audit rollback/denial, last-admin/read races, fresh rollback/re-upgrade; checks, commit/push/CI | 1.3 + явное указание владельца |
| 1.5 | Operator-only bootstrap новой организации/первого admin, opt-in CLI/profile без новой миграции | Hidden TTY input, Argon2id, complete atomic state/audit, runtime denial, repeat/no overwrite, concurrent winner, actual audit fault rollback и PTY; checks, commit/push/CI | 1.4 + явное указание владельца |
| 1.6 | Internal session lifecycle/revision 0005, JWT/refresh, atomic audit и file signing key | Real JWT/input/file tests; real PG RLS/FK/grants, expiry/status/version/reuse/races/audit rollback/pool, fresh migration guards/round-trip; commit/push/CI | 1.5 + явное указание владельца |
| 1.7 | Backend HTTP auth: cookie login/csrf/refresh/logout/me, private routing projection и durable limits/revision 0006 | Offline protocol; real PostgreSQL credentials/locks/audit/limits/privacy; actual HTTP/browser cookies/CSRF/reuse; migration backfill/round-trip; contracts/checks/commit/push/CI | 1.6 + явное указание владельца |
| 1.8 | Вход через сайт, рабочее пространство и доверенный edge | Реальные браузерные login, refresh из двух вкладок, отзыв и выход, отказ API, проверка IP и сети, commit/push/CI | 1.7 + явное указание владельца |
| 1.9 | API списка, создания, замены прав и блокировки сотрудников организации | Реальные PostgreSQL и HTTP. Вход созданного аналитика, tenant/branch scope, CSRF, last admin, отзыв сессий, конкуренция и откат аудита. Контракты, commit/push/CI | 1.8 + явное указание владельца |
| 1.10 | Экран «Сотрудники» и справочник филиалов на чтение | Администратор создаёт аналитика через сайт, проверяет его назначение, меняет доступ и блокирует учётную запись. Проверяются конфликт версий, роль, отзыв сессии и доступность интерфейса | 1.9 + явное указание владельца |
| 2.1 | Модели datasets и dataset_versions, миграция 0007 | Реальный PostgreSQL проверяет две версии, ограничения номера и ключа объекта, tenant RLS и составные ссылки. Откат проверяется на отдельной БД и отклоняет непустые таблицы | 1.10 + явное указание владельца |
| 2.2 | API загрузки UTF-8 CSV, резерв в PostgreSQL 0008 и оригинал в закрытом S3 | Реальные HTTP, PostgreSQL и S3. Сверяем байты и SHA‑256, права филиала, лимиты, повторы и восстановление после отказа записи | 2.1 + явное указание владельца |
| 2.3 | Разбор и предпросмотр конкретной версии CSV, аудит 0009 | Сверяем хеш, размер и формат оригинала, структурные ошибки и лимиты, свежие права филиала, отдельное разрешение на строки и безопасный аудит | 2.2 + явное указание владельца |
| 2.4 | Неизменяемые версии правил сопоставления для CSV выдач, ревизия 0010 | Сверяем заголовки проверенного оригинала, разрешённые правила, права филиала, повтор и конкуренцию версий, аудит новой редакции | 2.3 + явное указание владельца |
| 2.5 | Задания, попытки и outbox, ревизия 0011, чтение статуса | Реальные PostgreSQL и HTTP. Проверяем атомарность с аудитом, повтор, права филиала, безопасные поля, FORCE RLS и защиту истории при откате | 2.4 + явное указание владельца |
| 2.6 | Диспетчер outbox, воркер разбора CSV, защищённые попытки и восстановление, ревизия 0012 | Реальные PostgreSQL, Redis, Celery и S3. Проверяем оригинал, текущие права, потерю доставки, дубликаты, восстановление и лимит попыток | 2.5 + явное указание владельца |
| 2.7 | Автоматическая постановка разбора после загрузки CSV, ревизия 0013 | Реальные HTTP, PostgreSQL, S3 и Celery. Проверяем повторы, атомарность, права, совместимость квитанций и восстановление отправки | 2.6 + явное указание владельца |
| 2.8 | Внутренний сервис применения сопоставления CSV выдач | Реальные PostgreSQL и S3. Проверяем точность сумм, UTC, ошибки поздних строк, права и воспроизводимость | 2.7 + явное указание владельца |
| 2.9 | Отчёт качества CSV выдач, POST валидации, GET отчёта и миграция 0014 | Реальные PostgreSQL и S3. Проверяем чистый файл, поздние ошибки, дубли, полный счётчик, 1 000 примеров и изоляцию | 2.8 + явное указание владельца |
| 2.10 | Промежуточный импорт CSV выдач, миграция 0015 | Проверяем отчёт validated, точность строк, повтор, изоляцию и полный откат посреди записи | 2.9 + явное указание владельца |
| 2.11 | Сверка промежуточных выдач с версиями заявок и договоров, миграция 0016 | Проверяем отсутствующие ключи, несоответствие связей, лимит подробностей, целостность источников и изоляцию | 2.10 + явное указание владельца |

Это предварительные границы будущих шагов, не обещание выполнить их пачкой. В начале каждого уточняются файлы, совместимость и проверки; новый блокер может изменить разбиение с записью причины. Ранний health не утверждает готовность ещё не реализованных capabilities. Probe-задачи не подменяют бизнес-jobs Phase 2.

Продуктовый контекст 05.11.2026 сохранён в [разборе материала о Kompra](KOMPRA_PRODUCT_CONTEXT.md). При будущей декомпозиции учитывать запуск зарегистрированного расследования без промпта (Phase 3–4), связь quality/data/formula/run/evidence/report (Phase 2–6) и передачу продукта другому инженеру (Phase 7 и коммерческая приёмка). Расширение отраслей, connectors, Excel export, RAG и alerts требуют отдельных критериев и согласования.

| Фаза | Объём после отдельного разбиения на шаги | Критерий результата |
|---|---|---|
| 1 | Identity, организации/филиалы, сессии, роли/grants/permissions, audit | Реальный вход, scope/refresh/CSRF и tenant isolation; никакого автоматического банковского доступа Platform Admin |
| 2 | Canonical facts, customer links/segments, payment sources, ingestion/releases и durable jobs | Атомарный import/publish, version lineage, recovery и synthetic files через реальные сервисы |
| 3 | KPI/targets/calculations, DPD/customer metrics, transitions и dashboard | Независимые numeric oracles, корректные populations/cohorts и scopes |
| 4 | Два investigation сценария, evidence, bridges, cohort/payment checks | Оба сценария работают без LLM и показывают ограничения источников |
| 5 | Provider adapters/tools, typed claims, budgets и fallback | Неподтверждённые данные отклоняются; основной deterministic путь сохраняется |
| 6 | Credit Risk UX, PDF/CSV, aggregate/customer_detail | Отчёты соответствуют run и доступны по текущим permissions |
| 7 | E2E, performance, backup/restore, security review и demo packaging | Полная synthetic acceptance и фактические измерения; готовность банковского пилота оценивается отдельно |

Шаги 1.1–1.10 дали основу доступа для Phase 2. Шаги 2.1–2.8 добавляют каталог, приём оригинала, предпросмотр и сопоставление колонок CSV выдач, а также хранение и фоновое исполнение разбора. Остальные задачи Phase 2 и фазы 3–7 остаются в плане. Техническая Phase 0 принята в границах 0.9. Невыполненная обязательная проверка или блокирующий дефект останавливает переход. Исправления в уже разрешённом шаге выполняются до завершения без разрешения на каждый баг.

**Продуктовое уточнение 04.11.2026.** [Позиционирование и подготовка пилота](PRODUCT_STRATEGY.md) учитывают предложения владельца без изменения порядка фаз. При разбиении следующих шагов:

- Phase 1 сохраняет приоритет реальной авторизации, tenant/branch scopes и аудита. Изоляция VIP/retail/corporate внутри филиала не считается уже покрытой; её политика уточняется перед соответствующим пилотом.
- Phase 2 рассматривает Data Quality как видимый результат для сотрудника: coverage, ошибки, lineage и повторная публикация исправленного источника. CSV/XLSX — ограниченный вход демо; будущие коннекторы должны использовать те же canonical validation/publish services.
- Phase 3–4 доводят первую цепочку филиала 17 до evidence и обязательно реализуют второй customer-сценарий. Полная демонстрация обоих сценариев с PDF завершается после Phase 6; LLM не является предпосылкой расчётов и отчётов.
- Phase 7 готовит воспроизводимую демонстрацию, результаты измерений и ограничения. Сравнение трудозатрат/ROI опирается на одинаковые кейсы и ручную сверку, без обещаний «дни → минуты» до эксперимента.

Air-gapped deployment, локальная LLM, дополнительные банковские policies, DWH-коннекторы и формальный HITL approval требуют отдельных заданий перед соответствующим пилотом. Alerts, What-If, графовые/AML расследования, прогнозы, KZ и PPTX сохранены как расширения после подтверждённой потребности.

Первоначальная оценка трудозатрат v1.1 относилась к более узкому объёму. Перед предметной реализацией клиентской части нужна переоценка; тарифы/бюджет банка и требования диплома пока не определены и не угадываются.
