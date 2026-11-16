**Web shell — шаг 0.6**

Шаг 1.10 добавляет экран `/workspace/staff`. После входа администратор открывает «Сотрудники» в рабочем пространстве. Экран загружает страницы сотрудников и филиалов через адрес сайта. Формы отправляют назначения целиком и сохраняют полученную от сервера строку версии. При конфликте администратор перечитывает список и открывает сотрудника заново. Блокировка требует подтверждения. [Контракт](api/staff.md) · [Приёмка 1.10](validation/step-1.10.md).

**Общий запуск 0.9:** [run](run.md), [ADR-0015](decisions/0015-compose-ci-readiness.md), [приёмка](validation/step-0.9.md). Предпочтительный запуск — stack.py up, затем http://127.0.0.1:3000. Четыре строки показывают API, DB, очередь и файлы отдельно. Команды host debug ниже относятся к раздельным процессам; только PostgreSQL уже недостаточно для ready. Для полной браузерной приёмки использовать verify_stack.py --browser на общем stack.

Работает стартовая страница состояния системы: SSR из настоящего FastAPI health API, ручное обновление, загрузка, безопасный error boundary и 404. Финансовые dashboard/AI/auth пока не реализованы. Архитектура: [ADR-0012](decisions/0012-web-shell.md), контракт: [API contracts](api/contracts.md), проверки: [step-0.6](validation/step-0.6.md).

**Host debug.** Для полного подтверждённого статуса используйте Compose по run. Раздельные процессы ниже позволяют отлаживать web/live/errors; host API не имеет доступа к private S3 DNS и по умолчанию покажет 503 readiness. Подготовьте закреплённые инструменты, выполните pnpm install --frozen-lockfile, uv sync --locked --all-packages и `uv run --locked python scripts/init_local.py`. В отдельной shell из корня:

```text
pnpm dev:api
```

Затем в другой PowerShell:

```powershell
$env:FINSIGHT_API_URL = 'http://127.0.0.1:8000'
$env:NEXT_TELEMETRY_DISABLED = '1'
pnpm dev:web
```

Открыть http://127.0.0.1:3000. dev:web сначала собирает workspace contracts; сервер слушает 127.0.0.1. FINSIGHT_API_URL имеет этот default, допускает также literal [::1], не принимает hostname/путь/query/credentials. Значение остаётся на сервере; NEXT_PUBLIC_ вариант не используется. Остановка API/БД показывает состояние отказа, страница остаётся доступной. «Хранилище не проверено» не равно «Хранилище недоступно».

Next.js загружает собственные env files по стандартным правилам; root .env.example — образец переменных, не конфигурация с паролями. Python API продолжает читать только process environment. Credential files нужны API, web не читает их и не получает migrator/bootstrap rights.

**Production build локального shell.**

```text
pnpm check:web
pnpm build:web
pnpm start:web
```

Build создаёт игнорируемую apps/web/.next и contracts/dist; работающий API, Docker и credentials для build не нужны. Это production-compiled local profile, не готовый банковский deployment. Для динамической страницы connection() исключает build-time status; при каждой проверке no-store запросы выполняются заново. Внутренние fetch параллельны и ограничены 8 секундами, redirects запрещены. UI не выводит exception messages или отклонённые config values. Correlation ID показывается только после проверки формата. Интерфейс на русском, время Asia/Almaty, локальные шрифты поддерживают кириллицу; внешних CDN нет.

**Проверки.** pnpm check:web запускает contracts build, ESLint, strict TypeScript и Node unit tests runtime/config границ. pnpm check включает его вместе с прежними contract/tooling/doc checks. pnpm build:web — отдельная обязательная production build проверка. После изменения кода выполнить обе команды и необходимые browser cases.

Для browser suite установить Chromium командой pnpm --filter @finsight/web exec playwright install chromium --no-shell. Suite использует channel chromium (новый headless полного браузера), отдельный headless-shell не требуется. Запустить собственные API и production web; задать:

```powershell
$env:FINSIGHT_WEB_URL = 'http://127.0.0.1:3000'
$env:FINSIGHT_SMOKE_STATE = 'up'
pnpm check:web-e2e
```

Suite не поднимает и не останавливает сервисы; target обязан быть принадлежащим владельцу local loopback origin. После контролируемого stop своей dev/test БД повторить с db-down; после восстановления — up. При stop API использовать api-down, восстановить API и повторить up на том же web process. Никаких reset volumes/rotation credentials. Проверяются actual rendered states/refresh, WCAG axe, клавиатура/skip link, 375px и увеличение текста, 404, console errors и отсутствие browser requests во внешнюю сеть. Retained failure traces могут содержать screenshot/DOM синтетического окружения, они игнорируются Git.

Для установленного Chrome можно экспортировать FINSIGHT_BROWSER_CHANNEL=chrome, для Edge — msedge; default — chromium. Допустимы только эти три имени, тесты создают отдельный временный профиль. В 0.6 фактически проверен Chrome 156.0.8078.76 на Windows; Firefox/Safari здесь не проверялись. Цветовой вывод CLI не влияет на проверки: сообщения NO_COLOR/FORCE_COLOR относятся к terminal environment.

**Tooling и зависимости.** Используются официальный [Next ESLint plugin](https://nextjs.org/docs/app/api-reference/config/eslint), recommended JS/TypeScript и React Hooks rules, строгие declarations (skipLibCheck=false), ES2024 lib по требованиям текущих Next типов. Полный eslint-config-next тянул legacy plugins с peer только до ESLint 9, поэтому вместо deprecated ESLint 9 выбран supported ESLint 10 с direct plugin composition. Browser axe проверяет доступность текущих страниц; это не утверждение о включении всех правил legacy JSX-a11y preset.

Для minimatch в ESLint 10.14.0, @eslint/config-array 0.23.5 и typescript-estree 8.72.1 заданы version-scoped overrides на 11.0.1: эти consumers уже используют named API, compatibility patch им не нужен. Причина — [GHSA-g3hv-75wg-m249](https://github.com/advisories/GHSA-g3hv-75wg-m249); lint/types/tests и audit проверяются после изменения. Старый Redocly patch 0.5 сохранён. Из dependency policy не исключаются advisory IDs и не отключаются peer/declaration checks. Автоматически предложенное исключение возраста globals 17.14.0 удалено; выбран уже проверенный 16.4.0 без новых supply-chain policy exceptions.

Текущие версии Next.js и его ESLint-плагина — 16.4.5. Обновление устраняет CVE-2026-119790. [Запись в GitHub Advisory Database](https://github.com/advisories/GHSA-mfr8-8qww-v76h).

В шаге 0.6 релиз Next 16.4.3 проверен через npm registry и [официальные инструкции](https://nextjs.org/docs/app/getting-started/installation); учтён [security update 14.10.2026](https://nextjs.org/blog/nextjs-security-update-october-14-2026). Dynamic request-time rendering основан на [connection()](https://nextjs.org/docs/app/api-reference/functions/connection). Эти источники определяют используемые API, фактическое поведение подтверждается локальными проверками.

Tailwind/CSS tokens и native controls достаточны для этого экрана. Form/query/chart libraries вводятся вместе с соответствующими пользовательскими функциями. Safety headers и loopback restrictions не заменяют будущие auth/tenant/branch policies и финальный product security review.

**Вход через сайт в 1.8.** Открыть /login через локальный Compose и использовать операторскую учётную запись. /workspace показывает организацию и роль после backend /me. Браузер проверяет права при входе на страницу и возвращении во вкладку. Для согласования refresh и выхода между вкладками используется Web Locks. [Запуск](run.md) · [Граница доверия](decisions/0023-web-auth-edge.md) · [Приёмка 1.8](validation/step-1.8.md).
