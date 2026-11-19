**Внутренний сервис сессий — шаг 1.6**

Реализованы [service](../apps/api/app/modules/auth/sessions/service.py), [tokens](../apps/api/app/modules/auth/sessions/tokens.py), [models](../apps/api/app/modules/auth/sessions/models.py), [revision 0005](../apps/api/alembic/versions/0005_auth_sessions.py). Решение: [ADR-0021](decisions/0021-session-lifecycle.md), проверки: [1.6](validation/step-1.6.md). Это внутренняя основа; в 1.7 подключён private [HTTP adapter](auth-http.md) с password verification, bounded tenant lookup, cookies/CSRF/rate limiting. Public UI остаётся отдельным шагом.

**Интерфейсы.**

| Сервис | Контракт |
|---|---|
| create_session(engine, SessionSubject, codec) | Только доверенный caller после проверки credential; сверяет active org/user и expected_authorization_version. Возвращает SecretStr access/refresh после atomic commit |
| rotate_session(engine, refresh_token, codec) | Проверяет настоящий hash, single-use refresh; сохраняет consumed hash, successor и audit вместе. Expiry family не продлевается |
| revoke_session(engine, refresh_token) | Достоверный refresh отзывает только свою family, даже когда access JWT истёк. Повторный revoke возвращает false без нового event |
| authenticated_transaction(engine, access_token, codec) | Проверяет JWT и свежие DB session/status/version/scope, выдаёт context.connection/access/session_id и удерживает locks до окончания transaction |
| load_codec() | Читает отдельный signing key file, без default key и plaintext-env fallback |

SessionSubject содержит organization_id/user_id/expected_authorization_version/request_id от доверенного credential-verifying caller. Само наличие UUID не удостоверяет пользователя; передача этих полей напрямую из HTTP недопустима. User/password lookup и публичная выдача credentials в 1.6 отсутствуют.

**Криптография.** PyJWT 2.15.1 закреплён в manifest/uv.lock без изменения остальных dependency versions. Алгоритм только HS256, случайный 256-bit ключ, issuer=finsight-ai, audience=finsight-api, typ=at+jwt. Обязательные canonical identities и strict integer claims: sub/org/sid/ver/jti/iat/nbf/exp. Нет email/ролей/grants/PII. Access TTL до 600 с, ограничен expiry family. Подпись/alg/header/type/issuer/audience/expiry проверяются; недостоверные claims не используются как разрешение.

Refresh — fsr1 + organization/session/token UUID + 256 случайных bits. Routing UUID выбирают только candidate credential в RLS transaction; hash проверяется до доступа к account, изменения состояния, tenant audit или возврата результата. Digest — domain-separated SHA-256 полного высокоэнтропийного токена. Это не замена Argon2id для паролей. В БД отсутствуют plaintext access/refresh/signing key.

**Абсолютный lifetime — 7 дней от создания family.** Ротация не добавляет новый семидневный срок. SessionTokens.expires_at означает expiry family; не использовать его как TTL access cookie. Старые access JWT работают до своих 600 с, пока family активна; каждый запрос также сверяет DB state. Необходимость DB check сохраняется при валидной подписи.

При reuse проверенного consumed token family отзывается вместе с session.reuse audit, transaction коммитится, затем выдаётся SessionDenied. Поэтому два concurrent refresh могут дать одного winner и затем отозвать даже его новую pair. Web должен сериализовать refresh; grace window не предусмотрен. Неправильный secret даже с настоящими routing IDs не отзывает чужую family. Stale authorization_version/inactive user/org блокируют access; refresh атомарно отзывает такую session.

В session lifecycle метки `consumed_at` и `revoked_at` ограничены снизу временем создания соответствующей записи. При обратном сдвиге wall clock погашение или отзыв не откатываются из-за метки раньше создания. Это время фиксации security effect, а не доказательство фактического порядка всех событий. Абсолютный `expires_at`, проверки текущего доступа, single-use и атомарность аудита не меняются. Погашение/отзыв по-прежнему требуют проверки настоящего refresh hash; исправление не даёт исключений для истёкших JWT. [ADR-0040](decisions/0040-auth-clock-backsteps.md).

Successor JWT выпускается не раньше создания family и проверяется стандартным JWT validator до записи нового refresh и commit. Если часы БД опережают API и пара ещё недействительна, операция возвращает безопасный 503 и полностью откатывается; исходный refresh не погашается. Проверки nbf/iat/expiry сохраняют нулевой leeway.

**Transaction и locks.** READ COMMITTED принудителен; organization shared lock согласован с access 1.4, session mutation берёт exclusive advisory lock, reader — shared try-lock. Busy reader fail closed. Logout/reuse ждут окончания защищённой caller transaction. DB waits ограничены local lock/statement timeouts 3/10 с; это не полный wall-clock SLA.

В context выполняется работа на **том же context.connection**. Нельзя переносить access projection за transaction или вложенно вызывать Engine-based access mutators 1.4: они открывают отдельную transaction/exclusive org lock и получат ограниченный timeout. Будущий HTTP management adapter должен согласовать connection-aware auth/mutation в одной write transaction. Предварительная auth-проверка с последующей передачей голого actor UUID не заменяет проверку сессии при записи.

**Аудит.** session.create/refresh/revoke/reuse — фиксированные catalog events, resource=session, metadata только пустые changed_fields. Session resource UUID не имеет FK, чтобы сохранять историю/попытки. Success и security effects атомарны; audit failure откатывает change и даёт SessionError. Достоверные session credential denials сохраняются после rollback как anonymous access.check/NOT_AUTHENTICATED. Неизвестные/неверные credentials не создают tenant-owned events по неподтверждённым routing claims; future login adapter отвечает за безопасный журнал неизвестных попыток. Caller business errors внутри authenticated_transaction сохраняют свой тип/rollback.

**Ключ.** stack.py init/up вызывает init_local_auth.py и создаёт отсутствующий .local/auth/access-key: 64 lowercase hex characters, random 32 bytes, private directory/read-only file. Existing bytes не заменяются; неверный существующий file останавливает init. FINSIGHT_SESSION_KEY_FILE указывает путь, не plaintext secret. В Compose /run/secrets/session-key доступен только API/backend-check. Health-probe не читает ключ; worker/bootstrap/migrate/web не имеют его mount. Factory загружает его явно, без чтения при OpenAPI export или обычном импорте app. Key-ring/online rotation и production vault/backup policy — отдельная задача.

**Схема и операции.** auth_sessions и refresh_tokens имеют tenant-safe composite FK, ENABLE/FORCE RLS, expiry/version/revocation/hash checks и indexes. Runtime: SELECT/INSERT и UPDATE только revoked_at/revocation_reason либо consumed_at, без DELETE/DDL/перезаписи identity/expiry/hash. DB credential и signing key остаются доверенными серверными границами, не пользовательскими полномочиями.

Applied 0001–0005 не переписывать. Downgrade 0005 отклоняется PostgreSQL constraint validation при непустых session tables **или** session audit history, независимо от tenant context. Это защищает от молчаливого удаления истории. Допустим только проверенный empty-session rollback на отдельном disposable sandbox; существующие volumes не сбрасывать. Истёкшие/consumed hashes не удалять в течение family lifetime; retention job пока не реализован.

**Проверки.** pnpm check:sessions — настоящая криптография и file/strict-input tests без БД. pnpm check:db и stack.py check включают PostgreSQL session suite с races, revoke/status/version/expiry, RLS/FK/privileges, actual audit trigger faults и pool cleanup. Прежние bootstrap PTY/queue/S3/HTTP/browser suites сохраняются. Исходящий LLM/network доступ для сессий не используется.

При потерянном commit acknowledgement ошибка не доказывает rollback. Automatic retry refresh может законно вызвать reuse. Секреты нельзя логировать/класть в argv/URL/очередь; SecretStr/SecretBytes скрывают repr, но не очищают память. Полная web-аутентификация, CSRF и финальный Shannon scan не заявляются завершёнными этим шагом.

Интеграция 1.7: create_session_in_transaction принимает уже открытую tenant connection с org lock, не коммитит отдельно и не выполняет preflight password validation. HTTP login вызывает её после Argon2id в той же transaction. create_session(engine,...) сохраняется для trusted internal callers. refresh_session_binding — read-only проверка настоящего refresh hash (включая consumed history) для CSRF bootstrap; не выдаёт access и не изменяет family. Реальное reuse revoke остаётся в POST refresh после CSRF.
