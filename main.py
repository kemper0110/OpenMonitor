import json
import time
from typing import Dict, Optional
from typing import Union, List
from urllib.parse import urlencode
from dataclasses import dataclass

from fastapi import FastAPI, Request
from fastapi.datastructures import URL
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import socketio
from jinja2 import Environment
from pydantic import BaseModel, create_model, ValidationError, field_validator
from datetime import datetime
from fastapi.responses import StreamingResponse
import io
import csv
from starlette.responses import RedirectResponse, Response

from asset_loader import get_asset_path
import asyncio
import aiohttp
from contextlib import asynccontextmanager

from sql import (
    get_parameters,
    Parameter,
    insert_parameter,
    delete_parameter_by_id,
    get_parameter_by_id,
    insert_data_point,
    DataPoint,
    insert_data_points,
    get_data_points,
    get_data_points_by_range,
)


@dataclass
class PollingTask:
    """Represents a polling task with its metadata."""
    id: int
    task: asyncio.Task


# Token bucket rate limiter (per-IP)
# Limits to 10 requests per second with burst capacity 10
@dataclass
class TokenBucket:
    tokens: float
    capacity: float
    refill_rate: float
    last_refill: float


# Globals for rate limiting
_rate_buckets: Dict[str, TokenBucket] = {}
_rate_lock = asyncio.Lock()
_RATE_RPS = 10.0
_RATE_CAPACITY = 10.0


async def allow_request_from_ip(ip: str) -> Optional[float]:
    """Return None if request allowed. If not allowed, return retry-after seconds."""
    now = time.time()
    async with _rate_lock:
        bucket = _rate_buckets.get(ip)
        if bucket is None:
            bucket = TokenBucket(tokens=_RATE_CAPACITY - 1.0, capacity=_RATE_CAPACITY, refill_rate=_RATE_RPS, last_refill=now)
            _rate_buckets[ip] = bucket
            return None

        # refill tokens
        elapsed = now - bucket.last_refill
        if elapsed > 0:
            refill = elapsed * bucket.refill_rate
            bucket.tokens = min(bucket.capacity, bucket.tokens + refill)
            bucket.last_refill = now

        if bucket.tokens >= 1.0:
            bucket.tokens -= 1.0
            return None

        # calculate retry-after in seconds
        needed = 1.0 - bucket.tokens
        retry_after = needed / bucket.refill_rate if bucket.refill_rate > 0 else 1.0
        return retry_after


# Глобальный флаг для graceful shutdown
_polling_tasks: List[PollingTask] = []
_pushing_active = True


async def start_polling_task(param: Parameter):
    """Фоновая задача для периодического опроса HTTP-эндпоинта."""
    async with aiohttp.ClientSession() as session:
        while _pushing_active:
            try:
                method = (param.request_type or "GET").upper()
                async with session.request(method, param.endpoint) as response:
                    payload = await response.text()
                    await handle_payload(param, payload)
                    print(f"From param_id={param.id} polled payload: {payload}")
            except Exception as e:
                print(f"From param_id={param.id} polling error: {e}")
            await asyncio.sleep(param.interval_ms / 1000)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Менеджер жизненного цикла приложения."""
    global _polling_tasks, _pushing_active
    _polling_active = True
    params = get_parameters()
    for param in params:
        if param.mode == "poll":
            task = asyncio.create_task(start_polling_task(param))
            _polling_tasks.append(PollingTask(id=param.id, task=task))
    yield
    # Завершение фоновой задачи при остановке приложения
    _polling_active = False
    for polling_task in _polling_tasks:
        if polling_task.task:
            polling_task.task.cancel()
            try:
                await polling_task.task
            except asyncio.CancelledError:
                pass


fastapi = FastAPI(lifespan=lifespan)
templates = Jinja2Templates(directory="templates", env=Environment(auto_reload=True))
fastapi.mount("/static", StaticFiles(directory="static"), name="static")

sio = socketio.AsyncServer(async_mode='asgi')
app = socketio.ASGIApp(sio, fastapi, socketio_path='/ws/data')


@fastapi.get("/")
def dashboard(request: Request):
    params = get_parameters()

    return templates.TemplateResponse(
        "index.html",
        {
            "parameters_json": json.dumps([p.model_dump() for p in params], indent=2, default=str, ensure_ascii=False, sort_keys=False),
            "parameters": params,
            "request": request,
            "tw_css": get_asset_path("src/style.css"),
            "main_js": get_asset_path("src/main.ts"),
        }
    )


@fastapi.get("/settings")
def settings(request: Request):
    params = get_parameters()

    params_objs = [
        {
            **p.model_dump(),
            "endpoint": str(build_incoming_url(request.base_url, str(p.id))) if p.mode == "receive" else p.endpoint
        }
        for p in params
    ]
    
    return templates.TemplateResponse(
        "settings.html",
        {
            "parameters": params_objs,
            "request": request,
            "tw_css": get_asset_path("src/style.css"),
            "settings_js": get_asset_path("src/settings.ts"),
        }
    )


def build_incoming_url(base_url: URL, param_id: str) -> URL:
    return base_url.replace(path="/api/incoming", query=urlencode({"param_id": param_id}))


@fastapi.post("/api/parameters")
async def create_parameter(request: Request):
    form_data = await request.form(max_files=0, max_fields=10)
    data_dict = dict(form_data)

    if 'json_config' in data_dict and data_dict['json_config']:
        try:
            data_dict['json_config'] = json.loads(data_dict['json_config'])
        except json.JSONDecodeError:
            return Response(status_code=400, content="Invalid json_config format")
    else:
        data_dict['json_config'] = None

    param = Parameter.model_validate(data_dict)
    param = insert_parameter(param)
    if param.mode == "poll":
        task = asyncio.create_task(start_polling_task(param))
        _polling_tasks.append(PollingTask(id=param.id, task=task))
    return Response(status_code=201)


@fastapi.delete("/api/parameters/{id}")
async def delete_parameter(id: int):
    delete_parameter_by_id(id)

    global _polling_tasks
    polling_task = next((t for t in _polling_tasks if t.id == id), None)
    if polling_task:
        if not polling_task.task.done():
            polling_task.task.cancel()
        _polling_tasks.remove(polling_task)

    return Response(status_code=204)


class DataPointsQueryParams(BaseModel):
    param_id: int
    start: datetime
    end: datetime
    @field_validator('end')
    @classmethod
    def validate_range(cls, v, info):
        start = info.data.get('start')
        if start and v < start:
            raise ValueError('end must be greater than or equal to start')
        return v

@fastapi.get("/api/export")
async def export_data(request: Request):
    # Validate and parse query params into proper types
    try:
        params = DataPointsQueryParams.model_validate({
            "param_id": request.query_params.get("param_id"),
            "start": request.query_params.get("start"),
            "end": request.query_params.get("end"),
        })
    except ValidationError as e:
        return Response(status_code=400, content=f"Invalid query params: {e}")

    param = get_parameter_by_id(params.param_id)
    if not param:
        return Response(status_code=404, content="Parameter not found")

    # Получаем ключи для CSV
    if param.json_config:
        keys = list(param.json_config.keys())
    else:
        keys = ["value"]

    def _dt_to_sqlite(dt: datetime) -> str:
        return dt.replace(tzinfo=None).strftime('%Y-%m-%d %H:%M:%S')

    start_str = _dt_to_sqlite(params.start)
    end_str = _dt_to_sqlite(params.end)

    # Получаем строки из БД (каждая строка — одна метрика для timestamp)
    rows = get_data_points_by_range(params.param_id, start_str, end_str)

    # Сгруппируем по timestamp и свернём метрики в колонки по ключам
    records: Dict[str, Dict[str, str]] = {}
    for r in rows:
        ts = r.get('timestamp')
        key = r.get('parsed_key') if r.get('parsed_key') is not None else 'value'
        val = r.get('raw_value')
        if ts not in records:
            records[ts] = {}
        records[ts][key] = val

    # Сортируем временные метки в порядке возрастания
    sorted_timestamps = sorted(records.keys())

    # Формируем CSV
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["timestamp"] + keys)
    for ts in sorted_timestamps:
        row_map = records[ts]
        row = [ts] + [row_map.get(k, "") for k in keys]
        writer.writerow(row)

    output.seek(0)
    return StreamingResponse(output, media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=export_param_{params.param_id}.csv"})

class GetDatapointsQueryParams(BaseModel):
    param_id: Union[str, None] = None
    range: Union[int, None] = None

@fastapi.get("/api/datapoints")
def get_datapoints(request: Request):
    query = GetDatapointsQueryParams.model_validate({
        'param_id': request.query_params.get('param_id'),
        'range': request.query_params.get('range')
    })

    datapoints = get_data_points(query.param_id, query.range)
    return datapoints


@fastapi.post("/api/incoming")
async def receive_data(request: Request):
    # Rate-limit per-client IP using token bucket
    xff = request.headers.get('x-forwarded-for') or request.headers.get('x-real-ip')
    if xff:
        client_ip = xff.split(',')[0].strip()
    else:
        client_ip = request.client.host if request.client else 'unknown'

    retry_after = await allow_request_from_ip(client_ip)
    if retry_after is not None:
        headers = {"Retry-After": str(int(retry_after) if retry_after >= 1 else "1")}
        return Response(status_code=429, content="Too Many Requests", headers=headers)

    param_id = request.query_params.get('param_id')
    if not param_id:
        return Response(status_code=400, content="Missing 'param_id' parameter")

    param = get_parameter_by_id(param_id)
    if not param:
        return Response(status_code=404, content="Parameter not found")

    content_type = request.headers.get("content-type", "").lower()

    payload: Union[dict, str]
    try:
        if "application/json" in content_type:
            payload = await request.json()
        else:
            # Предполагаем, что это текст
            body_bytes = await request.body()
            if body_bytes:
                payload = body_bytes.decode("utf-8")
            else:
                payload = None
    except (json.JSONDecodeError, UnicodeDecodeError):
        return Response(status_code=400, content="Invalid request body")

    # If this parameter expects JSON, validate against the simple schema
    try:
        if param.json_config is not None:
            # Ensure we have a dict to validate
            if isinstance(payload, str):
                try:
                    json_payload = json.loads(payload)
                except json.JSONDecodeError:
                    return Response(status_code=400, content="Invalid JSON payload for parameter")
            elif isinstance(payload, dict):
                json_payload = payload
            else:
                return Response(status_code=400, content="Expected JSON object payload")

            # Build a dynamic Pydantic model that expects the configured keys.
            # Use Optional[float] for numeric-like values (will coerce strings if possible).
            fields = {k: (Optional[float], ...) for k in param.json_config.keys()} if param.json_config else {}
            DynamicModel = create_model("IncomingPayload", **fields) if fields else None
            if DynamicModel is not None:
                try:
                    DynamicModel.model_validate(json_payload)
                except ValidationError as e:
                    return Response(status_code=400, content=f"JSON schema validation error: {e}")

            # Pass validated payload to handler
            await handle_payload(param, json_payload)
        else:
            # Non-JSON expected; pass textual payload
            await handle_payload(param, payload)
    except Exception as e:
        # Any unexpected error should result in 400 for incoming requests
        return Response(status_code=400, content=f"Invalid payload: {e}")

    return Response(status_code=200, content="OK")


async def handle_payload(param: Parameter, payload: Union[str, float, int, dict]):
    datapoints: List[DataPoint]
    if param.json_config is not None:
        # Accept either dict (already parsed) or JSON string
        if isinstance(payload, dict):
            json_payload = payload
        else:
            try:
                json_payload = json.loads(payload)
            except Exception:
                raise ValueError("Invalid JSON payload")

        # Build datapoints for keys present in payload and in the config
        datapoints = [
            DataPoint(param_id=param.id, parsed_key=key, raw_value=json_payload.get(key))
            for key in param.json_config.keys()
            if key in json_payload
        ]
    else:
        if not isinstance(payload, (str, float, int)):
            raise ValueError("Expected textual payload")
        datapoints = [DataPoint(param_id=param.id, raw_value=str(payload))]

    inserted_datapoints = insert_data_points(datapoints)
    await sio.emit('data_update', json.dumps([p.model_dump() for p in inserted_datapoints], indent=2, default=str, ensure_ascii=False, sort_keys=False))


# Обработчики Socket.IO
@sio.event
async def connect(sid, environ):
    print(f"Клиент подключён: {sid}")


@sio.event
async def disconnect(sid):
    print(f"Клиент отключён: {sid}")


@sio.event
async def message(sid, data):
    print(f"Получено сообщение от {sid}: {data}")
    await sio.emit('response', {'status': 'received', 'data': data}, room=sid)
