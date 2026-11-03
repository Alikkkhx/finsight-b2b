**Шаг 1.2 — учётные записи сотрудников и password primitives**

Дата: 04.11.2026. Исходный commit: 79771ea. Разрешение владельца — выполнить ранее обозначенный 1.2 и завершить commit/push/CI, затем остановиться. Требования: account foundation FS-006, tenant FS-007, процесс FS-029. [ADR-0017](../decisions/0017-user-accounts-passwords.md), [identity](../identity.md).

**Объём.** Реальная users/revision 0002, organization FK/composite identity/email uniqueness, ENABLE/FORCE RLS, canonical ASCII email и bounded Argon2id, safe UserSummary. Новых HTTP/CLI endpoints, UI, login/сессий/ролей/аудита пользовательских операций нет. Existing revision 0001 не редактируется. Добавлены две прямые зависимости с точными версиями, uv.lock и offline/DB checks; текущий OpenAPI остаётся прежним.

**Проверки до реализации DB.** PyPI и первичная документация подтвердили argon2-cffi 25.1.0 и email-validator 2.3.0. Locked install на Python 3.14.10/Windows прошёл. Первый запуск обычного uv был отклонён version guard (0.12.3 вместо 0.13.6); затем использован существующий закреплённый toolchain без обновления системных инструментов. В unit harness исправлена попытка monkeypatch read-only instance методов PasswordHasher: теперь подменяются class methods только в negative tests. Production hashing/verification используют реальный crypto backend. Первые 43 offline tests passed, -W error.

**Фактические локальные результаты.**

| Проверка | Результат |
|---|---|
| Windows locked install / Linux runtime build | argon2-cffi 25.1.0, email-validator 2.3.0; новые transitive pins: bindings 26.1.0, cffi 2.1.1, dnspython 2.9.1, pycparser 3.12. У прежних lock packages версии не менялись, pnpm-lock и revision 0001 не изменены |
| Upgrade существующего finsight-step03 | 0001 → 0002 без удаления volumes/ротации credentials; migrate exit 0, семь runtime services healthy; Next production build passed |
| Финальный stack.py check | backend 194 passed (45 account offline и 31 real user DB cases входят в этот общий набор), Redis 4, S3 14, actual HTTP 2 passed |
| Новый finsight-step12 | До запуска не было его containers/volumes. Upgrade 0001 → собственные directory fixtures → upgrade 0002 → current/check → downgrade 0001 → users отсутствует, directories сохранены → upgrade 0002/check; passed. Полный backend сначала 189, после усиления тестов — 194 passed |
| Offline account tests | 45 passed с production crypto profile: salts/interoperability, boundaries/Unicode, wrong/corrupt/hostile hash, syntax/без сокетов, safe summary и sanitized failures |
| pnpm check | Exit 0: pinned toolchain, TS/Ruff, docs, readonly contracts/3 tests, web lint/types/9 tests, account 45, queue offline 11 и storage offline 17 passed |
| Dependency advisory audit | pip-audit 2.10.1 для locked runtime set: exit 0, no known vulnerabilities found; не заменяет image audit |
| Документы | 1322 checks: structure 281, links 992, independent numeric oracles 49, failures=[]; это doc check, не app tests |

Локальные проверки выполнялись на Python 3.14.10 Windows и Docker Engine 29.9.2/WSL Shannon Linux. Первые 189 tests прошли до добавления дополнительного corruption/network/valid-email coverage, затем затронутые наборы повторены. UI и публичный OpenAPI не менялись; новый browser run и image audit проверяются существующим CI после push. Итоговый CI статус должен быть подтверждён для отправленного commit в отчёте задачи; запуск/частичный scan не является успехом. Непройденный обязательный check не считается завершённым шагом.

Команды локальной приёмки из корня checkout: `uv sync --locked --all-packages`, `pnpm check`, `uv run --locked python scripts/stack.py up --project finsight-step03 --wsl Shannon`, `uv run --locked python scripts/stack.py check --project finsight-step03 --wsl Shannon`; dependency audit — `uvx pip-audit==2.10.1 --disable-pip --no-deps -r .local/requirements-audit12.txt` после locked export runtime requirements. Оба собственных project остановлены через stack.py stop без удаления volumes и изменения credentials. Текущий failed sandbox предыдущего 1.1 не затрагивался.

**Границы.** Примитив проверки пароля не является user authentication и не скрывает timing различия несуществующего пользователя; dummy verify/uniform HTTP errors, rate limits, bounded concurrency и safe async execution должны появиться до публичного login. Статусы/authorization_version пока только сохраняются. Account creation/activation/password change будут введены вместе с permissions и audit. Политика длины не является compromised-password blocklist или гарантией сложности. Hash envelope не доказывает правильность вычисления digest, а email syntax не доказывает владение адресом. Final Shannon scan полного приложения остаётся последующей проверкой.

Следующий шаг не начат. Итоговый commit берётся из git history и указывается в отчёте задачи; CI run подтверждается после push.
