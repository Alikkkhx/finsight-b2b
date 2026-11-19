**Приватное объектное хранилище — шаг 0.8**

Реализована техническая S3 capability для будущих CSV/XLSX/PDF. Backend adapter — [S3ObjectStore](../apps/api/app/storage/adapter.py), решение — [ADR-0014](decisions/0014-private-object-storage.md), фактический статус проверок — [step-0.8](validation/step-0.8.md). Пользовательский ingestion, авторизация downloads и PDF появятся в своих фазах.

**Подготовка.** Из корня checkout с закреплёнными инструментами [development](development.md):

```text
uv sync --locked --all-packages
uv run --locked python scripts/init_local_storage.py
pnpm check:storage
docker compose config --quiet
docker compose up -d --wait storage-core storage-s3
docker compose --profile checks build storage-check
pnpm check:storage-live
docker compose --profile checks run --rm --no-deps storage-check python -m app.storage check
docker compose --profile checks run --rm --no-deps storage-check python -m app.storage probe
```

Initializer должен завершиться до Compose up. Он создаёт .local/storage/credentials.json и s3.json, не выводит ключи и не меняет существующие значения. Каталог private 0700, файлы 0444 внутри него доступны nonroot bind secret mounts; на Windows необходим private ACL пользовательского каталога. Local Compose secrets — file mounts, не encrypted vault. При повреждении или drift остановиться и выяснить причину; не удалять файлы ради повторной генерации.

На текущей машине используется Docker Engine в WSL distro Shannon, не Docker Desktop и не Shannon pentest. Сохранять прежний project name finsight-step03 и named volumes. Пример после успешного initializer:

```powershell
$repositoryInWsl = (wsl -d Shannon -- wslpath -a (Get-Location).Path).Trim()
wsl -d Shannon --cd $repositoryInWsl -- docker compose -p finsight-step03 up -d --wait storage-core storage-s3
wsl -d Shannon --cd $repositoryInWsl -- docker compose -p finsight-step03 --profile checks build storage-check
wsl -d Shannon --cd $repositoryInWsl -- docker compose -p finsight-step03 --profile checks run --rm --no-deps storage-check
wsl -d Shannon --cd $repositoryInWsl -- docker compose -p finsight-step03 --profile checks run --rm --no-deps storage-check python -m app.storage probe
```

При idle shutdown WSL держать активный terminal по [database](database.md). Host override не публикует S3; Windows→WSL forwarding не требуется. SDK live suite запускается внутри Linux private network и не делает skip при недоступном сервисе. После изменения adapter/tests/lockfile пересобрать checks image. Default host pytest не собирает integration/s3_storage.py; необходимы и основной backend suite, и отдельные Linux queue/storage suites.

**Сеть и доступ.** storage-core — один SeaweedFS mini node, все его listeners на loopback, S3 на 8334. WebDAV/Iceberg/Lance/IAM HTTP и telemetry выключены. storage-s3 — HAProxy TCP 8333 → 127.0.0.1:8334 в том же network namespace, без admin/stats и request logs. На клиентской storage network alias seaweedfs доступен только порт 8333. Ни один storage port не публикуется на host. Отдельный proxy нужен потому, что SeaweedFS 4.51 автоматически открывает S3 gRPC control port с тем же bind address; port.grpc=0 его не отключает.

Bucket finsight-private создаётся при старте core. Identity finsight_storage имеет bucket-scoped Read/Write/List; Admin и anonymous grants отсутствуют. Config с identities читает только core, SDK credentials — только явно подключённый backend/checks container. В 0.9 API/worker получают отдельный storage secret mount и private network; [run](run.md) описывает общий запуск. Пароли/ключи не передавать в CLI args, URL или .env. Файлы config тоже содержат секреты и не коммитятся.

**Контракт adapter.** Endpoint только http://seaweedfs:8333, region us-east-1, SigV4/path-style. Явные file credentials исключают ambient AWS credential discovery; environment proxies выключены, send-time origin guard блокирует смену endpoint, включая redirect. SDK: connect timeout 2 s/read timeout 3 s, total_max_attempts=1; общий срок нескольких операций probe этим не объявляется равным одному socket timeout. check выполняет authenticated HeadBucket; probe — Put/Head/Get/сверка/Delete и проверка отсутствия. Неизвестная ошибка CLI даёт фиксированный STORAGE_UNAVAILABLE, исходные exception/headers/body/keys не выводятся.

ObjectKey допускает только system/probes/UUID или organizations/UUID/objects/UUID с canonical UUID; новые object IDs генерирует backend, исходное имя файла в key не включается. Это защита формы пути, не tenant/branch authorization. Будущий business service обязан проверить текущие permissions и ownership по записи БД до доступа; prefix сам по себе этого не доказывает. Свободный storage_key из пользовательского запроса принимать нельзя.

Put сначала читает источник блоками 64 KiB в bounded temp file, максимум 25 MiB (настройка может только снизить лимит). Отправляются ContentLength, transport Content-MD5, ContentType allowlist и SHA-256 metadata; If-None-Match:* предотвращает перезапись существующего key. Head возвращает размер/SHA-256/type, без содержимого. Get читает в bounded temp file, проверяет длину и SHA-256 до записи в destination. ETag не используется как checksum. Ошибки missing/denied/size/integrity/conflict имеют отдельные codes. Delete идемпотентен; business retention/ownership решаются выше adapter. Metadata не заменяет будущий checksum/lineage в БД и не защищает от администратора самого storage.

В checks container, API и runtime worker /tmp ограничен 64 МиБ. В 2.3 API использует один общий слот загрузки и предпросмотра на процесс, максимум две временные копии до 25 МиБ каждая. Предпросмотр сверяет SHA-256, размер и тип S3-объекта с метаданными конкретной версии в PostgreSQL. Чтение и разбор используют общую проверяемую границу в 12 секунд и ограниченное ожидание сокета. Local HTTP предназначен для synthetic private demo. [Контракт загрузки](api/dataset-uploads.md) · [Контракт предпросмотра](api/dataset-preview.md).

**Проверки и эксплуатация.** Offline tests проверяют config/credentials/keys/limits/error mapping, staging integrity и initializer drift. Linux live suite выполняет реальный streamed round-trip, conditional-write conflict, anonymous GET/HEAD/LIST/PUT/DELETE denial, wrong-key/admin/foreign-bucket denial, corruption/size rejection и недоступность дополнительных ports. Container health проверяет bootstrap/listener/anonymous 403; authenticated readiness и запись/чтение доказываются отдельными check/probe, не одним health status. В 0.9 HTTP /health/ready проверяет все три mandatory dependencies, включая authenticated S3 HeadBucket.

Для outage проверки выполнить check при запущенных сервисах, остановить свой storage-s3, повторить check и ожидать failed/nonzero, вернуть storage-s3 и повторить probe. Для persistence — сохранить уникальную technical probe через adapter, остановить оба storage контейнера, поднять их с тем же project/volume и сверить исходные bytes/SHA-256 перед удалением своего объекта. Эти проверки направляются только на owned synthetic dev environment.

Остановка/откат: docker compose stop storage-s3 storage-core. Возврат: docker compose up -d --wait storage-core storage-s3 с тем же project/volume. При recreate core пересоздать также storage-s3, так как network namespace общий. /data хранит и metadata, и blobs, volume не удалять; down -v и автоматическая ротация credentials запрещены. Single-node профиль не даёт HA/SLA и не подтверждает disaster recovery. Полный фактический отчёт и ограничения — в журнале шага.

Storage-core использует SeaweedFS 4.52 с исправлением CVE-2026-78661. Сборка берёт исходники 984eac6a7 с закреплённой суммой Go-модуля, заменяет x/net 0.61.0 на 0.62.0 и сверяет модуль в готовом бинарнике. Бинарник пересобирается Go 1.27.4 с закреплённым digest и проверкой фактической версии; устанавливается поверх закреплённого образа 4.52 с его пользователем, entrypoint и вспомогательными программами. HAProxy 3.2.26-alpine закреплён digest, boto3/botocore 1.43.123 закреплены в API manifest и uv.lock. [Dockerfile](../infra/docker/seaweedfs.Dockerfile) · [Go advisory](https://pkg.go.dev/vuln/GO-2026-6860) · [Приёмка 1.8](validation/step-1.8.md).
