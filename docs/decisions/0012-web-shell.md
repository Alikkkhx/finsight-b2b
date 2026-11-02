**ADR-0012 — серверный Next.js shell и health integration**

Статус: принято в шаге 0.6. Дата: 02.11.2026. Требования: части FS-002/FS-022/FS-023, процесс FS-029. Инструкции: [web](../web.md), проверки: [step-0.6](../validation/step-0.6.md).

Контекст: после контракта 0.5 нужен работающий экран в браузере с настоящим API. Авторизация и аналитические endpoints ещё не реализованы. UI не должен содержать финансовые заглушки или выдавать неизвестное состояние БД за подтверждённый отказ.

Решение: Next.js App Router, React Server Components по умолчанию; page вызывает connection() и server-only adapter. Adapter через built @finsight/contracts параллельно запрашивает только фиксированные live/ready с no-store, redirect=error и timeout 8 секунд. Адрес — server environment FINSIGHT_API_URL, допустим только literal loopback HTTP origin. Запрос пользователя, cookies, auth headers, query и произвольный URL в backend не пересылаются. Client leaf отвечает только за router.refresh и pending feedback; браузер работает с одним origin без CORS и нового proxy/API слоя.

Runtime guards подтверждают конкретные health bodies и UUID correlation header; TypeScript-типы получены из OpenAPI. Presentation states отделены от DTO: up, подтверждённый dependency-down, unreachable, invalid, http-error. Только согласованный backend 503 с matching request_id и известным details подтверждает отказ БД. Остальные ошибки оставляют состояние хранилища непроверенным; upstream messages/addresses не попадают в UI. Build не требует запущенного backend/БД и не замораживает их статус.

Альтернативы: browser-to-API requests потребовали бы CORS/публичный backend origin. Новый health proxy дублировал бы HTTP contract ради двух read-only запросов. Polling/TanStack Query и формы не нужны для ручной проверки; shadcn/ui/ECharts добавляются с соответствующими функциями. Выбран Tailwind 4 с CSS tokens, локальный IBM Plex Sans с кириллицей и Lucide; внешних font/CDN requests нет.

Последствия: Next.js здесь — UI adapter, банковские calculations и permissions остаются в FastAPI. Local/test server слушает loopback; shared deployment/CI остаётся 0.9, identity/CSRF/RLS — Phase 1. Headers nosniff/frame-denial/referrer/permissions и noindex применяются к shell, но не означают готовность banking production security. Next/React/ESLint/Tailwind/Playwright и lockfile фиксируются вместе; строгие peer/types/declarations не отключаются ради сборки.

Проверки: offline production build, type/lint/unit и contracts regression; настоящий browser с real FastAPI/PostgreSQL при up, DB outage, recovery, API outage и recovery; refresh, loading feedback, 404, keyboard/skip link, 375px/reflow, axe WCAG, console/network, отсутствие private config/credentials в browser assets. Ошибки исправляются до commit, следующий шаг не начинается автоматически.

Визуальное направление: спокойный точный банковский инструмент, нейтральные светлые поверхности и тёмно-зелёный акцент; signature — линия проверки «Интерфейс → Сервис → Данные». Spacing на 4px-сетке, читаемые статусы с текстом, без фиктивных графиков/пользователей/разделов. Подход [unslop](https://heydamir.design/unslop) — Damir Sokolovsky ([@heydamir](https://x.com/heydamir)), CC BY 4.0; credit сохранён в CSS и этом ADR. Нового экрана до 0.6 не было, поэтому исходный audit относится к рискам шаблонного UI, а финальный — к созданному экрану.
