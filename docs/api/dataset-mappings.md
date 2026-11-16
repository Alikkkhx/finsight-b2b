**API сопоставления колонок CSV — шаг 2.4**

`PUT /api/v1/datasets/{dataset_id}/mapping` сохраняет редакцию правил для конкретной версии CSV. В этом шаге поддерживается `disbursements` со схемой 1. Запрос использует действующую сессионную cookie, `Origin`, `X-CSRF-Token` и `Content-Type: application/json`. Лимит тела — 16 КиБ. Все ответы содержат `Cache-Control: no-store`.

`GET /api/v1/datasets/{dataset_id}/mapping` читает сохранённую редакцию по обязательным query-параметрам `dataset_version_id` (UUID) и `mapping_version` (положительное целое). Сессия, `data:import` и область доступа к филиалу проверяются для обоих методов. Новая редакция требует активного филиала и версии в статусе `uploaded`, `mapping_required` или `mapped`. Сохранённые редакции доступны в рамках действующих прав и для исторических версий.

| Поле тела PUT | Значение |
|---|---|
| `dataset_version_id` | UUID исходной версии |
| `expected_mapping_version` | Обязательное поле. Для первой редакции передаётся `null`. Для новой редакции существующего сопоставления передаётся текущий номер. |
| `delimiter` | `comma`, `semicolon` или `tab` |
| `columns` | Семь правил с уникальными `source_column` и `target_field`. Названия исходных колонок совпадают с заголовками в проверенном CSV с учётом регистра и пробелов. |

Обязательные поля выдач — `event_key`, `loan_key`, `application_key`, `disbursement_at`, `amount`, `currency` и `status`. `trim` принимает логическое значение и по умолчанию равен `false`. Для `amount` нужен `decimal_separator` со значением `.` или `,`. Для `disbursement_at` нужен `datetime_format` со значением `iso8601_offset`, `iso_local` или `ru_local`. Только локальные форматы требуют `source_timezone` со значением `Asia/Almaty` или `UTC`.

```json
{
  "dataset_version_id": "11111111-1111-4111-8111-111111111111",
  "expected_mapping_version": null,
  "delimiter": "semicolon",
  "columns": [
    {"source_column": "ID события", "target_field": "event_key", "trim": true},
    {"source_column": "ID договора", "target_field": "loan_key", "trim": true},
    {"source_column": "ID заявки", "target_field": "application_key", "trim": true},
    {
      "source_column": "Дата выдачи",
      "target_field": "disbursement_at",
      "datetime_format": "iso_local",
      "source_timezone": "Asia/Almaty"
    },
    {"source_column": "Сумма", "target_field": "amount", "decimal_separator": ","},
    {"source_column": "Валюта", "target_field": "currency"},
    {"source_column": "Статус", "target_field": "status"}
  ]
}
```

Ответ 200 содержит `dataset_id`, `dataset_version_id`, `mapping_id`, `mapping_version`, `schema_version`, `checksum`, `delimiter` и `columns`. `checksum` — SHA-256 канонической конфигурации с типом набора, версией схемы, разделителем и правилами. Порядок правил во входном массиве не меняет хеш. Обе операции возвращают правила сопоставления. С шага 2.8 внутренний сервис применяет точную редакцию ко всем строкам CSV выдач. Операции API сопоставления возвращают метаданные редакции. Подробности преобразования приведены в [ADR-0033](../decisions/0033-disbursement-row-mapping.md).

Перед новой записью сервер сверяет оригинал в S3 и проверяет весь CSV. Повтор ранее успешной операции или сохранение той же конфигурации возвращает точную сохранённую редакцию без чтения S3 и новой записи аудита. Если ожидаемая редакция устарела, а запрос меняет конфигурацию, ответ — 409.

| Ответ | Причина |
|---|---|
| 400 | Неверное оформление запроса |
| 401 / 403 | Требуется действующая сессия, разрешение на импорт или корректный Origin и CSRF для PUT |
| 404 | Набор, версия или редакция недоступны |
| 409 `MAPPING_VERSION_CONFLICT` | Ожидаемый номер редакции устарел |
| 409 `MAPPING_STATE_CONFLICT` | Новая редакция недоступна для филиала или текущего статуса исходной версии |
| 409 `DATASET_SOURCE_MISMATCH` | Оригинал не прошёл сверку |
| 413 | Превышен лимит тела PUT |
| 422 | Неподдерживаемая схема, не найден исходный заголовок, недопустимые правила или нарушение структуры CSV. При структурной ошибке `details` содержит номер логической записи. |
| 429 | Занят общий слот файловых операций либо исчерпан лимит запросов. Ответ указывает `Retry-After`. |
| 503 `MAPPING_UNAVAILABLE` или `MAPPING_TIMEOUT` | Операция временно недоступна либо истекла граница обработки оригинала |

[Предпросмотр CSV](dataset-preview.md) · [ТЗ §7](../TECHNICAL_SPEC.md#section-7) · [ADR-0029](../decisions/0029-dataset-mappings.md)
