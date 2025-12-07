# OpenMonitor: AI Coding Instructions

OpenMonitor is a local parameter monitoring system with two data collection modes and a web-based dashboard. This guide helps AI agents quickly become productive in the codebase.

## Architecture Overview

### System Components

1. **Backend (FastAPI)** - `main.py`
   - Serves dashboard and settings UIs via Jinja2 templates
   - Exposes REST APIs for parameter management and data export
   - Manages WebSocket connections for real-time updates via Socket.IO
   - Manages application lifecycle including graceful shutdown of background tasks

2. **Frontend (Vite + TypeScript)** - `frontend/`
   - Built with vanilla JS/CSS/HTML + Chart.js (no React/Vue/Angular)
   - Builds via Vite into `static/` directory with manifest-based asset tracking
   - Two entry points: `src/main.ts` (dashboard), `src/settings.ts` (configuration)
   - Supports dev mode (Vite dev server on port 5173) and production (built assets)

3. **Database (SQLite)** - `data/monitor.db` via `sql.py`
   - Two core tables: `parameters` (configuration) and `data_points` (time-series)
   - Pydantic models (`Parameter`, `DataPoint`) provide validation and serialization
   - Foreign key cascade ensures clean deletion of related data

### Data Flow

```
External Device/Endpoint → /api/incoming (receive mode) or polling task
                         ↓
                  Validate via Parameter config
                         ↓
                  INSERT INTO data_points
                         ↓
                  Emit via Socket.IO → Frontend Dashboard
```

## Key Architectural Decisions

### Two Data Collection Modes
- **Receive (Push)**: Device POSTs to auto-generated URL `/api/incoming?param_id={id}`
- **Poll (Pull)**: Background task fetches data every `interval_ms` (see `http_polling_routine()`)
  - Mode distinction in `Parameter.mode` field (enum: 'poll' or 'receive')
  - Only poll mode uses `endpoint` and `interval_ms` fields

### Asset Loading Strategy
- `asset_loader.py` handles Vite manifest mapping in production and dev-mode proxying
- `DEV_MODE=true` environment variable switches between Vite dev server and built assets
- Templates use `get_asset_path("src/main.ts")` to inject correct URLs

### JSON Parsing Pattern
- When `Parameter.json_config` is set, `/api/incoming` expects JSON payload
- Config maps JSON keys to labels: `{"temp": "Temperature (C)", "humidity": "Humidity %"}`
- Without config, expects plain text/number payload
- Payload type validation in `receive_data()` enforces this contract

## Critical Developer Workflows

### Building Frontend Assets
```bash
cd frontend
npm install
npm run build  # Outputs to ../static/ with manifest.json
```
Assets build to `/static/` (Vite output), manifest at `/static/.vite/manifest.json`.

### Running Backend
```bash
python main.py  # FastAPI auto-reloads in dev mode
# or explicit: uvicorn main:socket_app --reload
```
Server runs on `http://localhost:8000` with WebSocket at `/ws/data`.

### Database Initialization
```bash
sqlite3 data/monitor.db < schema.sql
```
Creates `parameters` and `data_points` tables with enforced constraints.

### Development with Frontend Dev Server
Set `DEV_MODE=true` to proxy frontend requests to Vite dev server on port 5173:
```bash
export DEV_MODE=true
python main.py
```

## Project-Specific Patterns & Conventions

### Pydantic Models as Data Contracts
- `Parameter` and `DataPoint` define database row structure and validation rules
- Use `model_validate()` to parse form data before database insertion
- Computed fields (e.g., `json_config_str`) handle serialization

### Template Rendering with Asset Injection
- Templates (`templates/index.html`, `templates/settings.html`) accept asset paths as context
- Example: `templates.TemplateResponse("index.html", {"main_js": get_asset_path("src/main.ts"), "request": request})`
- This enables seamless switching between dev and production asset URLs

### Form Data Handling
- `await request.form()` parses multipart form submissions (see `/api/parameters` POST)
- Dynamic lists use naming convention: `json_keys[]`, `json_labels[]` → zipped into dict
- Pydantic validation catches mismatches before database insertion

### Graceful Shutdown Pattern
- Global `_polling_tasks` list tracks background asyncio tasks
- `lifespan()` context manager ensures tasks are cancelled cleanly on app shutdown
- Use `_pushing_active` flag to signal tasks to exit polling loops

### WebSocket Message Format (Socket.IO)
```json
{
  "param_id": 1,
  "timestamp": "2024-05-20T14:30:45.123Z",
  "values": [
    {"key": "temp", "value": 22.5},
    {"key": "humidity", "value": 45}
  ]
}
```

## Cross-Component Integration Points

| Component | Consumer | Contract |
|-----------|----------|----------|
| `sql.py` functions | `main.py` routes | CRUD operations on `Parameter`/`DataPoint` |
| `/api/parameters` POST | Settings UI | Form submission → redirect with created URL |
| `/api/incoming` POST | External devices | Query param `param_id` + payload (JSON or plain text) |
| Socket.IO `/ws/data` | Dashboard frontend | Real-time data updates pushed from backend |
| `get_asset_path()` | Jinja2 templates | Resolves TypeScript entry points to static file URLs |

## External Dependencies & Constraints

- **FastAPI + Uvicorn**: Web framework and ASGI server
- **Socket.IO**: Real-time bidirectional communication (replace Socket.IO client version in frontend if updating)
- **Vite**: Frontend build tool with hot module reloading
- **SQLite3**: Built-in Python module; no external DB allowed per spec
- **Tailwind CSS**: Vite plugin for styling (see `vite.config.ts`)
- **Aiohttp**: Async HTTP client for background polling tasks

## Testing & Debugging Hints

- `test_main.http`: REST client file for manual API testing
- `device-stub.py`: Likely a mock device for testing data reception
- Backend logs Socket.IO connections/disconnections to console
- Frontend logs to browser console; Socket.IO has built-in debug events
- Use `sqlite3 data/monitor.db` CLI to inspect raw data during debugging
