# Передача интеграции владельцу

Ветка: `feat/procurement-backend`. Репозиторий: `nigadiya`.
Слияние в `main` выполняет **только владелец**. Автор этого документа не делал
`merge`, `push` и коммиты и не менял код приложения.

## 1. Что передаётся

- Бэкенд ядра: извлечение фактов из документов, привязка к source, матрица
  подтверждений, пробелы, противоречия и вычисления по формулам.
- HTTP-контракт: `POST /api/checks` и `GET /api/checks/{check_id}`; полное
  описание полей — в [api.md](api.md).
- Документация: `README.md`, `docs/api.md`, `docs/handoff.md`.
- Демо-страница: `web/index.html` — загрузка файлов, опрос результата, вывод
  замечаний и проверенных цитат. Без внешних CDN и без секретов.

### Состояние реализации на момент проверки

Документы написаны по контракту из задачи и по контрактным тестам
`tests/test_api.py`. Когда я начинал, `app/main.py` содержал только предыдущий
синхронный интерфейс `/check` и `/export`; к моменту повторной проверки
координатор добавил на ветку `POST /api/checks` и `GET /api/checks/{check_id}`
(файлы `app/checks.py`, `app/findings.py`, `app/model.py`, `app/analogs.py`),
документация обновлена под реальный ответ.

Перед передачей всё равно выполните `pytest -q` (особенно `tests/test_api.py`),
проверьте `GET /health` и убедитесь, что `/api/checks` присутствует на ветке.
Если тесты не зелёные — это незавершённая интеграция, передача владельцу только
после неё.

## 2. Локальный запуск

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# POSIX:   source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Проверка живости:

```bash
curl -s http://127.0.0.1:8000/health
# {"status":"ok"}
```

## 3. Переменные окружения

| Переменная | Обязательна | Смысл |
|---|---|---|
| `PRECHECK_MODEL_API_KEY` | нет | Ключ модели. Без ключа: `mode="demo"`, `model_called=false`. |
| `PRECHECK_MODEL_BASE_URL` | нет | Базовый URL модели. |
| `PRECHECK_MODEL_NAME` | нет | Имя модели. |

Без ключа сервис работает в демо-режиме — это нормально для локального
прогона. Ключи не добавляйте в репозиторий, документацию и ответы API.
Для Windows:

```powershell
$env:PRECHECK_MODEL_API_KEY = "<ваш ключ>"
$env:PRECHECK_MODEL_BASE_URL = "https://example.invalid/v1"
$env:PRECHECK_MODEL_NAME = "<имя модели>"
```

Адрес `example.invalid` — фиктивная заглушка, не реальный сервис.

## 4. Форматы и входные данные

Поддерживаются `.txt`, `.md`, `.docx`, `.xlsx`, `.pdf`. Повторяемое поле
`files`, необязательное поле `criteria` с JSON набора критериев. Разрывы
страниц: `\f`, маркеры `--- page N ---`, листы таблицы. Неподдерживаемое
расширение даёт `status="failed"` и `error` с именем файла.

Пример набора: `data/examples/criteria-demo-01.json`, пакет:
`data/examples/DEMO-SET-01`. Всё синтетическое.

## 5. Пример запроса

```bash
curl -s -X POST "http://127.0.0.1:8000/api/checks" \
  -F "files=@data/examples/TERM-DEMO-01/contract.txt" \
  -F "files=@data/examples/TERM-DEMO-01/spec.txt"

curl -s "http://127.0.0.1:8000/api/checks/<check_id>"
# Демо-режим: F-DEMO-01 с двумя цитатами verified=true.
# Полный пример ответа: data/examples/TERM-DEMO-01/finding-example.json.
```

С критериями:

```bash
curl -s -X POST "http://127.0.0.1:8000/api/checks" \
  -F "files=@data/examples/DEMO-SET-01/contract.txt" \
  -F "criteria=@data/examples/criteria-demo-01.json;type=application/json"
# criteria_set_id в ответе: criteria-demo-01.
```

Что смотреть в ответе: `status` (`completed`/`failed`), `mode` (`demo`/`model`),
`model_called`, `findings` (каждое замечание и его `sources` с `verified`),
`documents`, `warnings`, `notes`, `gaps`, `criteria_set_id`, `error` при неудаче. Неизвестный id
даёт `404` с `{"error": "Check ... not found"}`. Назначение каждого поля — в
[api.md](api.md), разделы 3–5.

## 6. Проверка перед передачей

- [ ] `pytest -q` проходит, включая контрактные тесты `tests/test_api.py`.
- [ ] `GET /health` возвращает `{"status":"ok"}`.
- [ ] `POST /api/checks` с синтетическими файлами возвращает `check_id`.
- [ ] `GET /api/checks/{check_id}` возвращает `findings`, `documents`, `warnings`, `notes`, `gaps`, `mode`, `model_called`.
- [ ] Неизвестный id даёт `404` с читаемым `error`.
- [ ] Загрузка неподдерживаемого файла даёт `failed` и имя файла в `error`.
- [ ] Демо-страница открывается локально и показывает цитаты с `verified: true`.
- [ ] В репозитории нет ключей, персональных данных и реальных ссылок ЕИС.

## 7. Демо-страница и CORS

Откройте `web/index.html` локально, укажите `http://127.0.0.1:8000` в поле Base
URL, загрузите файлы, при желании вставьте Criteria JSON. Страница отправляет
`POST`, затем опрашивает `GET` и аккуратно выводит замечания и цитаты.

Координатор добавил `CORSMiddleware` с `allow_origins=["*"]`,
`allow_methods=["*"]`, `allow_headers=["*"]`. Благодаря этому страница работает
и из файла (`file://`, origin `null`), и с другого локального порта. Это проверено
в браузере: загрузка `TERM-DEMO-01` даёт `F-DEMO-01` с двумя цитатами
`verified: true`.

Настройка широкая и годится только для локальной разработки. Перед публикацией
владельцу стоит заменить `*` на конкретные origins. Это уже изменение кода —
не часть моей зоны; страница при ошибке показывает понятную подсказку.

## 8. Шаблон описания PR

```markdown
## Что сделано
Асинхронный контракт проверки документов: POST /api/checks и GET /api/checks/{id},
замечания с верифицированными цитатами, демо-режим без ключа модели.
Документация: README.md, docs/api.md, docs/handoff.md. Демо: web/index.html.

## Запуск
python -m venv .venv
# Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
Открыть web/index.html, Base URL = http://127.0.0.1:8000.
Проверка: pytest -q; curl -s http://127.0.0.1:8000/health

## Переменные окружения
PRECHECK_MODEL_API_KEY, PRECHECK_MODEL_BASE_URL, PRECHECK_MODEL_NAME.
Без ключа: mode="demo", model_called=false. Секреты в репозиторий не добавлять.

## Форматы
.txt, .md, .docx, .xlsx, .pdf. Поле files повторяемое, criteria — файл с JSON (необязательно).

## Пример запроса
curl -s -X POST "http://127.0.0.1:8000/api/checks" \
  -F "files=@data/examples/TERM-DEMO-01/contract.txt" \
  -F "files=@data/examples/TERM-DEMO-01/spec.txt"
curl -s "http://127.0.0.1:8000/api/checks/<check_id>"

## Данные
Все примеры синтетические; реальных закупок, реквизитов и ссылок ЕИС нет.

## Внимание при слиянии
Слияние в main выполняет владелец. Перед слиянием должны присутствовать /api/checks на ветке
и зелёные контрактные тесты. Для публикации ограничить CORS-origins (сейчас `*`).
```

## 9. Границы и открытые вопросы

Мной изменены только `README.md`, `docs/api.md`, `docs/handoff.md`,
`web/index.html`. Не трогались `app/`, `tests/`, `requirements.txt`,
`pyproject.toml`, git.

Вопросы координатору были отправлены. По имеющемуся коду ответы получены:
`/api/checks` присутствуют на ветке, `criteria` — файловая multipart-часть,
`documents` — объекты с `file_name`, `document_id`, `document_type`, `pages`
(число) и `status`, `warnings` — массив строк; CORS для демо добавлен.
Оговорка для владельца: `allow_origins=["*"]` подходит только для локальной
разработки, перед публикацией origins нужно конкретизировать. Код меняю не я.
