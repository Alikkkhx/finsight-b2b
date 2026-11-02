**ADR-0010 — API factory, probes и безопасные ошибки**

Статус: принято в шаге 0.4. Дата: 02.11.2026. Реализация/проверки: [step-0.4](../validation/step-0.4.md). Требования: [ТЗ §12](../TECHNICAL_SPEC.md#section-12), [§15–17](../TECHNICAL_SPEC.md#section-15), [PLAN](../PLAN.md).

Контекст: до auth и бизнес-модулей нужен запускаемый HTTP foundation с диагностикой процесса/БД и безопасными отказами. Существующий SQLAlchemy/psycopg слой синхронный; менять его целиком ради двух health probes не требуется.

Решение: FastAPI factory и lifespan; environment-only Pydantic Settings, общий DatabaseSettings для API/Alembic, runtime credential files. Sync readiness route выполняется в worker thread pool через отдельный bounded runtime engine; live не зависит от PostgreSQL. На запуске проверяется конфигурация, но DB outage отображается 503 при работающем процессе. Engine закрывается в lifespan; startup не меняет schema/data. Каждый response коррелируется с новым server UUID. Pure ASGI boundary и типизированный error envelope скрывают exception/validation inputs. JSON logs строятся из фиксированного набора безопасных полей.

Альтернативы: синхронный DB вызов внутри async route блокировал бы event loop. Global engine при import затруднил бы lifecycle и isolated configuration tests. Авто-migrate/create_all/seed превратили бы startup в неконтролируемую запись. Универсальный exception/access-log formatter раскрыл бы raw URL/inputs. Полный async ORM, отдельный monitoring service и новые observability backends не требуются текущему объёму.

Последствия: local/test profile слушает только loopback; production/container profile потребует следующих согласованных изменений. У технического probe свой pool/timeouts, он не подменяет бизнес-сессии. Raw diagnostic context отсутствует в штатных logs; оператор использует event/code/request_id. Streaming/HTTP-server transport errors имеют отдельные ограничения. Default Swagger UI и TS client generation не вводятся. Подробности контрактов/запуска: [runtime](../api/runtime.md).

Проверки: реальный startup/HTTP, invalid config/credential files, health при рабочей/остановленной/восстановленной PostgreSQL, runtime role, no schema writes, 404/405/422/500/503, request IDs, concurrency, private input/credential absence в actual JSON logs, lifespan cleanup и frozen installs. TestClient transport закреплён на поддерживаемом HTTPX2 по текущей документации Starlette, warnings не скрываются. Дальнейшие business modules используют общие contracts и меняют спецификацию вместе с их реализацией.
