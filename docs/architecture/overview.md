**Архитектура FinSight AI**

Обновлено 07.11.2026. Шаг 1.8 подключает сайт к готовому HTTP auth через HAProxy. Edge принимает loopback запросы сайта, передаёт пять auth путей в FastAPI и устанавливает доверенный IP для durable admission. Workspace запрашивает текущую роль и организацию у backend. [ТЗ v1.2](../TECHNICAL_SPEC.md) · [ADR-0023](../decisions/0023-web-auth-edge.md) · [Приёмка 1.8](../validation/step-1.8.md) · [Запуск](../run.md).

Шаг 1.9 расширяет разрешённые маршруты edge для API сотрудников. Backend выводит организацию и полномочия администратора из актуальной сессии. Управление доступом использует существующие транзакции, RBAC, RLS и аудит. [ADR-0024](../decisions/0024-staff-management-api.md).

В 1.10 экран сотрудников использует тот же origin, API 1.9 и постраничный справочник филиалов. Проверка текущей учётной записи и отправка запроса выполняются под общей браузерной блокировкой с операциями входа и выхода. Backend проверяет роль и принадлежность записей организации для каждого запроса. [ADR-0025](../decisions/0025-staff-workspace.md).

Шаг 2.1 добавляет слой метаданных для исходных файлов. PostgreSQL связывает версию с набором своего филиала, а SHA-256 и ключ закрытого объекта сохраняют ссылку на источник. Tenant RLS защищает чтение и запись метаданных. [ADR-0026](../decisions/0026-dataset-metadata.md).

В 2.2 загрузка CSV проходит через проверку доступа к филиалу, резервирование серверного ключа, условный PUT в S3 и транзакцию версии с аудитом. Резерв сохраняет связь с оригиналом между транзакциями. [ADR-0027](../decisions/0027-csv-upload.md).

В 2.3 предпросмотр читает конкретную версию через S3-адаптер и проверяет структуру CSV. Для выдачи результата сервис повторно проверяет доступ и пишет событие аудита. Загрузка и предпросмотр делят один слот временных файлов на процесс API. [ADR-0028](../decisions/0028-csv-preview.md).

В 2.4 сервис сопоставления проверяет заголовки того же оригинала и сохраняет декларативные правила выдач в отдельной неизменяемой редакции. Для новой редакции используются ожидаемый номер версии, канонический SHA-256 и общая транзакция записи с аудитом. [ADR-0029](../decisions/0029-dataset-mappings.md).

В 2.5 ревизия `0011` добавляет таблицы заданий, попыток и событий outbox. Внутренний сервис в актуальной авторизованной транзакции сохраняет `parse_file` для конкретной версии CSV в доступном активном филиале. Задание, событие `job.requested` и аудит `job.queue` фиксируются вместе. Edge направляет запрос статуса в FastAPI, который проверяет текущий доступ к филиалу и право владельца задания или администратора организации. [ADR-0030](../decisions/0030-durable-job-storage.md) · [Контракт статуса](../api/jobs.md).

В 2.6 ревизия `0012` добавляет закрытое расписание outbox и управляемые PostgreSQL переходы попыток. Диспетчер получает ограниченную партию заданий и отправляет в Redis только UUID каждого задания. Worker проверяет права инициатора перед чтением оригинала и перед сохранением результата, сверяет целостность объекта и использует общий CSV-парсер. Результат разбора хранится в PostgreSQL как число строк и столбцов. Ответ API статуса остаётся прежним. [ADR-0031](../decisions/0031-parse-job-execution.md) · [Очередь](../queue.md).

В 2.7 HTTP-загрузка сохраняет версию CSV, задание разбора, outbox и аудит одной транзакцией. Повтор возвращает идентификаторы из квитанции, а диспетчер публикует задание после commit. [ADR-0032](../decisions/0032-upload-parse-jobs.md).

Два пользовательских результата: расследовать невыполнение плана выдач и объяснить наблюдаемое изменение числа/доли клиентов с DPD30+. Оба должны воспроизводиться из сохранённых версий без LLM. Сотрудник видит расчёты, источники и границы выводов; система не принимает кредитные решения.

```mermaid
flowchart TD
    User[Пользователь] --> Web[Next.js]
    Web --> API[FastAPI: identity и авторизация]
    API --> Ingestion[Ingestion и Data Quality]
    API --> Investigation[Investigation service]
    API --> AI[AI orchestrator]
    AI --> Tools[Typed tools и permissions]
    Tools --> Investigation
    AI -. разрешённые агрегаты .-> Provider[LLM adapter]
    Investigation --> Analytics[KPI и Credit Risk]
    Analytics --> PG[(PostgreSQL)]
    Investigation --> Evidence[Runs, calculations, evidence]
    Evidence --> PG
    Evidence --> Reports[Reports]
    Reports --> Storage[(Private S3)]
    Ingestion --> Storage
    Ingestion --> PG
    API --> Jobs[Jobs и outbox в PostgreSQL]
    Jobs --> Dispatcher[Dispatcher и recovery]
    Dispatcher --> Redis[(Redis)]
    Redis --> Worker[Celery: тот же backend-код]
    Worker --> Ingestion
    Worker --> Investigation
    Worker --> Reports
```

**Границы ответственности.**

| Модуль | Владеет | Не делает |
|---|---|---|
| auth / organizations / branches | Identity, sessions, RBAC/grants/permissions, организации и справочники | Не выдаёт platform operator автоматический доступ к банковским данным |
| ingestion / data_quality | Сырые файлы, mapping, canonical/versioned facts и release validation | Не публикует невалидную часть набора и не рассчитывает альтернативные финансовые KPI |
| kpi | Definitions/targets, sales/calendars/cohorts, calculations и сравнения | Не обращается к LLM и не исполняет пользовательскую формулу |
| credit_risk | Loan/customer metrics, transitions, cohort/payment checks | Не ведёт клиентские счета и не переписывает источник DPD |
| investigations | Run snapshot, план проверок, findings/evidence | Не превращает association в причинный факт |
| ai | Intent/tools, provider policy, typed claims validation | Не имеет прямого SQL/shell/URL доступа и не расширяет scope |
| reports | Документ из run, classification, checksum и защищённая выдача | Не пересчитывает историю по текущему mutable latest |
| audit | Append-only операционные события без raw secrets/строк | Не становится источником банковских фактов |

Один backend codebase и один набор доменных сервисов. HTTP и worker являются адаптерами вызова этих сервисов. `analytics/` содержит чистые общие примитивы; каждый KPI имеет одного владельца. Вызовы между модулями — через services/DTO, без обхода прав чужим repository. Web использует OpenAPI-generated client, а финансовая истина остаётся на backend.

Текущий [contracts pipeline](../api/contracts.md): FastAPI factory → canonical OpenAPI → generated TypeScript → openapi-fetch client. Экспорт не запускает lifespan и не требует БД/секретов; read-only check сравнивает checked-in JSON/типы с backend. Клиент собирается отдельным workspace, проверяется на реальном health API, не содержит дублированных DTO и не реализует будущую авторизацию.

Текущий [web shell](../web.md) выполняет health requests в Server Components через этот клиент. Браузер обращается только к Next.js origin; server-only origin backend валидируется и не раскрывается. No-store/timeout/redirect policy и runtime guards не позволяют показать неподтверждённую готовность. Web не получает DB credentials и не становится вторым владельцем business logic. [ADR-0012](../decisions/0012-web-shell.md).

**Путь одного результата.** Приватный файл → dataset version/mapping → quality report → staging → validated release → атомарная публикация → frozen run manifest/target/definition → calculation → evidence/finding → report. Новые источники создают новую версию. Удаление по retention учитывает ссылки и восстановление; старый run не использует автоматически новую методику.

Run для нескольких филиалов хранит явный manifest branch→release. Для customer counts нужны согласованные tenant-stable keys, даты и criterion. Scope накладывается на кредиты до вычисления customer flags/dedup. На уровне клиента не создаётся глобальный флаг, доступный всем филиалам.

**Контекст и границы доверия.** Actor/tenant/branch scopes формирует backend после проверки identity. Каждая API/worker transaction устанавливает tenant context через SET LOCAL; runtime DB role не обходит RLS. Branch predicates, customer_evidence permission, report classification и cache keys проверяются дополнительно. Владение UUID или наличие одного доступного кредита не открывает чужой объект.

Внешние файлы и текстовые labels — данные. LLM использует только явно разрешённые tools/aggregates; ошибки модели возвращают deterministic result. Data detail и pseudo-identifiers не отправляются внешнему провайдеру по умолчанию. Документ renderer получает escaped local HTML/resources и не ходит во внешнюю сеть.

**Хранение и отказы.** PostgreSQL хранит версии источников и состояние заданий с outbox. Приватное S3 хранит оригиналы. Redis служит транспортом и допускает повторную доставку. Диспетчер возвращает к обработке задания после потерянной доставки или истечения срока попытки. PostgreSQL принимает результат только от действующей попытки, поэтому повторное сообщение и запоздавший воркер не перезаписывают результат. Проектная схема предусматривает PDF в S3 и обработку гонки между отменой и завершением до финального commit.

Загрузка и предпросмотр используют закрытый S3-адаптер. SeaweedFS mini listeners на loopback. Отдельный HAProxy TCP boundary открывает S3 для internal storage network без host ports. Адаптер использует типизированные ключи, ограниченные временные файлы и проверку SHA-256. Право на версию определяется в PostgreSQL. [Хранилище](../storage.md) · [ADR-0014](../decisions/0014-private-object-storage.md).

Техническая probe и `parse_file` используют одну очередь Redis/Celery. Worker health проверяет реальный round-trip, отдельный checks profile проверяет исполнение заданий. HTTP readiness проверяет PostgreSQL/Redis/S3. Автоматическая постановка заданий после операций с CSV, применение правил сопоставления и импорт относятся к следующим шагам. [Очередь](../queue.md) · [ADR-0013](../decisions/0013-system-queue.md) · [ADR-0015](../decisions/0015-compose-ci-readiness.md).

**Развёртывание демо.** Next.js, API, worker и `job-dispatcher` плюс PostgreSQL, Redis и SeaweedFS в Compose. Диспетчер использует общий backend image и подключается только к PostgreSQL и Redis. Один origin для web/API; инфраструктурные endpoints не публикуются наружу по умолчанию. Runtime/tooling версии закреплены в 0.2, остальные зависимости и image versions проверяются вместе с вводом соответствующих компонентов. Для synthetic local HTTP допустимо явное development исключение; pilot profile потребует TLS, encryption, approved data perimeter и операционные проверки.

Цели p95/импорта/run и backup RPO/RTO определены в [ТЗ §17](../TECHNICAL_SPEC.md#section-17), но ещё не измерены. Одноузловое демо имеет ограничение доступности и не обещает банковский SLA. Главные риски: качество/сопоставимость источников, полнота customer identity, обход scope и неидемпотентные повторения задач; каждому соответствуют отрицательные приёмочные проверки.

В 2.14 неизменяемые публикации и активный указатель филиала сохраняются вместе с аудитом. Backend повторно проверяет оригиналы вне транзакции, затем блокирует строку филиала и сверяет явный parent. Исторические черновики и проверки не меняются. [ADR-0039](../decisions/0039-release-publication.md).
