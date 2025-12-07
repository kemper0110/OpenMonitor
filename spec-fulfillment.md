
# Objective

- Collects sensor/device data via two modes:
  - Active Polling: Periodically fetches data from external endpoints
  - Passive Reception: Accepts incoming data pushes from remote devices
- Stores timestamped data in a local SQLite database
- Visualizes real-time metrics via interactive graphs with export capabilities


# Делаю

- [x] создать эндпоинты
- [x] валидация json - библиотека pydantic
- [x] работа с настройками
  - [x] get
  - [x] create
  - [x] delete
- [x] remote push
  - [x] доделать настройки
  - [x] обработчик пушинга
  - [x] сервак заглушка push
- [x] remote pull: 
  - [x] если меняются настройки параметров и появляется polling external API, то 
  запускаем новую задачу на поллинг или удаляем задачу. 
  При запуске сервера чекаем БД и запускаем все задачи.
  - [x] сервак заглушка pull
- [ ] реагирование на события обновлений - общая функция
  - [ ] запись в БД
  - [ ] отправка события в WebSocket


## Страница /settings

Форма для настроек. 

## Страница дашборда /

chart.js для графиков.
подсос по socket.io


1 параметр = 1 график
1 параметр = несколько значений = несколько линий
дефолт 24 часа

- новые значения докидываются в конец массива
- каждую секунду срезаем начало
- можно указать диапазон - перезапрос данных - сброс массива


- обработка ползунка
- начальная подгрузка и отображение
- обработка прилетающих данных



# Чего мне не хватает?

- [ ] json-mode
- [x] экспорт

- [x] websocket переподключение exponential backoff
- [x] валидация request type
- [ ] *(Copied via button with toast notification on success)*
- [x] json_mode csv export!: timestamp,temp,humidity
- [x] export csv /api/export?param_id=1&start=2024-05-20T00:00:00&end=2024-05-20T23:59:59
- [x] валидация url
- [x] валидация json
- [x] rate limit 10 rps per ip to /api/incoming (token bucket algorithm)
- bandit statis analysis


TESTING PROTOCOL
6.1. Test Cases
ID   | Scenario                          | Expected Result
-----|-----------------------------------|-------------------------------
TC01 | Add poll parameter with JSON      | New row in parameters table
TC02 | Poll external API (mock)          | Data stored in data_points
TC03 | Push data to receive endpoint     | WebSocket update on dashboard
TC04 | Export 24h CSV for parameter      | Valid CSV with correct rows
TC05 | Delete parameter                  | Cascade-delete related data



http://127.0.0.1:8000/api/export?param_id=12&start=2025-12-07T00:00:00&end=2025-12-07T23:59:59


# План тестирования

**Добавить poll параметр с JSON**

Поллинг на даче	
poll	
GET	
http://127.0.0.1:3000/temperature/json	
home-temperature
Домашняя температура
outside-temperature
Температура на улице

**Добавить receive параметр**

Температура
Добавить его в device-stub.py
uvicorn device-stub:app --host 127.0.0.1 --port 3000 --reload

**Показ графиков**

**Экспорт CSV и PNG**

**Показ логов**

**Удаление параметров**
Бд очищается.
Фоновая таска удаляется. 
