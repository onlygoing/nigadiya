# Контракт HTTP API

Документ описывает контракт бэкенда ветки `feature/web-backend`. Все примеры
используют **синтетические** документы;
реальных закупок, реквизитов и ссылок ЕИС в репозитории нет.

## 1. Запуск и соглашения

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Базовый URL по умолчанию: `http://127.0.0.1:8000`.

| Метод | Путь | Назначение |
|---|---|---|
| `GET` | `/health` | Проверка живости: `{"status": "ok"}`. |
| `POST` | `/api/checks` | Создать проверку по загруженным документам. |
| `GET` | `/api/checks/{check_id}` | Получить результат проверки по идентификатору. |
| `GET` | `/api/checks/{check_id}/table` | Таблица замечаний для специалиста: четыре колонки и проверенные цитаты. |
| `GET` | `/api/checks/{check_id}/documents/{document_id}` | Страницы документа-источника; `?quote=...` ищет цитату. |

Ответы — JSON. Кодировка UTF-8. Идентификатор `check_id` — строка, её возвращает
`POST`; она нужна для всех последующих `GET`.

## 2. `POST /api/checks`

Запрос — `multipart/form-data`.

| Поле | Обязательно | Тип | Смысл |
|---|---|---|---|
| `files` | да | файл, повторяется | Документы проверки. Каждый файл добавляется отдельным полем с тем же именем. |
| `criteria` | нет | файл (UploadFile) | Набор критериев в любом текстовом формате: JSON или простой TXT (`criteria-demo-01.txt`). Формат определяется по содержимому, расширение значения не имеет. Включает эталонную сверку и сверку с примерами. Если поле отсутствует, `criteria_set_id` и `example_comparison` в результате будут `null`. |
| `prompt_asset_id` | нет | string | Идентификатор пресета системного промпта из `/api/prompts`. |
| `system_prompt` | нет | string | Отредактированный в интерфейсе системный промпт. Имеет приоритет над `prompt_asset_id`; обязательные правила добавляются поверх. |

Ответ `200` (гарантированный минимум):

```json
{"check_id": "c_01J8...", "status": "completed"}
```

| Поле | Тип | Смысл |
|---|---|---|
| `check_id` | string | Идентификатор созданной проверки. |
| `status` | string | `completed` — проверка завершена, результат доступен через `GET`; `failed` — проверка не выполнена. |
| `error` | string или `null` | Человекочитаемая причина при `failed`, например имя неподдерживаемого файла; при успехе `null`. |

Текущая реализация возвращает в `POST` весь результат сразу (те же поля, что и
`GET`). Стабильным контрактом считайте `check_id` и `status`, а полный результат
читайте через `GET /api/checks/{check_id}`.

`status` и `error` — не вердикт по закупке, а состояние технического запроса.

Пример ошибки: загрузка `malware.exe` даёт `status: "failed"` и `error`, в котором
названо имя файла. Файлы с расширениями вне списка из раздела 6 не принимаются.

## 3. `GET /api/checks/{check_id}`

Ответ `200`:

```json
{
  "check_id": "c_01J8...",
  "status": "completed",
  "mode": "demo",
  "model_called": false,
  "findings": [],
  "documents": [],
  "warnings": [],
  "notes": [],
  "gaps": [],
  "criteria_set_id": "criteria-demo-01",
  "reference": null,
  "example_comparison": null,
  "disclaimer": "Результаты сгенерированы ИИ и носят информационный характер. Они не являются юридическим заключением и не заменяют проверку специалистом.",
  "error": null
}
```

| Поле | Тип | Смысл |
|---|---|---|
| `check_id` | string | Идентификатор проверки, совпадает с запрошенным. |
| `status` | string | `completed` или `failed`. При `failed` смотрите `error`. |
| `mode` | string | `demo` — модель не вызывалась; `local`, `global` или `hybrid` — замечания получены от соответствующих моделей. |
| `model_called` | boolean | `true`, если был выполнен вызов модели. В демо-режиме `false`. |
| `findings` | array | Замечания. Пустой массив означает «замечаний не найдено», а не «закупка корректна». Формат — раздел 4. |
| `documents` | array | Документы проверки: `file_name`, `document_id`, `document_type`, `pages` (число страниц), `status` (`read`). |
| `warnings` | array<string> | Предупреждения чтения, которые не являются замечаниями (например, файл прочитан, но текста нет). |
| `notes` | array | Дополнительные заметки от модели; в демо-режиме пусто. |
| `gaps` | array | Пробелы, отмеченные моделью; в демо-режиме пусто. |
| `error` | string или `null` | Причина неудачи; заполнен при `failed`. |
| `criteria_set_id` | string или `null` | `criteria_set_id` из переданного JSON; `null`, если критерии не загружались. Присутствует и при `failed`. |
| `prompt` | object или `null` | Метаданные системного промпта: `asset_id` (`custom`, `default` или id пресета), `label`, `system_prompt`. Присутствует и при `failed`. |
| `models` | array<string> | Какие модели реально вызывались. |
| `privacy` | string или `null` | Уровень маскирования: `off`, `balanced`, `strict`. |
| `reference` | object или `null` | Сверка с эталонами из SQLite. `null`, если для набора критериев нет эталона. Поля: `criteria_set_id`, `title`, `status`, `summary`, `checks[]`. |
| `example_comparison` | object или `null` | Сверка загруженных документов между собой и с архивом готовых примеров. `null`, если критерии не загружены. Поля: `status`, `archive`, `examples_count`, `observations[]`, `discrepancies[]`, `disclaimer`. |
| `disclaimer` | string | Предупреждение, что результат сгенерирован ИИ и не является юридическим заключением. Дублируется в интерфейсе и экспорте. |

Неизвестный `check_id` даёт `404`:

```json
{"error": "Check c_unknown not found"}
```

Практика опроса: после `POST` возьмите `check_id`, запросите `GET` и читайте
результат. `completed` и `failed` — конечные состояния; если реализация вернёт
промежуточный статус, повторяйте `GET` с паузой, пока статус не станет конечным.

### 3.1. Сверка с готовыми примерами

`example_comparison` строится детерминированно, без вызова модели. Архив
`backend/resources/examples/contracts.zip` содержит справочные образцы.
Сервис сначала ищет расхождения между загруженными документами, затем сравнивает
те же роли с каждым примером и возвращает все несовпадения с источниками.

`discrepancies[]` содержит `kind`, `criterion_id`, `title`, `role`, `detail` и
`sources[]`. Возможные `kind`:

* `missing_in_uploaded_package` — факт не найден в загруженном комплекте;
* `conflict_between_uploaded_documents` — в комплекте указаны разные значения;
* `different_from_example` — значение отличается от значения в примере;
* `missing_in_example` — в примере нет подтверждения роли. Это справочная
  информация и не меняет `example_comparison.status`.

`example_comparison.status` принимает значения `checked`, `conflict`,
`no_criteria` (загруженный JSON критериев отсутствует) и `empty` (нет
документов). Для `no_criteria`/`empty` поля `archive` и `examples_count`
могут отсутствовать.

Каждый элемент `sources[]` — это `origin` (`uploaded` или `example`), `role`,
`value`, `unit` и `source` с `document_id`, `document_type`, `page`, `fragment`.
Пример не является нормативным документом; это следует из `disclaimer`.

CLI: `python -m app.example_corpus list` и
`python -m app.example_corpus compare --criteria <file> <files|dir>`.

## 4. Структура замечания (`findings[]`)

| Поле | Тип | Смысл |
|---|---|---|
| `id` | string | Стабильный идентификатор замечания, например `F-001`. |
| `kind` | string | Категория. В демо-режиме — `contradiction`; модель в промпте ограничена `contradiction`, `ambiguity`, `gap`, `normative`. |
| `fragment` | string | Фрагмент/предмет замечания, коротко. |
| `what_is_wrong` | string | Что именно не сходится. |
| `why_it_matters` | string | Почему это важно для проверки. |
| `suggested_fix` | string | Предлагаемое исправление. |
| `sources` | array | Подтверждающие цитаты. Формат ниже. |
| `related_criterion` | string или `null` | Связанный критерий, если модель его указала. |
| `analog` | object или `null` | Пример практики по другой закупке с полем `note`; контекст, не решение по текущей заявке. Список аналогов в репозитории пуст, пока нет проверенных примеров. |

`what_is_wrong`, `why_it_matters` и `suggested_fix` обязательны для каждого
замечания. Замечание без подтверждённой цитаты не должно показываться как
доказательство.

### Источник (`sources[]`)

| Поле | Тип | Смысл |
|---|---|---|
| `file_name` | string | Имя загруженного файла. |
| `document_id` | string | Идентификатор документа внутри проверки. |
| `document_type` | string | Тип: `contract`, `act`, `protocol`, `invoice`, `waybill`, `other`. |
| `page` | integer | Номер страницы (или листа). |
| `quote` | string | Точная цитата из документа. |
| `anchor` | string | Привязка внутри страницы, например `п. 3.1`. |
| `verified` | boolean | `true` — цитата найдена в загруженном тексте; `false` — не найдена. |

Правило верификации: перед выдачей каждая цитата сверяется с текстом документа.
Если цитата выдумана моделью, она отбрасывается. В интерфейсе показывайте только
`verified: true`; записи с `verified: false` не являются подтверждением.
Слишком короткие совпадения (например, одно число `10`) не принимаются.

### 4.1. Таблица и просмотр источников

`GET /api/checks/{check_id}/table` возвращает массив строк: `id`, `kind`,
`fragment`, `what_is_wrong`, `why_it_matters`, `suggested_fix`, `sources` и
`regulation`. Четыре поля `fragment`, `what_is_wrong`, `why_it_matters` и
`suggested_fix` соответствуют колонкам специалиста. У противоречия в `sources`
сохраняются обе цитаты.

`GET /api/checks/{check_id}/documents/{document_id}` возвращает `file_name`,
`document_type` и `pages` с номерами и текстом. Параметр `quote` добавляет
`matches` с номером страницы, смещением и фрагментом вокруг цитаты. Неизвестный
`document_id` даёт `404`.

### 4.2. Хранение и нормативные ссылки

Результат проверки сохраняется в SQLite; путь задаётся переменной
`PRECHECK_DB_PATH` (по умолчанию `data/precheck.sqlite3`, файл исключён из git).
Результат доступен после перезапуска процесса.

Форма POST /api/checks принимает поле procurement_law со значением 44-ФЗ (по умолчанию) или 223-ФЗ. Закон сохраняется в результате. При 223-ФЗ положение заказчика можно загрузить с остальными файлами. Проверка ссылок использует только записи выбранного закона из data/normative-registry.json. Неизвестные пары код/пункт удаляются из поля regulation с предупреждением. Схема реестра — в [normative-citations](normative-citations.md).

## 5. Статусы и режимы — коротко

| Значение | Где | Что означает | Что делать |
|---|---|---|---|
| `completed` | `status` | Проверка завершена | Прочитать `findings`, `documents`, `warnings`. |
| `failed` | `status` | Проверка не выполнена | Прочитать `error`, исправить входные данные. |
| `demo` | `mode` | Ключ модели не задан | Показывать как демонстрационный прогон. |
| `local` / `global` / `hybrid` | `mode` | Модель настроена и вызвана | Цитаты всё равно проходят верификацию. |
| `true` / `false` | `model_called` | Был ли вызов модели | Использовать вместе с `mode`. |
| `404` | HTTP-код `GET` | Неизвестный `check_id` | Проверить идентификатор из ответа `POST`. |

Статусы строк матрицы (`confirmed`, `partial`, `missing`, `conflict`) и
`rule_result` (`pass`, `fail`, `unknown`, `not_evaluated`) описывают состояние
доказательной базы, а не решение по заявке. Решение принимает специалист.

## 6. Проверка правописания

Правописание работает с тем же роутером моделей, но в текущей реализации
используются локальные правила из `backend/resources/spellcheck/`. Исходный текст
никогда не изменяется: API возвращает только диапазоны и варианты исправлений.

### `POST /api/spellcheck`

Тело JSON: `{"text": "...", "tables": ...}`. Необязательный `tables` — список
правил или объект с ключами `spelling`, `toponyms`, `organisations`,
`fio_positions`; каждое значение — массив записей или CSV-строка.

Ответ `200`:

```json
{
  "issues": [
    {"start": 7, "end": 19, "original": "соглосование",
     "suggestion": "согласование", "kind": "spelling", "source": "spelling.json"}
  ],
  "text_unchanged": true,
  "disclaimer": "Результаты сгенерированы ИИ ..."
}
```

`start`/`end` — полуоткрытый диапазон в исходной строке. `kind` принимает
`spelling`, `toponym`, `organisation`, `fio_position`.

### `GET /api/spellcheck/evaluation`

Прогоняет 140 размеченных синтетических писем три раза и возвращает:
`runs`, `letters`, `tp`, `fp`, `fn`, `precision`, `recall`, `f1`,
`median_seconds_per_page`. Спаны сравниваются по `(start, end, kind)`.

## 6.1. Системные промпты

Готовые пресеты лежат в `backend/resources/prompts/` и доступны через API:

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/api/prompts` | Список пресетов: `id`, `label`, `description`, `system_prompt` |
| `GET` | `/api/prompts/{prompt_id}` | Один пресет; `404`, если id неизвестен |

Пять ролей: `procurement-officer` (специалист по закупкам), `lawyer`
(юрист), `technical-specialist` (технический специалист), `editor` (редактор)
и `user` (пользовательская роль с пустым текстом). В интерфейсе роль можно
выбрать, а текст системного промпта — отредактировать прямо на странице.
Кнопка «Вернуть пресет» восстанавливает исходный текст; для роли `user` он
пустой, поэтому инструкцию можно написать с нуля.

Чтобы применить роль при создании проверки, передайте в `POST /api/checks`
Form-поле `prompt_asset_id`. Отредактированный текст отправляется полем
`system_prompt` и имеет приоритет над пресетом. Обязательные правила
верификации цитат, сверки между документами и с примерами, а также запрет
итоговых суждений добавляются поверх любого промпта и не отключаются.
Результат `GET /api/checks/{check_id}` содержит объект `prompt` с полями
`asset_id`, `label` и `system_prompt`, чтобы было видно, под каким промптом
получен ответ модели.

CLI: `python -m app.prompt_assets list` и
`python -m app.prompt_assets show <id>`.

## 7. Переменные окружения модели

| Переменная | Назначение |
|---|---|
| `PRECHECK_MODEL_API_KEY` | Ключ API модели. Без него ответ помечен `mode: "demo"`, `model_called: false`. |
| `PRECHECK_GLOBAL_API_KEY` | Альтернативное имя ключа; `PRECHECK_MODEL_API_KEY` имеет приоритет. |
| `PRECHECK_MODEL_BASE_URL` | Базовый URL API модели. |
| `PRECHECK_MODEL_NAME` | Имя модели. |
| `PRECHECK_CORS_ORIGINS` | Comma-separated список разрешённых browser origins. По умолчанию локальные 8000/8080/5173 и `null` для `file://`. |

Если ключ задан, но вызов модели завершился ошибкой, проверка получает
`status="failed"` и `error`; `mode` может остаться `demo`, а `model_called` —
`false`. Это техническая ошибка, а не вердикт по документам.

Пример для PowerShell (подставьте своё значение, не сохраняйте его в файлах):

```powershell
$env:PRECHECK_MODEL_API_KEY = "<ваш ключ>"
$env:PRECHECK_MODEL_BASE_URL = "https://example.invalid/v1"
$env:PRECHECK_MODEL_NAME = "<имя модели>"
```

`https://example.invalid/v1` — заведомо фиктивный адрес-заглушка, не реальный
сервис. Никакие ключи в репозиторий не добавляются.

## 8. Поддерживаемые форматы

`.txt`, `.md`, `.docx`, `.xlsx`, `.pdf`, `.html`, `.htm`, `.xml`. Разрывы страниц: `\f` в тексте/PDF,
маркеры `--- page N ---`, листы электронной таблицы. Дополнительно пакет может
содержать `manifest.json` с записями `{"file", "id", "type"}`.

## 9. Примеры запросов

Синтетический пакет из репозитория:

```bash
curl -s -X POST "http://127.0.0.1:8000/api/checks" \
  -F "files=@data/examples/TERM-DEMO-01/contract.txt" \
  -F "files=@data/examples/TERM-DEMO-01/spec.txt"
# {"check_id":"...","status":"completed",...}

curl -s "http://127.0.0.1:8000/api/checks/<check_id>"
# В демо-режиме: F-DEMO-01, kind=contradiction, два sources с verified=true.
```

С Criteria JSON:

```bash
curl -s -X POST "http://127.0.0.1:8000/api/checks" \
  -F "files=@data/examples/DEMO-SET-01/contract.txt" \
  -F "criteria=@data/examples/criteria-demo-01.txt;type=text/plain"
```

Python:

```python
import requests

base = "http://127.0.0.1:8000"
with open("data/examples/TERM-DEMO-01/contract.txt", "rb") as contract, \
     open("data/examples/TERM-DEMO-01/spec.txt", "rb") as spec:
    created = requests.post(
        f"{base}/api/checks",
        files=[
            ("files", ("contract.txt", contract, "text/plain")),
            ("files", ("spec.txt", spec, "text/plain")),
        ],
    ).json()
result = requests.get(f"{base}/api/checks/{created['check_id']}").json()
print(result["status"], result["mode"], result["findings"])
```

## 10. Демо-страница

[web/index.html](../web/index.html) — статическая страница без внешних CDN и секретов.
Откройте её локально, укажите базовый URL, загрузите файлы, при необходимости
вставьте Criteria JSON. Страница делает `POST`, затем `GET` и показывает
замечания вместе с цитатами и пометкой `verified`.

Для локальной разработки API разрешает только локальные origins
(`http://127.0.0.1:8000`, `http://localhost:8000`, `http://127.0.0.1:8080`,
`http://localhost:8080`, `http://127.0.0.1:5173`, `http://localhost:5173`)
и `null` для открытия страницы через `file://`. Список можно заменить через
`PRECHECK_CORS_ORIGINS`. Аутентификация намеренно не реализована: сервис
предназначен только для локального контура.

## 11. Ограничения

- сервис не выдает вердикт и не заменяет уполномоченного специалиста;
- примеры синтетические, без персональных данных и реальных ссылок;
- ключи и токены не хранятся в репозитории и не выводятся в ответы.
