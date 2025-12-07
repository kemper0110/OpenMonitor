
# План демонстрации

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
