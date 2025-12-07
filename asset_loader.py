# backend/asset_loader.py
import json
import os
from pathlib import Path

_MANIFEST_PATH = Path(__file__).parent / "static" / ".vite" / "manifest.json"
_ASSETS = {}

# Определяем, в режиме разработки ли мы
DEV_MODE = os.getenv("DEV_MODE", "false").lower() == "true"
VITE_DEV_SERVER_URL = "http://localhost:5173"


def load_manifest():
    global _ASSETS
    if _MANIFEST_PATH.exists():
        _ASSETS = json.loads(_MANIFEST_PATH.read_text(encoding="utf-8"))
    else:
        _ASSETS = {}


def get_asset_path(entry: str) -> str:
    if DEV_MODE:
        return f"{VITE_DEV_SERVER_URL}/{entry}"
    """
    Возвращает путь к сбилженному файлу по имени entrypoint'а.
    Например: get_asset_path("main.js") → "/static/assets/main.abc123.js"
    """
    if not _ASSETS:
        load_manifest()
    asset = _ASSETS.get(entry)
    if not asset:
        raise FileNotFoundError(f"Asset {entry} not found in manifest")
    return f"/static/{asset['file']}"
