# OpenMonitor Implementation Plan

## Overview
Step-by-step implementation following spec requirements. Each step builds on previous and is independently testable.

---

## Step 1: Database & Core Models ✓ COMPLETE
**Goal**: Ensure database schema and Pydantic models are correct and functional.

### Current Status
- ✓ `schema.sql` defines `parameters` and `data_points` tables
- ✓ `sql.py` has `Parameter` and `DataPoint` Pydantic models
- ✓ CRUD functions exist: `insert_parameter`, `get_parameters`, `delete_parameter_by_id`, `get_parameter_by_id`

### Validation Checklist
- [ ] Run: `sqlite3 data/monitor.db < schema.sql`
- [ ] Verify tables exist: `sqlite3 data/monitor.db ".tables"`
- [ ] Test in Python shell:
  ```python
  from sql import Parameter, insert_parameter, get_parameters
  p = Parameter(name="test", mode="receive", json_config={"key": "val"})
  insert_parameter(p)
  params = get_parameters()
  assert len(params) == 1
  ```

### Known Issues
- None identified. Schema is clean.

---

## Step 2: Settings Creation (POST /api/parameters) ⚠️ IN PROGRESS
**Goal**: Allow users to create new parameters via settings form.

### Current Status
- ✓ Backend endpoint exists at `/api/parameters` POST
- ✓ Accepts form data with validation
- ✓ Transforms `json_keys[]` + `json_labels[]` → `json_config` object (frontend-side)
- ✓ Returns `{"created_url": "..."}` for receive mode
- ✗ Frontend form incomplete or broken

### Required Fixes
1. **Frontend form (`templates/settings.html`)**:
   - Verify `create-parameter-form` ID exists
   - Verify form fields match backend expectations:
     - `name` (text)
     - `mode` (radio: "poll" or "receive")
     - Poll mode fields (hidden until "poll" selected):
       - `request_type` (dropdown: GET/POST)
       - `endpoint` (URL)
       - `interval_ms` (number)
     - JSON fields (hidden until checkbox enabled):
       - `json_keys[]` (dynamic list)
       - `json_labels[]` (dynamic list)

2. **Frontend JS (`frontend/src/settings.ts`)**:
   - ✓ `submitCreateParameterForm()` already transforms form data
   - ✓ Handles JSON config serialization
   - ✓ Exports to window scope for HTML onclick
   - Verify: reload page after successful creation

3. **Backend endpoint**:
   - ✓ Validates form data
   - ✓ Parses json_config from JSON string
   - ✓ Inserts parameter into DB
   - ✓ Returns success response

### Testing Commands
```bash
# Start server
python main.py

# Manual test (via curl)
curl -X POST http://localhost:8000/api/parameters \
  -F "name=Temp Sensor" \
  -F "mode=receive" \
  -F "json_config={\"temp\":\"Temperature (C)\"}"

# Expected: {"created_url": "http://localhost:8000/api/incoming?param_id=1"}

# Verify in database
sqlite3 data/monitor.db "SELECT * FROM parameters;"
```

### Blocked By
- Verify form HTML structure exists in `templates/settings.html`

---

## Step 3: Settings List View (GET /settings) ✓ COMPLETE
**Goal**: Display created parameters in a table on the settings page.

### Current Status
- ✓ Backend endpoint renders parameters from DB
- ✓ Transforms receive-mode parameters to show auto-generated URL
- ✓ Template displays all parameters in table
- ✓ Shows name, mode, endpoint, json_config, actions

### Validation Checklist
- [ ] Visit `http://localhost:8000/settings`
- [ ] Verify table appears
- [ ] Verify previously created parameter appears in table
- [ ] Verify receive-mode parameters show `/api/incoming?param_id=X` URL
- [ ] Verify poll-mode parameters show actual endpoint URL

### Known Issues
- None identified. View is functional.

---

## Step 4: Settings Delete (DELETE /api/parameters/{id}) ✓ COMPLETE
**Goal**: Allow users to delete parameters with cascade cleanup.

### Current Status
- ✓ Backend endpoint `DELETE /api/parameters/{id}` exists
- ✓ Calls `delete_parameter_by_id()` which cascades to data_points
- ✓ Returns 204 No Content
- ✓ Frontend JS `deleteParam()` removes table row on success
- ✓ Exports to window scope for HTML onclick

### Validation Checklist
- [ ] From settings page, click delete button for a parameter
- [ ] Verify row disappears from table
- [ ] Verify in DB: `sqlite3 data/monitor.db "SELECT COUNT(*) FROM parameters;"`
- [ ] Verify cascade: Create parameter → add data → delete parameter
  - Verify data_points row is also deleted:
    ```sql
    SELECT COUNT(*) FROM data_points WHERE param_id = ?
    ```
    Should return 0.

### Known Issues
- None identified. Delete is functional.

---

## Next Steps (Post-CRUD)

### Step 5: Settings Form Validation (Part of Step 2)
- URL regex validation for `endpoint` field
- Interval range validation: 1000ms ≤ interval_ms ≤ 86400000ms
- Parameter name max 50 chars (DB constraint already enforced)
- Min 1 JSON key/label pair when JSON enabled

### Step 6: Data Reception (POST /api/incoming)
- Receive data payloads from devices
- Validate against parameter's json_config
- Insert into data_points table
- Emit via Socket.IO to connected clients

### Step 7: Data Polling (Background Task)
- Create polling task for each "poll" mode parameter
- Use interval_ms to schedule
- Fetch from endpoint with request_type (GET/POST)
- Parse JSON if configured
- Insert into data_points

### Step 8: Dashboard Display (GET /)
- Real-time chart via Chart.js
- Socket.IO connection for live updates
- Time range selector
- Export PNG / Export CSV buttons

### Step 9: Data Export (GET /api/export)
- CSV export from data_points
- Support param_id, start, end filters
- Frontend client-side CSV generation (no server roundtrip per spec)

---

## Testing Strategy

### Per-Step Validation
1. **Unit tests** (optional for now):
   - SQL CRUD operations
   - Form validation logic
   
2. **Integration tests** (use `test_main.http`):
   - POST /api/parameters → verify DB insert
   - GET /settings → verify parameters appear
   - DELETE /api/parameters/{id} → verify DB delete + cascade
   - POST /api/incoming → verify data_points insert

3. **Manual UI testing**:
   - Navigate to /settings
   - Fill form, submit, verify table update
   - Click delete, verify removal

### Test Data
```bash
# Pre-populate test parameters
sqlite3 data/monitor.db << EOF
INSERT INTO parameters (name, mode, json_config) VALUES ('Temp', 'receive', '{"temp":"Celsius"}');
INSERT INTO parameters (name, mode, endpoint, interval_ms) VALUES ('Weather', 'poll', 'https://api.example.com/weather', 5000);
EOF
```

---

## Current Code Status

### ✓ Complete
- `sql.py` - All CRUD functions
- `schema.sql` - Database schema
- `main.py` - `/api/parameters` POST, DELETE
- `main.py` - `/settings` GET (list view)
- `settings.ts` - Form submission with JSON transform
- `settings.html` - Parameter table

### ⚠️ Needs Verification
- Frontend form fields match backend expectations
- All form validation rules enforced

### ⚠️ TODO (Next Phase)
- Polling background tasks
- Data reception and validation
- Socket.IO real-time updates
- Dashboard charts
- Data export

---

## Git Workflow
```bash
# After each step:
git add -A
git commit -m "Step N: [description]"

# Example:
git commit -m "Step 2: Settings creation form with JSON config"
```

