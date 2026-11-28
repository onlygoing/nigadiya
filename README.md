# nigadiya

Сервис предварительной проверки комплекта документов закупки. Он извлекает
факты из файлов, привязывает каждый факт к документу, странице и дословному
фрагменту, сопоставляет их с критериями и показывает таблицу замечаний.
Решение по заявке сервис **не принимает** — оно остаётся за специалистом.

> **Дисклеймер.** Результаты сгенерированы ИИ и носят информационный характер.
> Это не юридическое заключение; итог проверяет специалист. То же предупреждение
> показывается в интерфейсе, в API (`disclaimer`) и в экспортируемых отчётах.

[TOC]

## Что есть в репозитории

| Слой | Что делает | Где лежит |
| --- | --- | --- |
| Бэкенд | FastAPI, чтение DOCX/XLSX/PDF/TXT/MD, извлечение фактов, проверка цитат, SQLite, правописание | `backend/app/` |
| Критерии | Правила и формулы как данные, а не код | `backend/data/examples/*.json` |
| Фронтенд | React 18 + Vite + TypeScript, таблица замечаний и экспорт в DOCX/TXT | `frontend/src/` |
| Конвертер | Перевод пакета документов в текст с метками файлов и страниц для LLM | `backend/app/convert.py` |
| Эталонная БД | SQLite с синтетическими эталонами для точной сверки фактов | `backend/app/reference_db.py`, `backend/reference-sets.json` |
| CI/CD | Тесты, сборка образов, публикация в GHCR | `.github/workflows/` |
| Локальный запуск | Docker Compose: API на `:8000`, сайт на `:8080` | `docker-compose.yml` |

В репозитории только синтетические примеры. Реальных закупок, персональных
данных, ссылок ЕИС и ключей API нет.

## Быстрый старт

Linux/macOS:

```bash
./start.sh
```

Windows (PowerShell):

```powershell
.\start.ps1
```

Скрипты лежат в корне репозитория: [`start.sh`](start.sh) для Linux/macOS и
[`start.ps1`](start.ps1) для Windows PowerShell. Если не можете их найти —
это они; отдельной папки со скриптами нет. Они создадут `.env` из `.env.example`,
если его нет, и поднимут Compose вместе с локальной моделью Ollama.
Ключ глобальной модели можно оставить пустым — локальная модель работает и без
него.

* Сайт: http://localhost:8080
* Проверка живости API: http://localhost:8080/api/health
* Состояние моделей: http://localhost:8080/api/models/status
* Интерактивная документация API доступна внутри сети Compose на `backend:8000/docs`

Интерфейс обращается к API по тому же origin: базовый адрес `/api`, nginx
проксирует запросы в бэкенд. Поле **Адрес сервера** позволяет указать другой
источник запросов, если бэкенд запущен отдельно.

Локальная модель по умолчанию запускается в контейнере `ollama` внутри Compose
и доступна как `http://ollama:11434/v1` с моделью `qwen2.5:3b`. При первом
старте модель скачивается (~1.9 ГБ); это можно сделать заранее:

```bash
docker compose --profile ollama exec -T ollama ollama pull qwen2.5:3b
```

Если у вас уже стоит Ollama на хосте, укажите в `.env`
`PRECHECK_LOCAL_BASE_URL=http://host.docker.internal:11434/v1` и запустите
Ollama с `OLLAMA_HOST=0.0.0.0`. Глобальная модель включается ключом в `.env`
или прямо в форме на странице. Ключ из формы хранится только в памяти вкладки
и никуда не записывается.

### Без Docker

```bash
cd backend
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest -q
uvicorn app.main:app --reload
```

```bash
cd ../frontend
npm ci
npm run build     # tsc -b && vite build
npm run dev
```

## Как работает проверка

1. Пакет файлов читается в документы с устойчивыми `document_id` и номерами
   страниц. Поддерживаются `.txt`, `.md`, `.docx`, `.xlsx`, `.pdf`, `.html`,
   `.htm`, `.xml`.
2. Критерии загружаются из JSON. Правила и формулы — данные: чтобы изменить
   проверку, правят JSON, а не код.
3. Из текста извлекаются кандидаты-факты. Факт без источника
   (`document`, `page`, `fragment`) не считается подтверждением.
4. Цитаты сверяются с загруженным текстом до выдачи результата. Не найденные
   цитаты отбрасываются; противоречия сохраняют обе стороны.
5. Результат сохраняется в SQLite (`PRECHECK_DB_PATH`) и доступен после
   перезапуска процесса.

Статусы `confirmed`, `partial`, `missing`, `conflict` и `rule_result` описывают
состояние доказательной базы. `completed` и `failed` — состояние технического
запроса. Ни одно из этих значений не является вердиктом по закупке.

### Эталонная сверка в SQLite

Результаты проверок хранятся в `PRECHECK_DB_PATH` (`data/precheck.sqlite3`).
Для сверки с эталонами добавлена **отдельная** SQLite-база
`PRECHECK_REFERENCE_DB_PATH` (по умолчанию `data/reference.sqlite3`). Она
создаётся автоматически из [`reference-sets.json`](backend/reference-sets.json)
и содержит две таблицы:

* `reference_sets` — профиль эталона: `criteria_set_id`, заголовок, источник;
* `reference_checks` — ожидаемое значение по роли: `op`, `expected`,
  `tolerance` и примечание.

```bash
cd backend

python -m app.reference_db init   # создать/обновить базу из JSON (идемпотентно)
python -m app.reference_db list   # список профилей
python -m app.reference_db show criteria-demo-01
```

При загрузке критериев с известным `criteria_set_id` сервис извлекает факты из
пакета и сравнивает их с эталоном. В результате `POST /api/checks` появляется
поле `reference` со строками `checks`: `status` принимает значения `match`,
`mismatch`, `conflict`, `missing`, `no_criterion` или `no_role`. Каждая строка
содержит `expected`, `observed` и `sources` — документ, страницу и фрагмент.
Если фактических значений несколько, сервис не выбирает «правильное», а
сообщает `conflict`. Для неизвестного набора критериев эталон выводится из
правил загруженного JSON (`python -m app.reference_db from-criteria <file>`),
поэтому `reference` не остаётся пустым, когда в критериях есть пороги.

Эталоны синтетические и нужны только для демонстрации механизма точной сверки.
Они не являются требованиями 44-ФЗ или реальной закупки.

### Сверка с готовыми примерами

Архив [`contracts.zip`](backend/resources/examples/contracts.zip) содержит
готовые примеры документов — это образцы для сравнения, а не нормативные акты.
Порядок проверки:

1. Значения по ролям критериев извлекаются из **загруженного комплекта**.
2. Если для роли нашлось несколько разных значений, сервис сообщает
   `conflict_between_uploaded_documents` и показывает обе цитаты.
3. Затем те же роли сравниваются с каждым примером из архива; отличия дают
   `different_from_example`, отсутствие факта — `missing_in_uploaded_package`.
   Отсутствие роли в образце фиксируется как `missing_in_example` и остаётся
   справочным: не меняет итоговый статус сверки.
4. Все расхождения попадают в поле `example_comparison` ответа и в раздел
   «Примеры» интерфейса. Источник указывается для каждой стороны сравнения.
   В интерфейсе набор критериев загружается отдельным полем «Набор критериев
   для сверки с примерами (JSON)»; без него сервис честно вернёт
   `status: "no_criteria"`.

```bash
cd backend
python -m app.example_corpus list
python -m app.example_corpus compare --criteria data/examples/criteria-demo-01.json data/examples/DEMO-SET-01
```

Архив признаётся справочным: пример не заменяет проверку исходного комплекта.
В естественном языке эту последовательность дополнительно задают обязательные
правила системного промпта.

### Проверка правописания

Второй сценарий хакатона — помощь в официальной деловой переписке. Сервис
принимает текст письма и три справочные таблицы: топонимы, организации,
ФИО с должностями. Каждое замечание содержит точные `start`/`end`, исходный
фрагмент, вариант исправления и источник правила. **Исходный текст не меняется**;
интерфейс показывает оригинал и предложение рядом.

```bash
cd backend

python -m app.spellcheck check "Просим соглосование договора."
python -m app.spellcheck evaluate
```

`evaluate` прогоняет 140 размеченных писем три раза и печатает precision,
recall, F1 и медианное время на страницу. В API: `POST /api/spellcheck` и
`GET /api/spellcheck/evaluation`. В интерфейсе — раздел «Правописание».
Набор писем и таблицы лежат в `backend/resources/spellcheck/` и не попадают
в монтируемый том `backend-data`.

## Системные промпты

Готовые пресеты для четырёх ролей лежат в `backend/resources/prompts/`:
`procurement-officer` (специалист по закупкам), `lawyer` (юрист),
`technical-specialist` (технический специалист), `editor` (редактор).
В интерфейсе раздел «Промпт» позволяет выбрать роль и **редактировать текст
непосредственно на сайте**: поле не readonly, кнопка «Вернуть пресет»
восстанавливает исходный вариант. Отредактированный текст отправляется в
`POST /api/checks` полем `system_prompt` и имеет приоритет над пресетом.
Обязательные правила проверки цитат, сверки с примерами и отсутствия вердиктов
добавляются бэкендом поверх любого текста — их нельзя отключить из UI.

```bash
cd backend
python -m app.prompt_assets list
python -m app.prompt_assets show lawyer
```

В запросе `POST /api/checks` роль выбирается полем `prompt_asset_id`.
Результат проверки содержит метаданные `prompt` с id, названием и итоговым
текстом промпта. CLI и пресеты описаны в [контракте API](backend/docs/api.md).

## Переписка закупщика и поставщика

Локальный тред `demo-thread` хранится в SQLite (`PRECHECK_CHAT_DB_PATH`,
по умолчанию `data/chat.sqlite3`). Переключатель роли в интерфейсе меняет
только отправителя следующего сообщения — отдельные аккаунты и авторизация
не используются. Поддерживаются короткие текстовые сообщения и вложения
контрактов; файлы пишутся в `data/chat/demo-thread` внутри тома
`backend-data`, а в списке сообщений остаются имя, размер и дата. Сообщения
не редактируются и не удаляются.

```bash
curl -s http://127.0.0.1:8080/api/chat
curl -s -X POST http://127.0.0.1:8080/api/chat/text \
  -H 'Content-Type: application/json' \
  -d '{"sender_role":"buyer","text":"Прошу уточнить срок поставки."}'
curl -s -X POST http://127.0.0.1:8080/api/chat/contract \
  -F 'sender_role=supplier' -F 'text=Проект контракта' \
  -F 'file=@backend/data/examples/DEMO-SET-01/contract.txt'
```

## HTTP API

| Метод | Путь | Назначение |
| --- | --- | --- |
| `GET` | `/health`, `/api/health` | `{"status":"ok"}` |
| `GET` | `/api/models/status` | Доступность локальной и глобальной моделей |
| `GET` | `/api/prompts` | Список пресетов системного промпта |
| `GET` | `/api/prompts/{prompt_id}` | Один пресет по идентификатору |
| `GET` | `/api/chat` | Сообщения треда `demo-thread` |
| `POST` | `/api/chat/text` | Текстовое сообщение от `buyer` или `supplier` |
| `POST` | `/api/chat/contract` | Сообщение с вложением контракта |
| `GET` | `/api/chat/contract/{message_id}` | Скачать вложенный контракт |
| `POST` | `/api/spellcheck` | Замечания по тексту письма; исходник не меняется |
| `GET` | `/api/spellcheck/evaluation` | Precision/recall/F1 и медиана времени, 3 прогона |
| `POST` | `/api/checks` | Создать проверку: `files` (повторяется), `criteria`, `prompt_asset_id`, `system_prompt`, переопределения моделей |
| `GET` | `/api/checks/{check_id}` | Полный результат: замечания, `reference`, `example_comparison`, `prompt` |
| `GET` | `/api/checks/{check_id}/table` | Таблица замечаний для специалиста |
| `GET` | `/api/checks/{check_id}/documents/{document_id}` | Страницы документа; `?quote=...` ищет цитату |
| `POST` | `/check` | Старый контракт: критерии + файлы → JSON |
| `POST` | `/export` | Старый контракт: критерии + файлы → Markdown |

Пример:

```bash
curl -s -X POST http://127.0.0.1:8080/api/checks \
  -F "files=@backend/data/examples/TERM-DEMO-01/contract.txt" \
  -F "files=@backend/data/examples/TERM-DEMO-01/spec.txt" \
  -F "mode=hybrid" -F "privacy_level=balanced"
```

Поля переопределений: `mode`, `privacy_level`, `local_base_url`, `local_model`,
`global_api_key`, `global_base_url`, `global_model`. Ключ из запроса не
сохраняется на диске.

Полный контракт полей, statuses и error-кейсов — в
[backend/docs/api.md](backend/docs/api.md).

## Конвертер для LLM

`backend/app/convert.py` превращает комплект файлов в текст, который можно
скопировать в промпт: у каждого файла сохраняются имя, `document_id`, тип и
точные страницы. Слово «точные» важно: текст не пересказывается, поэтому
цитаты из ответа модели можно сверить с исходником.

```bash
cd backend

python -m app.convert data/examples/TERM-DEMO-01/contract.txt \
  data/examples/TERM-DEMO-01/spec.txt

# Записать текст в файл
python -m app.convert -o ../kit.txt \
  data/examples/DEMO-SET-01/contract.txt

# Целая папка (файлы вне поддерживаемых форматов вызовут ошибку)
python -m app.convert data/examples/DEMO-SET-01
```

Формат вывода один — текст с метками
`=== FILE` / `=== ID` / `=== TYPE` / `=== PAGE` / `=== END FILE`. JSON-варианта
нет: утилита намеренно выдаёт только то, что можно прочитать как исходный
текст документа. Программный API: `convert_files(paths)` возвращает
`ConversionResult` со свойством `.text`. Повторяющиеся имена файлов получают
стабильные suffix-идентификаторы (`contract-txt-2`).

## Переменные окружения

| Переменная | Назначение |
| --- | --- |
| `PRECHECK_MODEL_MODE` | `local`, `global` или `hybrid` (по умолчанию `hybrid`) |
| `PRECHECK_PRIVACY_LEVEL` | `off`, `balanced` или `strict` (по умолчанию `balanced`) |
| `PRECHECK_LOCAL_BASE_URL` | OpenAI-совместимый URL локальной модели (по умолчанию `http://ollama:11434/v1`) |
| `PRECHECK_LOCAL_MODEL` | Имя локальной модели (по умолчанию `qwen2.5:3b`) |
| `PRECHECK_MODEL_API_KEY` | Ключ глобальной модели; пусто = глобальная недоступна |
| `PRECHECK_GLOBAL_API_KEY` | Альтернативное имя того же ключа; `PRECHECK_MODEL_API_KEY` имеет приоритет |
| `PRECHECK_MODEL_BASE_URL` | Базовый OpenAI-совместимый URL глобальной модели |
| `PRECHECK_MODEL_NAME` | Имя глобальной модели |
| `PRECHECK_DB_PATH` | Путь к SQLite результатов проверок (по умолчанию `data/precheck.sqlite3`) |
| `PRECHECK_REFERENCE_DB_PATH` | Путь к SQLite эталонов (по умолчанию `data/reference.sqlite3`) |
| `PRECHECK_CHAT_DB_PATH` | Путь к SQLite переписки (по умолчанию `data/chat.sqlite3`) |
| `PRECHECK_CORS_ORIGINS` | Comma-separated список origins; по умолчанию локальные 8000/8080/5173 и `null` |

Шаблон — [.env.example](.env.example). Файлы `.env` и `.env.*` игнорируются
git; ключи в репозиторий не коммитятся. Если ни одна модель не отвечает,
проверка завершается в демо-режиме: `mode: "demo"`, `model_called: false`,
`models: []`, с предупреждением в `warnings`. В гибридном режиме глобальная
модель получает только текст после маскирования реквизитов.

## CI/CD

* **CI** (`.github/workflows/ci.yml`): `pytest` на Python 3.12, `npm ci` +
  `npm run build` на Node 20, сборка обоих Docker-образов. Запускается на push
  в `main`/`devops`, на любом pull request и вручную.
* **CD** (`.github/workflows/cd.yml`): публикация образов в GHCR на push в
  `main`/`devops`, по тегу `v*` и вручную. Права даёт встроенный
  `GITHUB_TOKEN` с `packages: write`; дополнительных секретов не нужно.
* Образы: `ghcr.io/<владелец>/nigadiya-backend` и
  `ghcr.io/<владелец>/nigadiya-frontend`.

## Проверенное состояние

Проверки запускались локально 29 ноября 2026 года:

* `python -m pytest -q` в `backend/` — **110 passed** (Python 3.14.9).
* `npm ci && npm run build` в `frontend/` — успешно (Node 22.23.2, Vite 5.4).
* `python -m app.reference_db init/list/show` — база эталонов создаётся и
  читается; сверка демо-пакета даёт `match`, `mismatch` и `conflict` с источниками.
* `python -m app.convert` на синтетических примерах — только текст с метками.
* `python -m app.example_corpus list` и тесты сверки — расхождения внутри пакета
  и с примерами возвращаются с обеими цитатами.
* `python -m app.spellcheck evaluate` — precision/recall/F1 = 1.000 на
  синтетических 140 письмах, медиана времени измеряется за 3 прогона.
* `docker compose config -q`, `bash -n start.sh` и сборка образов — успешно.
* Свежий Compose с профилем `ollama`: главная страница `200`, `/api/health` →
  `{"status":"ok"}`, `/api/models/status` →
  `{"local":true,"global":false}`.
* `POST /api/checks` через прокси `/api` с `mode=local`:
  `status=completed`, `mode=local`, `model_called=true`, `models=["local"]`,
  warnings пусто. Локальная модель вернула замечания с верифицированными
  цитатами; дисклеймер и эталонная сверка присутствуют.
* `POST /api/checks` с недоступными моделями честно переходит в демо-режим:
  `mode="demo"`, `model_called=false`, `models=[]`.

## Ограничения

* Демо-режим не вызывает модель; режим с ключом требует доступного
  OpenAI-совместимого эндпоинта.
* CORS ограничен локальными origins (8000, 8080, 5173 и `file://`); список
  можно заменить через `PRECHECK_CORS_ORIGINS`.
* Авторизации в API нет по требованию заказчика. Сервис предназначен только
  для локального/внутреннего использования.
* Локальная модель запускается скриптами автоматически. Если используете
  Ollama на хосте, задайте `PRECHECK_LOCAL_BASE_URL=http://host.docker.internal:11434/v1`
  и запустите Ollama с `OLLAMA_HOST=0.0.0.0`. Интерфейс показывает доступность
  модели в разделе настроек.
* Реестр нормативных ссылок (`backend/data/normative-registry.json`) содержит
  только синтетические записи `SYNTH-DEMO`; неподтверждённые ссылки по-прежнему
  удаляются с причиной в `warnings`.
* Эталонная база, архив примеров и таблицы правописания содержат только
  синтетические и справочные данные; для реальной закупки нужны проверенные
  эталоны, образцы и справочники.

## Документация

* [Контракт API](backend/docs/api.md)
* [Схема критериев](backend/docs/criteria-schema.md)
* [Передача проекта владельцу](backend/docs/handoff.md)
* [План проверки](backend/docs/test-plan.md)
* [Спецификация маршрутизации моделей](docs/superpowers/specs/2026-11-28-model-routing-and-spellcheck-design.md)
* [План реализации Phase 1](docs/superpowers/plans/2026-11-28-model-routing-phase1.md)
