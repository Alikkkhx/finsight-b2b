**ADR-0009 — Роли PostgreSQL и начальный Alembic harness**

Статус: рабочее решение шага 0.3; проверка исполнения отражается в [журнале](../validation/step-0.3.md). Дата: 02.11.2026. Требования: [ТЗ §5](../TECHNICAL_SPEC.md#section-5), [§15](../TECHNICAL_SPEC.md#section-15), [PLAN](../PLAN.md).

Контекст: runtime не должен владеть финансовыми таблицами или обходить будущий RLS. Миграции должны воспроизводиться до появления предметной схемы, а разработка на host требует явного сетевого доступа к контейнеру.

Решение: PostgreSQL 18.6 official image с exact digest; private network без host ports в base Compose; отдельный host override с дополнительной bridge network и публикацией только на 127.0.0.1. Bootstrap superuser используется только для инициализации. Migrator владеет app/migration, runtime имеет узкие DML/default grants без членства в migration role. Версионная таблица в отдельной migration schema недоступна runtime. Password files генерируются локально и передаются Compose secrets; SQLAlchemy URL создаётся в памяти через URL.create. Пустой online-only Alembic graph без фиктивной initial business migration.

Альтернативы: единая superuser/owner роль упростила бы старт, но нарушила бы RLS boundary. Public bind сделал бы БД доступной сети. Alembic version table в app при общих DML default grants позволила бы runtime менять историю. create_all вместо миграций не даёт контролируемого upgrade path. Дополнительный API/worker image только ради этих проверок увеличил бы объём 0.3.

Последствия: нужны отдельные credentials и lifecycle init/rotation; local bind обязателен только при host-side проверках. Official image init не повторяется на существующем volume. RLS/tenant predicates и domain models добавляются вместе с соответствующими модулями Phase 1; готовность банковского контура не заявляется.

Проверки: real TCP authentication, migration/runtime privileges, empty upgrade/current/check, DML и Decimal, DDL/escalation/password denial, отсутствие публичного порта в base и loopback-only override, повторный запуск с сохранением данных. Команды и границы: [database](../database.md).
