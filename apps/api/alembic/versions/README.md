**Migration revisions**

В 0.3–0.9 graph был пустым. В 1.1 добавлена `0001_organizations_branches.py`: настоящие organizations/branches, constraints, RLS и grants. `upgrade head` применяет revision 0001; `alembic check` сравнивает зарегистрированные модели со схемой, но RLS/grants проверяются отдельными реальными tests. Runtime startup не вызывает create_all.

Applied revisions не переписывать; новые изменения — новой migration. Downgrade 0001 удаляет обе таблицы и данные, поэтому проверять его можно только на отдельной пустой development БД, без текущих данных. На сохраняемом окружении использовать forward fixes. Осмысленное обратное действие либо явно документированный запрет отката обязателен для каждой новой revision.

В 1.2 revision 0002 добавляет users с constraints/RLS/grants и не меняет 0001. Текущий head — 0002. Downgrade 0002 удаляет users, сохраняя organizations/branches; его также проверяют только на отдельном disposable development project. Crypto profile в CHECK является частью frozen revision, изменение параметров — новой forward migration.
