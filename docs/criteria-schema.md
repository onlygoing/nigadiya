# Схема критериев и формул (criteria-as-data)

Набор критериев — это **данные**, а не код. Смена файла критериев меняет предмет проверки без изменения программы. См. также [prompts](./extraction-prompts.md), [instructions](./instructions.md), [evaluation](./evaluation.md).

## 1. Основные правила

1. Критерий описывает, **какое подтверждение требуется**, а не какое решение принять.
2. Формула вычисляет только из значений, извлечённых из документов; ассистент не придумывает и не меняет формулы.
3. Каждый факт обязан иметь source (`document_id`, `page`, `fragment`). Факт без source не является подтверждением.
4. Переменные формулы — это имена `role` из `evidence` текущего критерия; ссылок на глобальные рецепты быть не должно.
5. Если у роли более одного разных значения, формула не выбирает «наиболее правдоподобное»: результат `unknown`, статус `conflict`.

## 2. Формат файла

JSON, UTF-8, без комментариев. Верхний уровень:

| Поле | Тип | Назначение |
|---|---|---|
| `criteria_set_id` | string | Идентификатор набора, например `criteria-demo-01` |
| `version` | string | Версия схемы/набора |
| `case` | string | Тип проверки, например `procurement-precheck` |
| `units` | array<string> | Разрешённые единицы: `RUB`, `pcs`, `day`, `count`, `ratio` |
| `criteria` | array<object> | Критерии |

### 2.1 Поля критерия

| Поле | Тип | Обязательно | Смысл |
|---|---|---|---|
| `id` | string | да | `C-01`, `C-02`, ...; стабильный идентификатор строки матрицы |
| `title` | string | да | Требование человеческим языком; именно оно попадает в колонку «Требование» матрицы |
| `unit` | string | да | Ожидаемая единица значения из `units` |
| `evidence` | array<object> | да | Роли подтверждений, которые нужно найти |
| `rule` | object | нет | Простая проверка `op`/`threshold` над одной ролью |
| `formula` | object | нет | Вычисление над несколькими ролями |

Поля `evidence[].role`:

| Поле | Тип | Смысл |
|---|---|---|
| `role` | string | Имя переменной для формулы и ключ факта: `amount`, `act_quantity`, `delivery_term` |
| `document_types` | array<string> | Допустимые типы документов: `contract`, `act`, `protocol`, `invoice`, `waybill` |
| `required` | boolean | Обязательна ли роль для статуса `confirmed` |
| `min_count` | integer | Сколько независимых фактов этой роли нужно (для `confirmation`); разные значения таких фактов не считаются противоречием |
| `unit` | string | Единица роли, если она отличается от единицы критерия (например, операнды формулы в `count` при результате `ratio`) |
| `keywords` | array<string> | Подсказки в тексте, чтобы различить роли с одной единицей: `Подтверждено` против `Всего` |

## 3. Язык формул (formula DSL)

 `expr` — выражение; разбор идёт по whitelist, без `eval` произвольного кода.

```
expr        := term (('+' | '-') term)*
term        := factor (('*' | '/') factor)*
factor      := NUMBER | ROLE | '(' expr ')'
compare     := ('>=' | '<=' | '>' | '<' | '==' | '!=') NUMBER
formula     := { "expr": expr, "expected_unit": unit, "compare": compare }
```

Разрешено: `+ - * /`, скобки, числа, имена `role` из `evidence`, сравнение с числом. **Запрещено:** обращение к файлам, импорты, вызовы функций вне whitelist, строки, атрибуты, `eval`, чтение переменных окружения.

Проверки перед вычислением:

- каждая роль из `expr` обязана существовать в `evidence`;
- каждая роль обязана иметь ровно одно непротиворечивое значение;
- единицы операндов совместимы: `pcs / pcs -> ratio`, `RUB / RUB -> ratio`; результат обязан совпасть с `expected_unit`;
- деление на ноль и нечисловые значения дают `unknown`, а не `0`.

`rule` — частный случай формулы для одной роли: `{"op": "<=", "threshold": 1500000, "expected_unit": "RUB", "bind": "amount"}`. Поле `bind` — имя роли; если отсутствует, берётся единственная роль из `evidence`.

## 4. Нормализация единиц

Извлекаемый текст приводится к каноническому значению, исходная формулировка сохраняется в `fragment`:

| В тексте | value | unit |
|---|---|---|
| `1 480 000,00 руб.` | `1480000` | `RUB` |
| `940 шт.` | `940` | `pcs` |
| `30 календарных дней` | `30` | `day` |
| `19 подтверждённых позиций` | `19` | `count` |
| `0,95` | `0.95` | `ratio` |

Десятичная запятая → точка; пробелы-разделители удаляются. Если единица не распознана — факт не создаётся, в `gaps` добавляется `reason: "unit_unresolved"`. Допускается только конвертация из единиц, явно описанных в `units`; «примерно», «около», «не менее» не превращаются в точное число без оговорки в `notes`.

## 5. Семантика четырёх статусов строки матрицы

Статус описывает **состояние подтверждения**, а не соответствие закупки требованиям.

| Статус | Условие | Что可见но в матрице |
|---|---|---|
| `confirmed` | все `required`-роли найдены, каждая с корректным source, противоречий нет | Значение + unit + source каждой роли |
| `partial` | найдена часть required-ролей или меньше фактов, чем `min_count` | Найденные значения + явная пометка отсутствующих ролей |
| `missing` | ни одна required-роль не найдена | Прочерк и причина из `gaps` |
| `conflict` | у одной роли два и более разных значения | **Все** значения со своими source, выбор не делается |

Отдельное поле `rule_result` (`pass` / `fail` / `unknown` / `not_evaluated`) — информационный результат проверки правила. Он **не** является вердиктом: ассистент не пишет «соответствует / не соответствует». Решение принимает уполномоченный специалист, см. [instructions](./instructions.md).

## 6. Синтетический пример набора критериев

Файл `criteria-demo-01.json` (только синтетические данные):

```json
{
  "criteria_set_id": "criteria-demo-01",
  "version": "1.0",
  "case": "procurement-precheck",
  "units": ["RUB", "pcs", "day", "count", "ratio"],
  "criteria": [
    {
      "id": "C-01",
      "title": "Сумма договора не превышает 1 500 000 RUB",
      "unit": "RUB",
      "evidence": [
        {"role": "amount", "document_types": ["contract", "protocol"], "required": true}
      ],
      "rule": {"op": "<=", "threshold": 1500000, "expected_unit": "RUB", "bind": "amount"}
    },
    {
      "id": "C-02",
      "title": "Объём поставки подтверждён актом и счётом",
      "unit": "pcs",
      "evidence": [
        {"role": "act_quantity", "document_types": ["act"], "required": true},
        {"role": "invoice_quantity", "document_types": ["invoice"], "required": true}
      ],
      "rule": {"op": ">=", "threshold": 900, "expected_unit": "pcs", "bind": "act_quantity"}
    },
    {
      "id": "C-03",
      "title": "Срок поставки не более 30 календарных дней",
      "unit": "day",
      "evidence": [
        {"role": "delivery_term", "document_types": ["protocol"], "required": true}
      ],
      "rule": {"op": "<=", "threshold": 30, "expected_unit": "day", "bind": "delivery_term"}
    },
    {
      "id": "C-04",
      "title": "Не менее 3 подтверждений поставки",
      "unit": "count",
      "evidence": [
        {"role": "confirmation", "document_types": ["invoice", "act", "waybill"], "required": true, "min_count": 3}
      ],
      "rule": {"op": ">=", "threshold": 3, "expected_unit": "count", "bind": "confirmation"}
    },
    {
      "id": "C-05",
      "title": "Доля подтверждённых позиций не менее 0.95",
      "unit": "ratio",
      "evidence": [
        {"role": "confirmed_lines", "document_types": ["act"], "required": true, "unit": "count", "keywords": ["Подтверждено"]},
        {"role": "total_lines", "document_types": ["act"], "required": true, "unit": "count", "keywords": ["Всего"]}
      ],
      "formula": {
        "expr": "confirmed_lines / total_lines",
        "expected_unit": "ratio",
        "compare": {"op": ">=", "threshold": 0.95}
      }
    }
  ]
}
```

Ожидаемые статусы на синтетическом пакете `DEMO-SET-01`: `C-01` — `conflict`, `C-02` — `partial`, `C-03` — `confirmed`, `C-04` — `partial` (2 из 3 подтверждений), `C-05` — `confirmed` (19/20 = 0.95). Источники и фрагменты — в [evaluation](./evaluation.md), формат выдачи — в [prompts](./extraction-prompts.md).

## 7. Чек-лист валидации набора критериев

- [ ] `criteria_set_id` и `version` заполнены; `id` критериев уникальны и стабильны.
- [ ] Все `unit` входят в `units`; `expected_unit` совпадает с типом результата.
- [ ] У каждой формулы все переменные — `role` из этого же критерия; whitelist соблюдён.
- [ ] У каждой `required`-роли указан `document_types`; у `confirmation` — `min_count`.
- [ ] В `title` нет указаний «одобрить/отклонить» — только требование.
- [ ] Примеры синтетические, без ФИО, реквизитов и персональных данных.
- [ ] Набор загружается без ошибок: `python -c "from app.criteria import load_criteria; load_criteria('data/examples/criteria-demo-01.json')"`.

Следующий шаг — [шаблоны промптов извлечения](./extraction-prompts.md).
