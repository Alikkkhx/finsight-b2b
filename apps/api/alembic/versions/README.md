**Migration revisions**

В 0.3–0.9 graph был пустым. В 1.1 добавлена `0001_organizations_branches.py`: настоящие organizations/branches, constraints, RLS и grants. `upgrade head` применяет текущую последнюю revision; `alembic check` сравнивает зарегистрированные модели со схемой, но RLS/grants проверяются отдельными реальными tests. Runtime startup не вызывает create_all.

Applied revisions не переписывать; новые изменения — новой migration. Downgrade 0001 удаляет обе таблицы и данные, поэтому проверять его можно только на отдельной пустой development БД, без текущих данных. На сохраняемом окружении использовать forward fixes. Осмысленное обратное действие либо явно документированный запрет отката обязателен для каждой новой revision.

В 1.2 revision 0002 добавляет users с constraints/RLS/grants и не меняет 0001. После 1.2 head был 0002. Downgrade 0002 удаляет users, сохраняя organizations/branches; его также проверяют только на отдельном disposable development project. Crypto profile в CHECK является частью frozen revision, изменение параметров — новой forward migration.

В 1.3 revision 0003 добавляет audit_logs, tenant-safe references, constraints, ENABLE/FORCE RLS и column-level INSERT/SELECT для runtime. После 1.3 head был 0003. Downgrade удаляет audit history, сохраняя directory/account таблицы; только на отдельном новом sandbox. Frozen policy в migration не импортируется из mutable app code. Применённые 0001–0003 не переписывать; дальнейшие изменения — forward migration. [ADR-0018](../../../../docs/decisions/0018-tenant-audit-trail.md).

Revision 0004 добавляет пять roles/grants tables с composite identity/FK/PK/CHECK/RLS и узкими grants. DDL frozen внутри migration, без app imports/seed. Downgrade удаляет RBAC configuration, сохраняя identity/audit/version; только на новом disposable sandbox. Applied revisions не переписываются. [ADR-0019](../../../../docs/decisions/0019-bank-access-control.md).

Ревизия 0007 создаёт `datasets` и `dataset_versions` с составными ссылками, ENABLE/FORCE RLS и SELECT/INSERT для runtime. Downgrade до 0006 проверяет, что обе таблицы пусты во всех организациях, и удаляет их только в этом случае. [ADR-0026](../../../../docs/decisions/0026-dataset-metadata.md).

Ревизия 0008 добавляет `dataset_uploads` и событие `dataset.upload`. Downgrade до 0007 отклоняется при занятых таблицах, резервах или аудите загрузки. [ADR-0027](../../../../docs/decisions/0027-csv-upload.md).

Ревизия 0009 добавляет `dataset.preview`. Downgrade до 0008 отклоняется при занятой таблице аудита или наличии истории предпросмотров в любой организации. [ADR-0028](../../../../docs/decisions/0028-csv-preview.md).

Ревизия 0010 добавляет `dataset_mappings` и `dataset.map`. Downgrade до 0009 отклоняется при занятых таблицах, наличии сопоставлений или истории их аудита в любой организации. [ADR-0029](../../../../docs/decisions/0029-dataset-mappings.md).

Ревизия 0011 добавляет `jobs`, `job_attempts`, `outbox_events` и `job.queue`. Downgrade до 0010 отклоняется при занятости таблиц, наличии заданий, попыток, outbox или истории аудита постановки в любой организации. [ADR-0030](../../../../docs/decisions/0030-durable-job-storage.md).

Ревизия 0012 добавляет `job_routes`, закрытые SQL-переходы и счётчики разбора CSV. Downgrade до 0011 допустим на отдельной БД без истории исполнения или публикации. [ADR-0031](../../../../docs/decisions/0031-parse-job-execution.md).

Ревизия 0013 связывает квитанцию загрузки с заданием. Downgrade до 0012 отклоняется при наличии сохранённых ссылок. [ADR-0032](../../../../docs/decisions/0032-upload-parse-jobs.md).

Ревизия 0014 добавляет `quality_reports` и аудит `dataset.validate`. Откат до 0013 блокируется при наличии отчётов или аудита. [ADR-0034](../../../../docs/decisions/0034-dataset-quality-reports.md).

Ревизия 0015 добавляет `import_runs`, `staged_disbursements` и `dataset.import`. Downgrade до 0014 отклоняется при наличии импортов, строк или аудита. [ADR-0035](../../../../docs/decisions/0035-disbursement-staging.md).

Ревизия 0016 выдаёт доступ на чтение шести столбцов `staged_disbursements` для сверки. Откат отзывает эти права, сохраняя строки. [ADR-0036](../../../../docs/decisions/0036-disbursement-reconciliation.md).

Ревизия 0017 добавляет `data_releases` и `release.create`. Откат до 0016 разрешён на пустой таблице при отсутствии событий создания. [ADR-0037](../../../../docs/decisions/0037-data-release-drafts.md).

Текущий head 0018 добавляет независимые контроли и результаты валидации выпуска. Обратимость проверяется на отдельном пустом стенде, история защищена от удаления downgrade. [ADR-0038](../../../../docs/decisions/0038-release-validation.md).

Ревизия 0019 добавляет FORCE RLS для `release_publications` и `branch_release_heads`, узкие grants, scoped FK и проверки допустимой публикации/цепочки указателя. Downgrade защищает записи и аудит публикаций. [ADR-0039](../../../../docs/decisions/0039-release-publication.md).
