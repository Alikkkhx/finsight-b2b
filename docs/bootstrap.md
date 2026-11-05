**Первоначальное создание организации — шаг 1.5**

Оператор создаёт **новую** организацию и первого Organization Admin через одноразовый CLI. Это административный путь с migrator credential. Login, cookies/JWT, дальнейшее приглашение сотрудников и UI ещё не реализованы. [ADR-0020](decisions/0020-operator-bootstrap.md), [проверки](validation/step-1.5.md).

Сначала установить закреплённые инструменты по [development](development.md) и запустить свой synthetic stack по [run](run.md). Затем выполнить из корня checkout в своём интерактивном терминале:

```text
pnpm bootstrap --project finsight-dev --organization-slug demo-bank --organization-name "Demo Bank" --admin-email admin@example.com
```

Для текущего Windows/WSL окружения использовать существующий project:

```text
pnpm bootstrap --project finsight-step03 --wsl Shannon --organization-slug demo-bank --organization-name "Demo Bank" --admin-email admin@example.com
```

Имя WSL distro не означает запуск Shannon pentest. Helper проверяет локальный Docker context и принадлежность project checkout, запускает Compose profile operators; аргументы передаются списком без shell. Existing volumes и secret files сохраняются. Стандартный up не создаёт администратора.

Терминал запросит Admin password и Confirm admin password со скрытым вводом. Пароль — 15–128 Unicode code points, без strip/normalization; пробелы значимы. Хранится только salted Argon2id PHC по [политике 1.2](decisions/0017-user-accounts-passwords.md). Пароль вводит оператор лично; его не нужно передавать coding agent/в чат. CLI не поддерживает password flags/env/files/pipe; GetPassWarning завершает ввод до небезопасного fallback. Терминал с записью сеанса не подходит для настоящих credentials.

Slug — 1–63 lowercase ASCII буквы/цифры с одиночными внутренними дефисами. Name — 1–255 символов после trim, без control/format characters. Email нормализуется существующей ASCII-политикой, без DNS; владение ящиком не проверяется. Нет параметров roles/scope/status/organization_id/password_hash.

В одной READ COMMITTED transaction создаются organization active/KZT/Asia/Almaty, active user/version=1, только organization_admin membership и assigned scope, затем audit user.create/system. Organization/user/request UUID генерируются сервисом; audit UUID — PostgreSQL. Branch grants и дополнительных permissions, включая customer_evidence:read, нет. Organization Admin имеет bank-wide branch scope по политике 1.4, но клиентские строки требуют отдельного permission; новая организация филиалов ещё не имеет.

Success выводится после подтверждённого commit: JSON status=created и organization_id/admin_user_id/request_id/audit_id. Password/PHC/email/name/DB details не выводятся. UUID сохранить для администрирования; сами по себе они не предоставляют доступ.

| Exit | Значение |
|---|---|
| 0 | Подтверждено атомарное создание |
| 2 | Некорректные параметры/пароль/подтверждение либо нет безопасного TTY |
| 3 | Slug уже существует: операция ничего не меняет |
| 130 | Прерванный ввод/EOF; успех не подтверждён |
| 1 | Окружение/БД/аудит не подтвердили успех |

Global unique slug допускает одного concurrent winner. Existing tenant/user не обновляются: нет upsert, повышения роли, reset password или fallback на существующий email. Повтор успешного запроса возвращает conflict. Для другого нового tenant тот же email допускается правилами 1.2.

DB/audit failure откатывает transaction. При потере соединения во время commit результат может быть неизвестен: оператор проверяет UUID/slug через доверенное администрирование, не считает generic error доказательством rollback и не запускает auto reset. Механизма восстановления доступа к старому tenant в этом шаге нет.

Nonroot/read-only bootstrap container видит только database network и migrator-password; без ports/Redis/S3 secrets. Он существует только в opt-in operators profile и удаляется после запуска. Runtime API/worker не получают migrator credential/INSERT organizations. Владелец Docker/migrator остаётся доверенным оператором; RLS не заменяет защиту этого доступа. Новых таблиц/grants/миграций нет, head=0004.

pnpm check:bootstrap проверяет offline input/error contracts; pnpm check:db включает настоящий PostgreSQL bootstrap suite. stack.py check запускает полный backend, actual audit-fault/concurrency tests, Linux PTY suite и --help из runtime operator image. verify_stack.py проверяет resolved Compose isolation вместе с прежними failure/browser/recovery сценариями. Credentials тестовых пользователей синтетические; fixtures удаляют только свои UUID. Постоянный демо-администратор автоматически не создаётся.
