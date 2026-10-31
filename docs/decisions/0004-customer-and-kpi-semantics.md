**ADR-0004 — Единицы аналитики и границы объяснения**

Статус: принято для демо. Дата: 01.11.2026. Реализация: запланирована. Требования: [ТЗ §8–10](../TECHNICAL_SPEC.md#section-8), [oracle §19](../TECHNICAL_SPEC.md#section-19).

Контекст: календарные выдачи, конверсия когорты, loan outstanding и число клиентов имеют разные populations. Их смешение даёт убедительное, но неверное объяснение.

Решение: календарный sales plan bridge и N×A Shapley имеют согласованные component targets; cohort rates — отдельные 30-дневные окна с maturity. Customer DPD30+ определяется по наличию учитываемого кредита в разрешённом scope. Counts distinct, rates имеют явный denominator; пересекающиеся customer сегменты не суммируются. Endpoint bridge использует взаимно исключающие переходы общей базы плюс entrants/exits; закрытие/списание не называется cure.

First observed относится только к полному наблюдаемому окну; recurrence требует наблюдаемого выхода и возврата, неполная история даёт unknown. Payment checks сверяют версии графика с allocations основного долга в KZT и не переписывают source DPD. Учитываются даты/as_of; future leakage запрещён.

Альтернативы: деление approvals месяца на applications того же месяца смешивает когорты; подсчёт договоров как клиентов создаёт дубли; автоопределение «проблемы» и скрытое заполнение пропусков маскируют отсутствие данных. Универсальная causal/ML модель не обоснована доступными источниками.

Последствия: больше явных definitions и legitimate unavailable/provisional результатов. Методика демо не выдаётся за регуляторную или утверждённую банком. Facts, contributions, associations, hypotheses и recommendations разделены; алгоритм не устанавливает социальную причину просрочки по одним snapshots.

Проверки: два основных oracle, DPD thresholds, missing snapshots, partial history, denominator/percentage points, branch-scoped multi-loan customer, cohorts и payment allocations. Новая методика требует версии, независимых fixtures и сохранения старых runs.
