**Docker infrastructure**

PostgreSQL init SQL и loopback override подготовлены в 0.3. В 0.7 добавлены Redis config/ACL secrets, shared backend Dockerfile с nonroot Linux worker и opt-in checks target/profile. Third-party images закреплены version+digest; runtime не содержит dev deps/секретов. Общие web/API/S3 services и CI остаются 0.8–0.9. Инструкции: [database](../../docs/database.md), [queue](../../docs/queue.md), проверки: [step-0.7](../../docs/validation/step-0.7.md). См. [PLAN](../../docs/PLAN.md).
