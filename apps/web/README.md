**Web workspace**

Next.js App Router shell с серверной проверкой настоящего FastAPI live/ready. Браузер работает с одним origin; server-only FINSIGHT_API_URL задаёт loopback backend. Через built @finsight/contracts проверяются actual responses; timeout/ошибки не превращаются в успешный статус. Финансовые разделы ещё не реализованы.

Из корня: pnpm dev:web, pnpm check:web, pnpm build:web, pnpm start:web. Contracts собирается перед dev/build/check. Next typegen создаёт игнорируемые next-env.d.ts и .next/types для clean typecheck. Шрифты и стили локальны. Инструкции/versions/smoke: [web](../../docs/web.md), архитектура: [ADR-0012](../../docs/decisions/0012-web-shell.md), фактические результаты: [step-0.6](../../docs/validation/step-0.6.md). Следующий шаг требует нового указания владельца.
