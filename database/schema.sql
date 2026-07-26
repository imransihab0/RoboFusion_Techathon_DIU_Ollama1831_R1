-- RoboFusion 1.0 — SCS-RG  (Team Ollama1831)
-- Canonical relational schema (Section D / Test Case 17).
-- This mirrors the SQLAlchemy models in backend/app/models.py. The backend
-- auto-creates these tables on startup; this file is the human-readable schema
-- deliverable and the source for the ER diagram (Test Case 29).
--
-- Design intent (TC17): one table per responsibility, explicit PK/FK, and
-- ON DELETE RESTRICT so a Zone with incidents cannot be silently deleted (TC18b).

PRAGMA foreign_keys = ON;

-- What areas exist + their live (derived) state -------------------------------
CREATE TABLE IF NOT EXISTS zones (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_key       TEXT    NOT NULL UNIQUE,          -- machine key, e.g. 'iot_lab'
    name           TEXT    NOT NULL,                 -- 'IoT Lab'
    hazard_profile TEXT    NOT NULL DEFAULT '',
    api_key        TEXT    NOT NULL,                 -- per-zone auth (TC10a)
    state          TEXT    NOT NULL DEFAULT 'SAFE',  -- SAFE/WARNING/CRITICAL/OFFLINE
    risk_score     REAL    NOT NULL DEFAULT 0,
    occupied       INTEGER NOT NULL DEFAULT 0,
    last_seen      TEXT,
    critical_since TEXT
);

-- Which physical sensors belong to each zone ----------------------------------
CREATE TABLE IF NOT EXISTS sensors (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id  INTEGER NOT NULL REFERENCES zones(id) ON DELETE RESTRICT,
    kind     TEXT    NOT NULL,                       -- fire/gas/water/pir
    model    TEXT    NOT NULL DEFAULT '',
    online   INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_sensors_zone ON sensors(zone_id);

-- Append-only raw sensor history ----------------------------------------------
CREATE TABLE IF NOT EXISTS readings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id    INTEGER NOT NULL REFERENCES zones(id) ON DELETE RESTRICT,
    seq        INTEGER NOT NULL,                     -- node sequence number
    ts         TEXT    NOT NULL,
    fire_raw   INTEGER NOT NULL DEFAULT 0,           -- debounced flame 0/1
    gas_raw    INTEGER NOT NULL DEFAULT 0,           -- ADC 0..4095
    water_raw  INTEGER NOT NULL DEFAULT 0,           -- ADC 0..4095
    motion_raw INTEGER NOT NULL DEFAULT 0,           -- PIR 0/1
    risk_score REAL    NOT NULL DEFAULT 0,           -- computed server-side
    state      TEXT    NOT NULL DEFAULT 'SAFE',
    UNIQUE (zone_id, seq)                            -- hard dedup guard (TC6d)
);
CREATE INDEX IF NOT EXISTS ix_readings_zone ON readings(zone_id);
CREATE INDEX IF NOT EXISTS ix_readings_ts   ON readings(ts);

-- Derived "something happened" records ----------------------------------------
CREATE TABLE IF NOT EXISTS incidents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    zone_id         INTEGER NOT NULL REFERENCES zones(id) ON DELETE RESTRICT,
    hazard_types    TEXT    NOT NULL DEFAULT '',     -- 'fire,gas'
    status          TEXT    NOT NULL DEFAULT 'OPEN', -- OPEN/ACKNOWLEDGED/RESOLVED
    peak_score      REAL    NOT NULL DEFAULT 0,
    peak_state      TEXT    NOT NULL DEFAULT 'CRITICAL',
    source          TEXT    NOT NULL DEFAULT 'sensor',   -- sensor/manual_override/nl_report
    created_at      TEXT    NOT NULL,
    acknowledged_at TEXT,
    acknowledged_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    resolved_at     TEXT
);
-- Single biggest win for "all CRITICAL incidents in the last 24h" (TC19).
CREATE INDEX IF NOT EXISTS ix_incidents_status_created ON incidents(status, created_at);
CREATE INDEX IF NOT EXISTS ix_incidents_zone ON incidents(zone_id);

-- One row per state transition => a full timeline (TC14b/TC22) -----------------
CREATE TABLE IF NOT EXISTS incident_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    event_type  TEXT    NOT NULL,   -- TRIGGERED/ESCALATED/DEESCALATED/ACKNOWLEDGED/RECOVERED/OVERRIDE
    state       TEXT    NOT NULL DEFAULT '',
    risk_score  REAL    NOT NULL DEFAULT 0,
    note        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_events_incident ON incident_events(incident_id);

-- Exactly one acknowledgment per incident (first-write-wins, TC7b) -------------
CREATE TABLE IF NOT EXISTS acknowledgments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    incident_id INTEGER NOT NULL UNIQUE REFERENCES incidents(id) ON DELETE CASCADE,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at  TEXT    NOT NULL
);

-- Dashboard users + role for RBAC (TC13) --------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'staff',   -- staff/admin
    created_at    TEXT    NOT NULL
);
