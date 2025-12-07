import json
import sqlite3
from datetime import datetime
from typing import Optional, List, Dict, Union
from pydantic import BaseModel, computed_field, field_validator
from urllib.parse import urlparse, urlunparse

DB_PATH = "data/monitor.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    # Ensure foreign key constraints are enforced for this connection
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


class DataPoint(BaseModel):
    id: Optional[int] = None
    param_id: int
    timestamp: Optional[datetime] = None
    raw_value: str
    parsed_key: Optional[str] = None

    @field_validator('raw_value', mode='before')
    @classmethod
    def convert_raw_value_to_str(cls, v):
        if v is None:
            return ""
        return str(v)


def insert_data_points(dps: List[DataPoint]):
    conn = get_conn()
    cursor = conn.cursor()
    try:
        returning: List[DataPoint] = []
        for dp in dps:
            cursor.execute("""
                        INSERT INTO data_points (param_id, raw_value, parsed_key)
                        VALUES (?, ?, ?) returning id, param_id, timestamp, raw_value, parsed_key
                    """, (dp.param_id, dp.raw_value, dp.parsed_key))
            row = cursor.fetchone()
            returning.append(DataPoint(id=row[0], param_id=row[1], timestamp=row[2], raw_value=row[3], parsed_key=row[4]))
        conn.commit()
    except:
        conn.rollback()
        raise
    finally:
        conn.close()
    return returning


def insert_data_point(dp: DataPoint) -> int:
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO data_points (param_id, raw_value, parsed_key)
            VALUES (?, ?, ?)
        """, (dp.param_id, dp.raw_value, dp.parsed_key))
        dp_id = cursor.lastrowid
        conn.commit()
    except:
        conn.rollback()
        raise
    finally:
        conn.close()
    return dp_id


class Parameter(BaseModel):
    id: Optional[int] = None
    name: str
    mode: str
    request_type: Optional[str] = None
    endpoint: Optional[str] = None
    interval_ms: Optional[int] = None
    json_config: Optional[Dict[str, str]] = None
    created_at: Optional[datetime] = None

    @field_validator('request_type', mode='before')
    @classmethod
    def validate_request_type(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            v = v.strip().upper()
        else:
            raise ValueError('request_type must be a string')
        if v == "":
            return None
        if v not in ("GET", "POST"):
            raise ValueError("request_type must be either 'GET' or 'POST'")
        return v

    @field_validator('endpoint', mode='before')
    @classmethod
    def validate_endpoint(cls, v):
        if v is None:
            return None
        if isinstance(v, str):
            v = v.strip()
        else:
            raise ValueError('endpoint must be a string')
        if v == "":
            return None
        parsed = urlparse(v)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Invalid endpoint URL: must include http/https scheme and host")
        # Normalize URL (remove fragment)
        normalized = urlunparse(parsed._replace(fragment=""))
        return normalized

    @computed_field
    @property
    def json_config_str(self) -> Optional[str]:
        if self.json_config is None:
            return None
        return json.dumps(self.json_config, ensure_ascii=False, indent=2)


def insert_parameter(param: Parameter) -> Parameter:
    conn = get_conn()
    cursor = conn.cursor()
    try:
        cursor.execute("""
            INSERT INTO parameters (name, mode, request_type, endpoint, interval_ms, json_config)
            VALUES (?, ?, ?, ?, ?, ?) returning id, name, mode, request_type, endpoint, interval_ms, json_config, created_at
        """, (param.name, param.mode, param.request_type, param.endpoint, param.interval_ms, param.json_config_str))
        row = cursor.fetchone()
        conn.commit()
        return Parameter(
            id=row[0],
            name=row[1],
            mode=row[2],
            request_type=row[3],
            endpoint=row[4],
            interval_ms=row[5],
            json_config=json.loads(row[6]) if row[6] is not None else None,
            created_at=row[7]  # строка или None — Pydantic преобразует в datetime
        )
    except:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_parameters() -> List[Parameter]:
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, mode, request_type, endpoint, interval_ms, json_config, created_at FROM parameters")
    rows = cursor.fetchall()
    conn.close()
    return [
        Parameter(
            id=row[0],
            name=row[1],
            mode=row[2],
            request_type=row[3],
            endpoint=row[4],
            interval_ms=row[5],
            json_config=json.loads(row[6]) if row[6] is not None else None,
            created_at=row[7]  # строка или None — Pydantic преобразует в datetime
        )
        for row in rows
    ]


def delete_parameter_by_id(param_id: int):
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM parameters WHERE id = ?", (param_id,))
    conn.commit()
    conn.close()


def get_parameter_by_id(param_id: int) -> Optional[Parameter]:
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, mode, request_type, endpoint, interval_ms, json_config, created_at FROM parameters WHERE id = ?",
                   (param_id,))
    row = cursor.fetchone()
    conn.close()
    if not row: return None
    return Parameter(
        id=row[0],
        name=row[1],
        mode=row[2],
        request_type=row[3],
        endpoint=row[4],
        interval_ms=row[5],
        json_config=json.loads(row[6]) if row[6] is not None else None,
        created_at=row[7]  # строка или None — Pydantic преобразует в datetime
    )

def get_data_points(param_id: Union[str, None] = None, range: Union[int, None] = None) -> List[DataPoint]:
    conn = get_conn()
    cursor = conn.cursor()
    if param_id is None and range is None:
        cursor.execute("""
            SELECT id, param_id, timestamp, raw_value, parsed_key FROM data_points ORDER BY timestamp
        """)
    elif param_id is not None and range is not None:
        # "(CURRENT_TIMESTAMP - ?)" - это нижняя граница диапазона
        cursor.execute("""
            SELECT id, param_id, timestamp, raw_value, parsed_key FROM data_points WHERE param_id = ? and timestamp >= datetime('now', ?) ORDER BY timestamp
        """, (param_id, f'-{range} seconds'))
    elif param_id is not None:
        cursor.execute("""
            SELECT id, param_id, timestamp, raw_value, parsed_key FROM data_points WHERE param_id = ? ORDER BY timestamp
        """, (param_id,))
    elif range is not None:
        cursor.execute("""
            SELECT id, param_id, timestamp, raw_value, parsed_key FROM data_points WHERE timestamp >= datetime('now', ?) ORDER BY timestamp
        """, (f'-{range} seconds',))
    rows = cursor.fetchall()
    conn.close()
    return [DataPoint(id=row[0], param_id=row[1], timestamp=row[2], raw_value=row[3], parsed_key=row[4]) for row in rows]

def get_data_points_by_range(param_id: int, start: str, end: str) -> List[dict]:
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT timestamp, raw_value, parsed_key FROM data_points WHERE param_id = ? AND timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
        (param_id, start, end)
    )
    rows = cursor.fetchall()
    conn.close()
    return [
        {"timestamp": row[0], "raw_value": row[1], "parsed_key": row[2]} for row in rows
    ]
