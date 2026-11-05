**Шаг 1.6 — внутренний жизненный цикл сессий**

Дата: 05.11.2026. Исходный commit: 018da22. Разрешение: реализовать согласованный bounded session service, проверить/исправить, commit/push/exact-HEAD CI и остановиться. Часть FS-006/007/008/009/025/027, процесс FS-029. [ADR-0021](../decisions/0021-session-lifecycle.md), [сессии](../sessions.md).

Объём: revision 0005/auth_sessions/refresh_tokens, FORCE RLS/composite FK/constraints/narrow grants; strict JWT/refresh protocol; trusted create, atomic rotate/revoke/reuse, authenticated caller transaction с fresh access; session audit catalog; random file signing key/API-only mount. PyJWT 2.15.1 — единственная новая dependency, остальные locked versions не менялись. HTTP login/tenant lookup/password adapter/cookies/CSRF/UI и следующие шаги не вводятся.

Фактические результаты локальной приёмки:

| Проверка | Результат |
|---|---|
| Offline sessions/key | 62 passed, настоящая PyJWT crypto, warnings as errors |
| Реальный session PostgreSQL suite | 43 passed, без DB/crypto mocks; повторно 43 passed на отдельном fresh sandbox |
| Полный backend после исправлений | 492 passed, warnings as errors: прежние 387 +62 offline +43 DB |
| Queue / S3 / HTTP / bootstrap PTY | 4 / 14 / 2 / 4 passed; runtime operator --help exit 0 |
| pnpm check / workflow lint | Exit 0: pinned toolchain, code/types/contracts/web/accounts/audit/access/bootstrap/sessions/queue/storage; 1705 doc/oracle/link checks, 166 Python files formatted |
| Browser / actual outages | 18 Playwright/axe checks, HTTP up/db-down/redis-down/s3-down/api-down и recovery; verify exit 0, queue/S3 повторно 4/14 passed |
| Isolation / logs | Actual mounts: signing key только API/checks; worker/web/migrate без ключа, operator config только migrator. stack.json passed=true/recovery=true/secret_values_in_logs=false |
| Local key access | Windows ACL auth directory: owner rights/SYSTEM/Administrators, без широких пользовательских grants; existing bytes сохранены |
| Migration | Main 0004→0005, head/drift и FORCE RLS/FK/grants/NULL constraints проверены; applied revision SHA-256 DC76D1FF60E749120AFD47C95EF9F1A185129125815B5837243B18512EA8BA12 не менялся после применения |

Первый полный backend: 491 passed/1 failed, причина — прежний fixed tablelist в test_api_database; ожидание дополнено двумя новыми таблицами, полный повтор успешен. Первичная fixture signing key имела неверную длину; исправлена fixture, guard не ослаблялся. Header/algorithm tests используют иначе корректные claims и настоящий ключ, чтобы исключить false-positive отказ по другой причине. Main runtime services healthy; старые applied migrations/volumes/passwords не менялись.

Проверяются: signature/alg/header/claim/expiry/key boundaries; hash-only persistence и exact absolute lifetime; default no customer permission; active org/user/version/expiry/logout/reuse; malformed/wrong-secret credentials не меняют чужую family; RLS owner/runtime/foreign inserts/FK/grants/SQL NULL checks; concurrent refresh и auth reader/logout, bounded busy lock; actual audit faults create/refresh/revoke/reuse, pool/isolation/context cleanup и caller error preservation.

Независимое whole-change review (executing-plans/code-reviewer): actionable findings не обнаружены. Дополнительно проверены malformed/deep headers и 90 signed claim variants. Ограничения reviewer: реальные PostgreSQL races/migration/container suites повторно им не запускались. Main acceptance выполняется основным агентом; review не заменяет тесты.

Fresh migration round-trip выполнен на новом finsight-step16-verify, exit 0/PASS marker. Проверены 36 existing Docker networks и 64 host/WSL routes, выбран свободный 10.254.16.0/24 для /28 networks. Первые две проверки helper остановились до создания ресурсов из-за сравнения normalized ipam fields; исправление касается только ignored test helper. Merged Compose после удаления ipam полей обеих моделей совпал с base: services/secrets/ports/internal flags не менялись. Canonical Compose/daemon и старые сети не менялись.

Последовательность fresh проверки: 0004 → synthetic bootstrap + snapshot original identity/hash/status/roles/audit → 0005/check → real create/access/rotate/reuse → nonempty session tables block downgrade → удаление только fixture session rows → оставшийся session audit отдельно блокирует downgrade → удаление только fixture session events → downgrade 0004 сохраняет original snapshot → re-upgrade 0005/check → 43 session DB tests. FORCE RLS не отключался. Все fixture UUID очищены; sandbox postgres остановлен, volumes сохранены.

Команды: pnpm check; uv run --locked python scripts/stack.py up/check --project finsight-step03 --wsl Shannon; uv run --locked python scripts/verify_stack.py --project finsight-step03 --wsl Shannon --browser (local Edge). WSL Shannon — Docker environment, не pentest scanner. Runtime signing-key factory проверяется exec в nonroot API без вывода key material и включён в stack.py check/CI.

Commit/push и успешный exact-HEAD CI обязательны; финальный SHA/run и sanitized artifacts проверяются и связываются в отчёте задачи. Pending/failed CI не считается passed. Финальный Shannon scan полного приложения не выполнялся в этом внутреннем foundation-шаге.

Перед commit: git diff --cached --check passed; 46 staged files только текущего шага. Семь local credentials, decoded signing key, их repr/SHA-256 не обнаружены в staged blobs. Locked package versions прежние, добавлен только PyJWT 2.15.1. Raw applied migration file не менялся; Git canonical LF отличается только CRLF→LF (проверено byte-for-byte), его SHA-256: 3bcd24e02962634213c19cfdeb42f7d61424ee9b4718165ba94db3eedc5a2731. Main preview оставлен running/healthy, отдельный migration sandbox остановлен без удаления volumes.

Ограничения: create_session требует trusted credential-verified caller; это не готовый веб-вход. Session routing IDs только для candidate lookup, hash proof до effects. Shared context — для работы на том же connection, не для вложенного Engine-based access writer; future management HTTP composition требует отдельной интеграции. Unknown credential attempts требуют будущего platform/login journal. Key rotation/retention jobs/production vault, полный CSRF/E2E и Shannon остаются будущими задачами.

Security semantics: одновременный повтор refresh отзывает family даже у winner; web обязан сериализовать refresh. При потере commit ack нельзя считать операцию откатившейся и автоматически повторять refresh. Audit outage откатывает security mutation и возвращает SessionError; отзыв при таком сбое не объявляется успешным. Сохраняются только synthetic fixtures с очисткой своих UUID, без постоянных тестовых admin credentials.
