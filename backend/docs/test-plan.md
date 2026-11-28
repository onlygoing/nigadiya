# Тест-план предварительной проверки закупочных заявок

Проверяются жёсткие правила кейса. Все входы — синтетические; реальные
обезличенные комплекты появятся позже и в репозиторий не попадают.

## 1. Тест-кейсы

| ID | Правило | Вход (синтетика) | Ожидаемый результат | Как проверить |
|---|---|---|---|---|
| T-01 | Факт без источника не подтверждение | Фрагмент без числа/единицы | Факт не создаётся, источника нет | `test_no_fact_for_unknown_unit`, обход всех findings: `source.fragment` непуст |
| T-02 | Нулевая доля выдуманных значений | Любой комплект | Каждое число имеет `document_id`, `page`, `fragment` | `test_no_fabricated_values`, `test_every_fact_has_source` |
| T-03 | Противоречие — два значения | Договор: стр.1 `1 480 000,00 руб.`, стр.2 `1 500 000,00 руб.` | Статус `conflict`, оба значения со ссылками | `test_matrix_statuses`, `test_conflict_keeps_both_values_with_sources` |
| T-04 | Неполный комплект — пробел | В счёте нет объёма в `шт.` | Статус `partial`, `Gaps` = `missing_evidence` | `test_gaps_for_missing_roles` |
| T-05 | Недостаточное число подтверждений | 2 подтверждения при `min_count=3` | Статус `partial`, `insufficient_evidence` | `test_matrix_statuses`, отчёт JSON |
| T-06 | Формулы только из критериев | `confirmed_lines / total_lines` = `19/20` | `0.95`, `pass`, входы 19 и 20 | `test_calculation_is_traceable` |
| T-07 | Модель не придумывает формулы | Выражение с `__import__(...)` | `ValueError` до запуска проверки | `test_code_injection_rejected` |
| T-08 | Четыре статуса матрицы | `DEMO-SET-01` | `conflict`, `partial`, `confirmed`, `partial`, `confirmed` | `test_matrix_statuses` |
| T-09 | Трассируемость экспорта | Отчёт по `DEMO-SET-01` | В Markdown есть `p.1`, `p.2` и фрагменты; в JSON — source | `test_export_contains_sources_and_no_verdict` |
| T-10 | Рабочая ссылка на страницу | Любой факт | `page >= 1`, страница реально существует в документе | `test_every_fact_has_source`, ручная сверка |
| T-11 | Отсутствие вердикта | Любой отчёт | Нет «соответствует / не соответствует» | `test_export_contains_sources_and_no_verdict` |
| T-12 | CLI и HTTP | `--json`, `--markdown`; `POST /check`, `POST /export` | Файлы созданы, endpoint'ы отвечают | `test_cli_writes_exports`, smoke-тест FastAPI |

## 2. Синтетические фикстуры

- **Полный комплект**: `contract`, `act`, `protocol`, `invoice`, `waybill` с
  корректными значениями; ожидается `confirmed` для C-03 и C-05.
- **Противоречивый комплект**: те же файлы, но сумма в договоре на стр. 1
  и стр. 2 различается; ожидается `conflict` по C-01.
- **Неполный комплект**: из `invoice` убран объём в `шт.`; ожидается `partial`
  по C-02 и запись в `Gaps`.

Все фикстуры лежат в `data/examples/DEMO-SET-01` бэкенд-ветки.

## 3. Запуск

```bash
python -m pytest -q
python -m app.cli --criteria data/examples/criteria-demo-01.json \
  --package data/examples/DEMO-SET-01 --json report.json --markdown report.md
```

## 4. Что осталось проверить после получения реальных данных

- Сравнение с эталоном эксперта по `criterion_id`: верные подтверждения,
  найденные противоречия, доля рабочих ссылок.
- Сканы без распознанного текста: система должна сообщить о пробеле,
  а не выдумать значение.
- Время проверки комплекта против ручной сверки.
