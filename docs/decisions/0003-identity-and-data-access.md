**ADR-0003 — Tenant/branch isolation и customer detail**

Статус: принято для демо. Дата: 01.11.2026. Реализация: запланирована. Требования: [ТЗ §6](../TECHNICAL_SPEC.md#section-6), [§15](../TECHNICAL_SPEC.md#section-15).

Контекст: один customer может иметь кредиты разных филиалов; общий идентификатор не должен раскрывать их скрытую часть. Platform operator не равен банковскому пользователю.

Решение: один tenant на банковский user, login slug+email; RBAC, explicit branch grants, серверная проверка текущей сессии и scope. Tenant-owned FK включают organization. RLS fail-closed и SET LOCAL внутри транзакции; runtime не owner/superuser/BYPASSRLS. Branch scope применяется до aggregates/customer flags. `customer_evidence:read` выдаётся явно допустимым банковским ролям; Viewer-only и Platform Admin его не получают. Reports aggregate/customer_detail и required scope проверяются при каждой выдаче.

Auth baseline: Argon2id, access 10 минут, refresh-family absolute lifetime 7 дней, single-use hash/rotation/revocation; HttpOnly/Secure/SameSite cookies, CSRF/Origin. Tenant lookup до входа строго ограничен и не даёт доступа к финансовым строкам. MFA/SSO банковского пилота определяется отдельным profile.

Альтернативы: только UI filters или только application filters не выполняют требование независимой DB-защиты. Автоматический общий customer flag нарушил бы branch privacy. Полностью отдельная БД на tenant может потребоваться при пилоте, но не заменяет проверки приложения.

Последствия: усложняются joins, pool/transaction handling, cache keys и downloads. Назначение дополнительных прав аудируется; при отзыве доступа к части run scope весь соответствующий immutable result недоступен. Псевдонимизация не равна анонимности.

Проверки: cross-tenant read/write/FK/join, missing context, connection reuse, один customer в двух филиалах, revoked detail permission, Viewer denial, report/cache/job/evidence paths. Юридическая и банковская пригодность не подтверждается этим ADR.
