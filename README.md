# Предварительная проверка закупочной заявки

Сервис сверяет документы закупки, показывает расхождения с источниками и не
выносит вердиктов. Модель помогает объяснить находки, но не является источником
истины: источник — документ, страница и дословный фрагмент.

> **Дисклеймер.** Результаты сгенерированы ИИ и носят информационный характер.
> Это не юридическое заключение. Итоговое решение принимает специалист.

[TOC]

## Почему это не просто чат-бот

| Принцип | Как реализовано |
| --- | --- |
| Неверие модели | Цитаты проверяются по исходному тексту; непроверенные отбрасываются |
| Честность | Нет модели — `mode=demo`, `model_called=false`, а не выдуманный ответ |
| Проверяемость | У каждого факта есть файл, страница и фрагмент |
| Без вердикта | Конфликт показывает обе стороны, не выбирает «правильное» значение |
| Приватность | Глобальная модель получает только маскированный текст |
| Воспроизводимость | Правила и эталоны — данные в репозитории, не «настроение» модели |

## Архитектура

```text
Браузер React (8080)
    │  same-origin /api
    ▼
nginx ──► FastAPI (8000)
              │
              ├─► documents.py / convert.py   извлечение текста с метками
              ├─► extraction.py / formula.py  факты, правила, расчёты
              ├─► reference_db.py             эталонная SQLite
              ├─► example_corpus.py           сверка с ZIP-примерами
              ├─► spellcheck.py               140 писем и справочники
              ├─► prompt_assets.py            4 роли системного промпта
              ├─► chat.py                     переписка и контракты
              ├─► chat.sqlite3                сообщения
              └─► ModelRouter                 local / global / hybrid
                      │
                      ├─► Ollama `qwen2.5:3b` внутри Compose
                      └─► любой OpenAI-совместимый API с ключом
```

## Быстрый старт

Нужны Docker и Docker Compose.

```bash
git clone https://github.com/onlygoing/nigadiya.git
cd nigadiya
./start.sh          # Linux и macOS
```

На Windows в PowerShell:

```powershell
.\start.ps1
```

На Windows можно просто дважды нажать `START.cmd` в корне проекта.
Для запуска без Docker с локально установленной Ollama используйте
`SETUP.cmd` (один раз) и `START-LOCAL.cmd`; подробности — в `CHECKLIST.md`.

Скрипты `start.sh`, `start.ps1` и `START.cmd` создают `.env` из `.env.example`
и поднимают Compose вместе с Ollama.

- Сайт: <http://localhost:8080>
- Health: <http://127.0.0.1:8080/api/health>
- Статус моделей: <http://127.0.0.1:8080/api/models/status>
- Документация API: <http://127.0.0.1:8000/docs> (внутри Compose)

Если Docker использовать нельзя:

```bash
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm ci
npm run dev
```

## Как провести проверку

1. Откройте раздел **01 Загрузка**.
2. Добавьте документы: PDF, DOCX, XLSX, PPTX, ODT, ODS, RTF, CSV, TSV, TXT,
   MD, JSON, YAML, HTML, XML, LOG, INI, CFG, SQL.
3. Приложите набор критериев отдельным полем — подойдёт любой текстовый файл.
   Для человека удобнее TXT, пример: `backend/data/examples/criteria-demo-01.txt`.
4. В реальном режиме выберите закон закупки: 44-ФЗ или 223-ФЗ. Для 223-ФЗ
   приложите положение о закупке заказчика, если оно есть.
5. Выберите роль модели: локальная, глобальная или гибрид; при необходимости
   отредактируйте системный промпт в разделе **06 Промпт**.
6. Нажмите **Проверить комплект** и откройте разделы **03 Замечания** и
   **04 Примеры**.

Для быстрого показа нажмите **Подставить демо-комплект**. Демо не вызывает
модели и честно помечает себя как `demo`.

## Что проверяется

### Факты и цитаты

Из документа извлекаются суммы, количества, сроки и доли. Каждый факт хранит
источник: документ, тип, страницу и фрагмент. Если в комплекте два разных
значения, показываются оба; сервис не выбирает «правильный».

### Эталонная SQLite

Отдельная база `PRECHECK_REFERENCE_DB_PATH` хранит эталонные профили и
проверки. Профили можно загружать из JSON или выводить из самих критериев.

```bash
cd backend
python -m app.reference_db init
python -m app.reference_db list
python -m app.reference_db show criteria-demo-01
python -m app.reference_db from-criteria data/examples/criteria-demo-01.txt
```

Статусы сравнения: `match`, `conflict`, `checked`, `missing`.

### Критерии в TXT

Формат определяется по содержимому: файл, начинающийся с `{`, читается как JSON,
остальные — как простой текст. Пример (`criteria-demo-01.txt`):

```text
набор: criteria-demo-01
версия: 1.0
кейс: procurement-precheck
единицы: RUB, pcs, day, count, ratio

критерий C-01: Сумма контракта не более 1 500 000 RUB
  единица: RUB
  факт amount: договор, протокол; обязательно
  правило: amount <= 1500000 RUB
```

Поддерживаются русские названия типов документов, числа с пробелами и запятой,
модификаторы `обязательно`, `ключ`, `мин. количество`, а также формулы вида
`confirmed_lines / total_lines >= 0,95 ratio`. Ошибки показывают номер строки.

### Сверка с готовыми примерами

Архив `backend/resources/examples/contracts.zip` содержит готовые образцы
документов. Сервис сначала сравнивает загруженные документы между собой, затем
с каждым примером и показывает все расхождения:

- `conflict_between_uploaded_documents` — разные значения внутри комплекта;
- `missing_in_uploaded_package` — роль не найдена в загруженных файлах;
- `different_from_example` — значение отличается от образца;
- `missing_in_example` — образец молчит о роли (справочное расхождение).

### Правописание

Раздел **05 Правописание** показывает ошибку и вариант исправления рядом с
оригиналом, не меняя исходный текст. Встроенный набор содержит 140 размеченных
писем и три прогона метрик.

```bash
cd backend
python -m app.spellcheck check "Соглосование для ООО Ромшка."
python -m app.spellcheck evaluate
```

### Системные промпты

Пять ролей: закупщик, юрист, технический специалист, редактор и
«Пользовательская роль» с пустым промптом. Промпт можно редактировать прямо
в интерфейсе; пользовательскую роль можно написать с нуля. На сервере поверх
любого текста дописываются обязательные правила: только JSON, дословные цитаты,
обе стороны конфликта, без итоговых суждений, сначала внутренняя сверка, затем
примеры.

```bash
cd backend
python -m app.prompt_assets list
python -m app.prompt_assets show lawyer
```

### Переписка закупщика и поставщика

Раздел **07 Переписка** хранит один локальный тред `demo-thread`. Переключатель
ролей меняет отправителя. Можно отправить короткое сообщение или приложить
контракт и скачать его обратно.

```text
GET  /api/chat
POST /api/chat/text
POST /api/chat/contract
GET  /api/chat/contract/{message_id}
```

Сообщения находятся в `PRECHECK_CHAT_DB_PATH`, файлы — в
`data/chat/demo-thread`. Сообщения не редактируются и не удаляются.

### Конвертер для LLM

`backend/app/convert.py` превращает документы в текст с метками файлов и
страниц. JSON-варианта намеренно нет.

```bash
cd backend
python -m app.convert data/examples/DEMO-SET-01 -o ../kit.txt
```

Метки: `=== FILE`, `=== ID`, `=== TYPE`, `=== PAGE`, `=== END FILE`.

## HTTP API

| Метод и путь | Назначение |
| --- | --- |
| `GET /health`, `GET /api/health` | Проверка живости |
| `GET /api/models/status` | Доступность локальной и глобальной моделей |
| `GET /api/prompts`, `GET /api/prompts/{id}` | Пресеты системного промпта |
| `POST /api/checks` | Создание проверки; multipart с файлами и `criteria` |
| `GET /api/checks/{id}` | Полный результат проверки |
| `POST /api/spellcheck` | Проверка правописания без изменения текста |
| `GET /api/spellcheck/evaluation` | Метрики на 140 письмах × 3 прогона |
| `GET /api/chat` | Сообщения треда |
| `POST /api/chat/text` | Текстовое сообщение |
| `POST /api/chat/contract` | Сообщение с контрактом |
| `GET /api/chat/contract/{id}` | Скачивание контракта |
| `GET /table`, `GET /documents/{id}` | Внутренние таблицы и документы |

Пример проверки:

```bash
curl -X POST http://127.0.0.1:8080/api/checks \
  -F "mode=global" \
  -F "files=@backend/data/examples/DEMO-SET-01/contract.txt" \
  -F "criteria=@backend/data/examples/criteria-demo-01.json;type=application/json"
```

## Переменные окружения

| Переменная | По умолчанию | Назначение |
| --- | --- | --- |
| `PRECHECK_MODEL_MODE` | `hybrid` | `local`, `global` или `hybrid` |
| `PRECHECK_PRIVACY_LEVEL` | `balanced` | `off`, `balanced`, `strict` |
| `PRECHECK_LOCAL_BASE_URL` | `http://ollama:11434/v1` | Адрес локальной модели |
| `PRECHECK_LOCAL_MODEL` | `qwen2.5:3b` | Имя локальной модели |
| `PRECHECK_MODEL_API_KEY` | пусто | Ключ глобальной модели |
| `PRECHECK_GLOBAL_API_KEY` | пусто | Псевдоним ключа |
| `PRECHECK_MODEL_BASE_URL` | OpenAI API | Адрес глобальной модели |
| `PRECHECK_MODEL_NAME` | `gpt-4o-mini` | Имя глобальной модели |
| `PRECHECK_DB_PATH` | `data/precheck.sqlite3` | Результаты проверок |
| `PRECHECK_REFERENCE_DB_PATH` | `data/reference.sqlite3` | Эталонные проверки |
| `PRECHECK_CHAT_DB_PATH` | `data/chat.sqlite3` | Переписка |
| `PRECHECK_CORS_ORIGINS` | локальный список | Разрешённые источники браузера |

## Разработка и проверки

Backend:

```bash
cd backend
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q -W error::ResourceWarning
```

SQLite-соединения открываются только через `app.db.open_db`: транзакция
коммитится или откатывается, а соединение всегда закрывается. Это убирает
утечки и `ResourceWarning`.

Frontend:

```bash
cd frontend
npm ci
npm test              # Vitest + Testing Library
npm run test:coverage # отчёт v8 в text и html
npm run build
```

CI на каждом push запускает pytest, Vitest с покрытием, сборку фронтенда и
сборку обоих Docker-образов. CD публикует образы в GHCR.

## Проверенное состояние

- Backend: **137 тестов**, без `ResourceWarning`.
- Frontend: **17 тестов**, покрытие около **74%** операторов.
- `npm run build`, `docker compose config -q`, сборка образов — успешно.
- Live-прогон через браузер: локальная модель, критерии, расхождения с
  примерами, правописание, редактируемый промпт, переписка и экспорт DOCX.
- Некорректный JSON от модели даёт `status=failed` и `model_called=true`,
  а не молчаливый демо-ответ.
- `/api/health` → `{"status":"ok"}`.
- CI и CD зелёные.

## Ограничения

- Эталоны, справочники, письма и документы примеров синтетические; реестр
  содержит ссылки на статьи 44-ФЗ и 223-ФЗ, но не заменяет проверку текста
  нормы и её применимости специалистом.
- F1 = 1.000 получен на собственном размеченном наборе и показывает
  детерминированность механизма, а не качество на реальных данных.
- Авторизации нет намеренно: локальный контур хакатона.
- Ollama занимает около 1.9 ГБ и генерирует ответ до 90 секунд; не
  скачивайте модель на сцене.
- Лимиты выборки примеров: до 8 файлов и до 8 страниц на файл.

## Документация

* [Контракт API](backend/docs/api.md)
* [Спецификация маршрутизации моделей](docs/superpowers/specs/2026-11-28-model-routing-and-spellcheck-design.md)
* [Спецификация переписки](docs/superpowers/specs/2026-11-29-buyer-supplier-chat-design.md)
* [План переписки](docs/superpowers/plans/2026-11-29-buyer-supplier-chat.md)
* [Репозиторий](https://github.com/onlygoing/nigadiya)

## See also

* https://github.com/onlygoing/nigadiya/actions
* https://www.conventionalcommits.org/en/v1.0.0/
* https://docs.docker.com/compose/
