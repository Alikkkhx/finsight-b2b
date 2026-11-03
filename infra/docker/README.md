**Docker infrastructure**

В 0.9 Compose объединяет production-compiled web, API, worker, one-shot migrate и PostgreSQL/Redis/private S3; backend-код и uv.lock общие. Только web loopback port открыт; runtime получает выбранные secret files. Dockerfiles nonroot/read-only, context исключает secrets/generated caches. Checks profile содержит backend/queue/storage и explicit HTTP suite. Команды/CI/failure/recovery: [run](../../docs/run.md), приёмка: [step-0.9](../../docs/validation/step-0.9.md), решение: [ADR-0015](../../docs/decisions/0015-compose-ci-readiness.md).
