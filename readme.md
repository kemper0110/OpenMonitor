# OpenMonitor — Отчёт-инструкция для преподавателя

Этот документ — развёрнутый отчёт-инструкция по проекту **OpenMonitor**. В нём приведено краткое описание, архитектура, требования, инструкции по сборке и запуску, примеры API, ответы на типовые вопросы преподавателя и заметки о тестировании и валидации.

**Проект**: локальная система мониторинга параметров с двумя режимами сбора данных — опрос (poll) и приём (receive). Данные сохраняются в локальной SQLite БД и отображаются в браузере в реальном времени через WebSocket.

**Ключевые технологии**: `FastAPI`, `uvicorn`, `python-socketio`, `aiohttp`, `SQLite`, `Chart.js`, `Vite` (frontend build), Vanilla TypeScript/JS.

**Файловая структура — важные файлы**:
- `main.py`: backend (FastAPI, маршруты, WebSocket)
- `sql.py`: Pydantic-модели и функции работы с SQLite (CRUD)
- `schema.sql`: SQL-схема (таблицы `parameters`, `data_points`)
- `frontend/`: исходники фронтенда (Vite, TypeScript)
- `static/`: собранные фронтенд-ассеты (production, поэтому в репозитории их нет)
- `templates/`: Jinja2-шаблоны (`index.html`, `settings.html`)
- `device-stub.py`: утилита-эмулятор для тестирования poll и receive

**Краткое соответствие требованиям**:
- Собирает данные в двух режимах: `poll` (фоновые задачи опроса) и `receive` (POST /api/incoming).
- Хранит временные ряды в `SQLite` (`data/monitor.db`) в таблице `data_points`.
- Веб-интерфейс отображает графики и позволяет экспортировать CSV/PNG.
- Используется WebSocket (Socket.IO) для real-time обновлений.

**Подробная инструкция по установке и запуску**

> Я по ней запускал только фронтенд. Остальное запускал через PyCharm. Папка `.run` содержит конфигурации запуска python приложений. 

**1) Установка зависимостей (Python)**
В Powershell:
```powershell
python -m venv .venv
; .\.venv\Scripts\Activate.ps1
; pip install -r requirements.txt
```

**2) Инициализация базы данных**
Схема описана в `schema.sql`. Выполнить:
```powershell
# Создаст файл data/monitor.db и таблицы
sqlite3 data/monitor.db < schema.sql

# Проверка таблиц
sqlite3 data/monitor.db ".tables"
```

**3) Запуск в режиме разработки (frontend dev-mode)**
Проект поддерживает режим разработки фронтенда через Vite. Чтобы включить dev-mode (чтобы backend проксировал запросы к статике на Vite dev server), установите переменную окружения `DEV_MODE=true`.
В Powershell:
```powershell
$env:DEV_MODE='true'
; uvicorn main:app --host 127.0.0.1 --reload
```
При этом фронтенд нужно запускать отдельно:
```powershell
cd frontend
npm install
npm run dev
```

**4) Запуск в production-режиме (собранный фронтенд)**
Соберите фронтенд и запустите backend:
```powershell
cd frontend
npm install
npm run build
cd ..
uvicorn main:app --host 127.0.0.1
```
В папке static/assets появятся собранные js, css файлы. 
Файл static/.vite/manifest.json содержит маппинги имен файлов подключаемых в Jinja2 шаблонах на имена файлов с хешем (для http кеширования). 

```json
{
    "src/main.ts": { "file": "assets/main-DHhbZu6u.js" },
    "src/settings.ts": { "file": "assets/settings-CcIH_xrv.js" },
    "src/style.css": { "file": "assets/main-D0yDdNqp.css" }
}
```

**5) Доступы**
- Дашборд: `http://localhost:8000/`
- Настройки: `http://localhost:8000/settings`

Инструменты для тестирования
- `device-stub.py` — эмулятор устройства: шлёт POST на `/api/incoming` для receive и предоставляет API для poll. 

Запуск через `uvicorn device-stub:app --host 127.0.0.1 --port 3000 --reload`


# Демонстрация

Страница настроек параметров выглядит так:

![Настройки](docs/settings-0.png)

Добавили параметр:

![Настройки](docs/settings-receive.png)

Копируем url и указываем его в скрипте device-stub.py:

![Заглушка](docs/stub-receive.png)

Добавим параметр типа poll с json конфигурацией:

![Настройки](docs/settings-poll-form.png)

Добавили

![Настройки](docs/settings-poll.png)

Открываем Дашборд. При открытии страницы, данные для графика подгружаются через API `/api/datapoints?param_id=X&range=Y`.

![Дашборд](docs/dashboard-receive-0.png)

Затем данные стримятся через WebSocket события от backend. На графике стало больше точек:

![Дашборд](docs/dashboard-receive-1.png)

График для poll json выглядит так:

![Дашборд](docs/dashboard-poll.png)

Можно ограничить график на последние 30 секунд:

![Дашборд](docs/poll-30-sec.png)

Работает экспорт CSV и PNG:

![Экспорт](docs/poll-export-csv.png)

![Экспорт](docs/poll-export-png.png)

Удаляем параметры. Таблицы очищаются. 

![Удаление](docs/settings-param-delete-tables.png)

При создании параметра mode=poll, создается asyncio таска для поллинга.
При удалении параметра mode=poll, таска для поллинга удаляются. 
При запуске приложения читаются параметры из БД и таски создаются.
При завершении, все таски отменяются. 


# Слабые стороны проекта

Изначальные точки получаются по REST запросу к API `/api/datapoints?param_id=X&range=Y`.
Затем точки стримятся по WebSocket событиям от backend.
Кажется здесь есть "gap" между получением точек.
Rest или Websocket могут лагнуть, и на графике будет продублирована точка, или отсутствовать. 
Либо WebSocket отправит точку, которая уже была получена при начальной загрузке графика, 
либо REST не отправит точку, которую уже не отправит и WebSocket.

# Лицензии библиотек на фронте

Вроде всё ок. 

```
npx license-checker --production --summary
└─ MIT: 19
```

# Прогон bandit

device-stub.py пропускаем.
По остальным файлам, всё что мог пофиксил. 

```
bandit main.py
[main]  INFO    profile include tests: None
[main]  INFO    profile exclude tests: None
[main]  INFO    cli include tests: None
[main]  INFO    cli exclude tests: None
[main]  INFO    running on Python 3.10.11
Run started:2025-12-08 16:28:38.351618+00:00

Test results:
        No issues identified.

Code scanned:
        Total lines of code: 316
        Total lines skipped (#nosec): 0

Run metrics:
        Total issues (by severity):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
Files skipped (0):
```

```
bandit sql.py 
[main]  INFO    profile include tests: None
[main]  INFO    profile exclude tests: None
[main]  INFO    cli include tests: None
[main]  INFO    cli exclude tests: None
[main]  INFO    running on Python 3.10.11
Run started:2025-12-08 16:29:05.729656+00:00

Test results:
        No issues identified.

Code scanned:
        Total lines of code: 205
        Total lines skipped (#nosec): 0

Run metrics:
        Total issues (by severity):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
Files skipped (0):
```

```
bandit .\asset_loader.py
[main]  INFO    profile include tests: None
[main]  INFO    profile exclude tests: None
[main]  INFO    cli include tests: None
[main]  INFO    cli exclude tests: None
[main]  INFO    running on Python 3.10.11
Run started:2025-12-08 16:29:33.816508+00:00

Test results:
        No issues identified.

Code scanned:
        Total lines of code: 26
        Total lines skipped (#nosec): 0

Run metrics:
        Total issues (by severity):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
        Total issues (by confidence):
                Undefined: 0
                Low: 0
                Medium: 0
                High: 0
Files skipped (0):
```