import asyncio
import json
import random
from contextlib import asynccontextmanager

import aiohttp
from fastapi import FastAPI

_pushing_active = True


async def http_push_raw_routine(url: str):
    print(f"Pushing {url}")
    """Фоновая задача для периодического опроса HTTP-эндпоинта."""
    async with aiohttp.ClientSession() as session:
        while _pushing_active:
            try:
                async with session.post(url=url, data=str(get_temperature())) as response:
                    data = await response.text()
                    print("Polled data:", data)
            except Exception as e:
                print(f"Pushing error: {e}")
            await asyncio.sleep(3)


async def http_push_json_routine(url: str):
    print(f"Pushing {url}")
    """Фоновая задача для периодического опроса HTTP-эндпоинта."""
    async with aiohttp.ClientSession() as session:
        while _pushing_active:
            try:
                async with session.post(url=url, data=json.dumps(get_temperature_json(), ensure_ascii=False, indent=2)) as response:
                    data = await response.text()
                    print("Polled data:", data)
            except Exception as e:
                print(f"Pushing error: {e}")
            await asyncio.sleep(3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Менеджер жизненного цикла приложения."""
    global _pushing_active
    _pushing_active = True
    _pushing_tasks = [
        asyncio.create_task(http_push_raw_routine(
            "http://127.0.0.1:8000/api/incoming?param_id=1"
        )),
        # asyncio.create_task(http_push_raw_routine("http://127.0.0.1:8000/api/incoming?param_id=12")),
        # asyncio.create_task(http_push_json_routine("http://127.0.0.1:8000/api/incoming?param_id=15"))
    ]
    yield
    # Завершение фоновой задачи при остановке приложения
    _pushing_active = False
    for task in _pushing_tasks:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(lifespan=lifespan)


def get_temperature(offset: int = 0):
    temperature = 23.1 + 10.0 * random.random() + offset
    return round(temperature, 3)


def get_temperature_json():
    return {
        "home-temperature": get_temperature(),
        "outside-temperature": get_temperature(-10),
    }


@app.get("/temperature/json")
def pull_temperature():
    return get_temperature_json()


@app.get("/temperature/raw")
def pull_temperature():
    return get_temperature()
