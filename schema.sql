PRAGMA foreign_keys = ON;

-- Parameters Configuration
  CREATE TABLE parameters (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL CHECK(length(name) <= 50),
      mode TEXT NOT NULL CHECK(mode IN ('poll', 'receive')),
      request_type TEXT,      -- e.g. 'GET' or 'POST' (used only for poll mode)
      endpoint TEXT,          -- NULL for receive mode
      interval_ms INTEGER,    -- NULL for receive mode
      json_config TEXT,       -- JSON: [{"key":"temp","label":"Temperature (C)"}]
      created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
  );

  -- Time-Series Data Storage
  CREATE TABLE data_points (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      param_id INTEGER NOT NULL,
      timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
      raw_value TEXT NOT NULL,  -- Original payload
      parsed_key TEXT,          -- NULL if not JSON
      FOREIGN KEY (param_id) REFERENCES parameters(id) ON DELETE CASCADE
  );
  CREATE INDEX idx_timestamp ON data_points(timestamp);