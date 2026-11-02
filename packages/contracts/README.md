**@finsight/contracts**

Generated OpenAPI types и typed fetch client для существующего FastAPI API. Единственный источник DTO — backend; [openapi.json](openapi.json) и [schema.ts](src/generated/schema.ts) генерируются, а [index.ts](src/index.ts) предоставляет небольшой transport factory.

Из корня: `pnpm contracts:generate`, `pnpm contracts:check`, `pnpm check:contracts`. Перед импортом выполнить `pnpm contracts:build`; JS/declarations появятся в игнорируемом dist. Для будущего workspace-потребителя понадобится dependency `@finsight/contracts: workspace:*`.

```typescript
import { createFinSightClient } from "@finsight/contracts";

const client = createFinSightClient("http://127.0.0.1:8000");
try {
  const { data, error, response } = await client.GET("/health/ready");
  if (error) {
    console.error(error.code, error.request_id, response.status);
  } else if (data) {
    console.log(data.status, data.checks.postgresql);
  }
} catch {
  // Connection/timeout/abort: handle independently of a structured HTTP error.
}
```

baseUrl — origin без /api/v1. Оба health пути находятся вне префикса. Типы paths, operations, components, ApiError, FinSightClient экспортируются из workspace; неизвестные пути/методы отклоняются TypeScript. Клиент не проверяет JSON на runtime, не хранит credentials и не маскирует сетевую ошибку успешным ответом. Финансовые DTO добавляются только с работающими endpoints.

Воспроизводимость, версии, dev dependency fixes, обновление контракта и smoke настоящего API: [contracts](../../docs/api/contracts.md). Pipeline проверен в [step-0.5](../../docs/validation/step-0.5.md); server-side web consumer добавлен в [step-0.6](../../docs/validation/step-0.6.md). Следующие шаги требуют отдельного указания владельца.
