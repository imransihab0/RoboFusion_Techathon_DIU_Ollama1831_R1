# SCS-RG — System Documentation

**RoboFusion 1.0 · Multi-Hazard Smart Campus Safety & Response Grid**
**Team Ollama1831 · Segment SCS-RG · Round 1**

> This document is the source for the required submission PDF. It covers
> everything in Section 11 of the case: **system architecture, circuit diagram,
> API documentation, database schema, and the risk-fusion formula with its
> weights explained** (Test Cases 26–30). Mermaid diagrams render on GitHub and
> in most Markdown-to-PDF tools.

---

## 1. Overview

UFTB's technical labs (IoT Lab, Robotics Lab, Server Room, Data Science Lab,
Software Lab) each carry different hazards but are handled ad-hoc today. SCS-RG
unifies detection and response:

- Each **zone node** senses fire, gas, water/flood and occupancy.
- A **backend** validates every reading, computes a **risk score server-side**,
  drives a **three-level state machine** (SAFE / WARNING / CRITICAL), manages
  **incidents**, and **ranks** simultaneously-critical zones by response priority.
- A **command dashboard** shows the live grid, the priority queue, incident
  history and admin tools, updating in real time over WebSocket.

We implement **3 zones** (the case's recommended starter set):

| Zone | Sensors | Hazard profile |
|------|---------|----------------|
| **IoT Lab** | fire, gas, water, PIR | Soldering fire + flux fumes, high occupancy (richest zone) |
| **Server Room** | fire, gas, water, PIR | Electrical fire + AC condensate flood, low occupancy, high asset value |
| **Data Science Lab** | fire, gas, water, PIR | GPU-rack overheating fire + coolant leak, moderate occupancy |

Two different hazard profiles prove the fusion and ranking logic actually
differentiate zones rather than treating them identically.

---

## 2. System Architecture (Test Case 27)

```mermaid
flowchart LR
  subgraph EDGE["Zone Nodes (ESP32 / Wokwi) ×3"]
    S1["Sensors: flame · MQ-2 gas · water · PIR"]
    A1["Actuation: buzzer · G/Y/R LEDs · relay"]
  end

  subgraph BE["Backend (FastAPI)"]
    ING["/api/ingest\nvalidate · dedup · authenticate"]
    RF["Risk Fusion\n(server-side score)"]
    INC["Incident lifecycle\ncreate/reuse/resolve"]
    RANK["Priority Ranking"]
    WSB["WebSocket broadcast"]
    ML["ML predictor (bonus)\nadvisory only"]
  end

  subgraph DB["SQLite (WAL)"]
    T["zones · sensors · readings\nincidents · incident_events\nacknowledgments · users"]
  end

  subgraph FE["Dashboard (React)"]
    MAP["Live zone grid"]
    PQ["Priority queue"]
    TL["Incident timeline"]
    ADM["Admin: override · health"]
  end

  S1 -- "raw readings (HTTP POST + API key)" --> ING
  ING --> RF --> INC --> DB
  RF --> RANK
  INC -- "command (state + actuation)" --> A1
  INC --> WSB
  RANK --> WSB
  WSB -- "live snapshot" --> FE
  DB <--> BE
  FE -- "login · ack · override · reports (REST + JWT)" --> BE
  RF -.-> ML -.-> WSB
```

**Responsibilities**
- **Zone node:** debounce raw sensors (flame consecutive-count, gas warm-up, PIR
  hold), POST raw numbers, obey the returned command. *Never computes a score.*
- **Backend:** the only place a score/state exists; validation, dedup, fusion,
  incidents, ranking, RBAC, WS broadcast, and the advisory ML predictor.
- **Database:** durable store; the backend rebuilds live state from it on restart.
- **Frontend:** what staff look at; reads all state from the backend (single
  source of truth), so node LED, backend state and dashboard always agree.

---

## 3. Circuit Diagram (Test Case 26)

Each zone node is identical. Wokwi stand-ins are noted; on real hardware the
same GPIOs are used.

```mermaid
flowchart TB
  subgraph ESP["ESP32 DevKit-C"]
    direction TB
    G4["GPIO4  (in)"]; G34["GPIO34 (ADC)"]; G35["GPIO35 (ADC)"]; G5["GPIO5 (in)"]
    G25["GPIO25 (out)"]; G26["GPIO26 (out)"]; G27["GPIO27 (out)"]; G14["GPIO14 (out)"]; G32["GPIO32 (out)"]
    P3["3V3"]; P5V["5V"]; GND["GND"]
  end
  FL["Flame sensor DO\n(Wokwi: slide switch)"] --> G4
  GAS["MQ-2 gas AO\n(Wokwi: potentiometer)"] --> G34
  WAT["Water-level AO\n(Wokwi: potentiometer)"] --> G35
  PIR["PIR OUT\n(HC-SR501)"] --> G5
  G25 --> BZ["Buzzer"]
  G26 --> LG["Green LED (220Ω)"]
  G27 --> LY["Yellow LED (220Ω)"]
  G14 --> LR["Red LED (220Ω)"]
  G32 --> RLY["Relay module IN\n(simulated power cutoff)"]
  P3 --> FL & GAS & WAT
  P5V --> PIR & RLY
```

**Pin map**

| Signal | GPIO | Direction | Part (Wokwi stand-in) |
|--------|------|-----------|-----------------------|
| Flame / fire (digital) | 4 | input | slide switch |
| Gas MQ-2 (analog) | 34 | ADC in | potentiometer |
| Water level (analog) | 35 | ADC in | potentiometer |
| PIR motion | 5 | input | PIR sensor |
| Buzzer | 25 | output | buzzer |
| Green / Yellow / Red LED | 26 / 27 / 14 | output | LEDs + 220 Ω |
| Relay (power cutoff) | 32 | output | relay module |

The exact wiring is machine-readable in `firmware/zone_node/diagram.json` (open
it directly in Wokwi). ADC is 12-bit (0–4095), matching the backend's
normalization ranges.

---

## 4. Data Flow, step by step

1. Node samples sensors every ~150 ms; sends a batched reading every ~800 ms.
2. Node POSTs **raw** values to `/api/ingest` with its `X-API-Key` and a
   monotonic `seq`.
3. Backend **authenticates** the zone, **validates** ranges (rejects impossible
   values), and **de-duplicates** by `(zone, seq)`.
4. Backend computes the **risk score** (§5) and the **state**.
5. State/score are **persisted**; if the state changed it is **broadcast** to all
   dashboards.
6. If CRITICAL, the backend creates/updates an **incident** and returns an
   **actuation command** (buzzer + red LED + relay) in the *same* HTTP response.
7. When several zones are CRITICAL, the **priority ranking** re-orders them.
8. Staff **acknowledge** from the dashboard (first-write-wins).
9. When the score drops back below threshold, the backend logs the **recovery**
   and the zone returns to idle.

---

## 5. Risk Fusion Formula & Justification (Test Case 30)

```
risk_score(zone) =
      W_FIRE  · fire_signal        # 0 or 1 (debounced flame)
    + W_GAS   · gas_level_norm     # 0.0 .. 1.0
    + W_WATER · water_level_norm   # 0.0 .. 1.0
    + W_OCC   · occupancy_factor   # 0.0 .. 1.0

W_FIRE = 40,  W_GAS = 25,  W_WATER = 20,  W_OCC = 15      (Σ = 100 → score 0..100)

Classification:   SAFE < 30   ≤   WARNING < 65   ≤   CRITICAL
```

**Normalization** (backend, not raw ADC):
- `gas_level_norm = clamp((gas_adc − 300) / (3500 − 300), 0, 1)` — clean-air
  baseline subtracted, dangerous ceiling from the MQ-2's usable range.
- `water_level_norm = clamp((water_adc − 80) / (3000 − 80), 0, 1)` — dry floor to
  fully-submerged ceiling.
- `occupancy_factor = 1.0 if motion else 0.0`.

**Why these weights**
- **Fire = 40 (highest).** In a lab full of electronics, fire escalates fastest
  and does the most damage. A confirmed flame alone (40) reaches WARNING, and any
  second hazard tips the zone to CRITICAL — which is the behaviour we want.
- **Gas = 25.** Soldering fumes / battery off-gassing frequently precede or
  accompany fire; a full gas reading (25) plus flame (40) = 65 → CRITICAL.
- **Water = 20.** Flood matters most in the Server Room (asset value) but is
  slower-moving than gas, so it sits just below it.
- **Occupancy = 15 (lowest on its own).** An empty hazardous zone is still
  dangerous to responders and equipment, so occupancy shouldn't dominate a single
  zone's score — **but it is the key tie-breaker when ranking between zones** (§6).

**Worked examples**

| Scenario | fire | gas_norm | water_norm | occ | score | state |
|----------|------|----------|-----------|-----|-------|-------|
| Idle | 0 | 0 | 0 | 0 | 0 | SAFE |
| Occupied, clean | 0 | 0 | 0 | 1 | 15 | SAFE |
| Flame only | 1 | 0 | 0 | 0 | 40 | WARNING |
| Flame + heavy gas, occupied (IoT Lab fire) | 1 | 0.84 | 0 | 1 | 76.1 | CRITICAL |
| Electrical fire + smoke + flood, empty (Server Room) | 1 | 0.41 | 0.97 | 0 | 69.5 | CRITICAL |

*(These are the exact numbers the running system produces — see
`backend/tests/smoke_test.py`.)*

---

## 6. Priority Ranking

When multiple zones are CRITICAL, they are ordered by:

1. **risk score** (higher first),
2. **occupancy** (occupied zones endanger people → go first),
3. **time in CRITICAL** (older = dangerous longer → go first).

The order is deterministic and each entry carries a plain-English reason
(`ranking.py`), e.g. *"Ranked #1 — risk 78, occupied, critical for 12s"*, so
staff can see **why** a zone is where it is and identify the most urgent one in
~2 seconds.

---

## 7. Database Schema (Test Cases 17 & 29)

```mermaid
erDiagram
  ZONES ||--o{ SENSORS : has
  ZONES ||--o{ READINGS : records
  ZONES ||--o{ INCIDENTS : raises
  INCIDENTS ||--o{ INCIDENT_EVENTS : timeline
  INCIDENTS ||--o| ACKNOWLEDGMENTS : ack
  USERS ||--o{ ACKNOWLEDGMENTS : makes
  USERS ||--o{ INCIDENTS : acknowledges

  ZONES {
    int id PK
    string zone_key UK
    string name
    string api_key
    string state
    float risk_score
    bool occupied
    datetime last_seen
    datetime critical_since
  }
  SENSORS {
    int id PK
    int zone_id FK
    string kind
    bool online
  }
  READINGS {
    int id PK
    int zone_id FK
    int seq
    datetime ts
    int fire_raw
    int gas_raw
    int water_raw
    int motion_raw
    float risk_score
    string state
  }
  INCIDENTS {
    int id PK
    int zone_id FK
    string hazard_types
    string status
    float peak_score
    string source
    datetime created_at
    datetime acknowledged_at
    int acknowledged_by FK
    datetime resolved_at
  }
  INCIDENT_EVENTS {
    int id PK
    int incident_id FK
    string event_type
    string state
    float risk_score
    datetime created_at
  }
  ACKNOWLEDGMENTS {
    int id PK
    int incident_id FK "UNIQUE"
    int user_id FK
    datetime created_at
  }
  USERS {
    int id PK
    string username UK
    string password_hash
    string role
  }
```

**Design notes**
- One table per responsibility (TC17): `ZONES` = what exists, `READINGS` = raw
  history, `INCIDENTS` = derived events, `INCIDENT_EVENTS` = timeline,
  `ACKNOWLEDGMENTS`/`USERS` = who did what.
- **Keys are explicit**; every child FK uses `ON DELETE RESTRICT`, so a zone with
  incidents can't be silently deleted (TC18b).
- `READINGS(zone_id, seq)` is **UNIQUE** → hard duplicate guard (TC6d).
- `ACKNOWLEDGMENTS.incident_id` is **UNIQUE** → exactly one ack wins (TC7b).
- Index on `INCIDENTS(status, created_at)` → the "all CRITICAL in last 24h" query
  is fast even on 10k+ rows (TC19).
- **Concurrency (TC18a):** SQLite in **WAL** mode + `busy_timeout` handles many
  simultaneous writers; the backend keeps transactions tiny.
- **Timestamp ordering (TC18c):** readings store their own `ts` and are queried by
  `ORDER BY ts`, so a late/early-timestamped reading never scrambles the timeline.

Canonical DDL: `database/schema.sql`.

---

## 8. API Documentation (Test Cases 8 & 28)

Base URL `http://localhost:8000`. Dashboard calls use `Authorization: Bearer
<jwt>`; zone nodes use `X-API-Key`. Full interactive docs at `/docs` (OpenAPI).

| Method | Path | Auth | Purpose |
|--------|------|------|---------|
| POST | `/api/auth/login` | — | Login → JWT (`role`: staff/admin) |
| GET | `/api/auth/me` | bearer | Current user + role |
| POST | `/api/ingest` | X-API-Key | Zone posts raw reading; returns actuation command |
| GET | `/api/zones` | bearer | **All zone states + priority queue in one call** (TC8a) |
| GET | `/api/zones/{zone_key}` | bearer | One zone's state |
| GET | `/api/incidents` | bearer | Incident log; filters: `status,zone_key,hazard,since,until` (TC8b) |
| GET | `/api/incidents/{id}` | bearer | Full incident **timeline** (TC14b) |
| POST | `/api/incidents/{id}/ack` | bearer | Acknowledge; **404 if id unknown** (TC8c); first-write-wins (TC7b) |
| POST | `/api/admin/override` | **admin** | Manual override (force CRITICAL/SAFE) (TC13) |
| GET | `/api/admin/health` | **admin** | System health + ML metrics (TC9) |
| POST | `/api/report` | bearer | Natural-language incident report (Bonus 4) |
| WS | `/ws?token=<jwt>` | bearer (query) | Live snapshot pushes (TC12a); rejects an invalid/absent token |

**Example — ingest (request → response)**
```http
POST /api/ingest
X-API-Key: zone-key-iotlab-001
Content-Type: application/json

{ "seq": 42, "fire_raw": 1, "gas_raw": 3000, "water_raw": 50, "motion_raw": 1 }
```
```json
{ "state": "CRITICAL", "risk_score": 76.1, "buzzer": true, "relay": true, "led": "red" }
```

**Example — zones snapshot (excerpt)**
```json
{
  "zones": [{
    "zone_key": "iot_lab", "name": "IoT Lab", "state": "CRITICAL",
    "risk_score": 76.1, "occupied": true, "online": true,
    "contributions": { "fire": 40.0, "gas": 21.1, "water": 0.0, "occupancy": 15.0 },
    "hazard_types": ["fire", "gas"], "predicted_risk": 0.83, "trend": "critical"
  }],
  "priority_queue": [
    { "rank": 1, "zone_key": "iot_lab", "reason": "Ranked #1 — risk 76, occupied, critical for 3s" }
  ],
  "generated_at": "2026-07-26T15:20:49Z"
}
```

**Malformed input (TC6b)** → `422` with `{"detail":"water_raw out of ADC range 0..4095 …"}`.
**Bad/absent auth (TC10)** → `401`. **Staff hitting admin route (TC13b)** → `403`.

---

## 9. Incident lifecycle & edge cases (Sections B & E)

- **Server-side computation (TC6a):** score is produced only in `risk.fuse()`.
- **Multi-hazard (TC6c):** the formula sums all active hazards; `hazard_types`
  records which contributed.
- **Duplicate readings (TC6d):** ignored via the `(zone, seq)` check + UNIQUE.
- **Concurrent ingestion (TC6e/TC7a):** async endpoints + WAL; nothing dropped.
- **Rapid CRITICAL/SAFE flips (TC7c):** a re-fire within `FLIP_DEBOUNCE_S` (6s)
  reuses the same incident instead of spawning new ones — no flood.
- **New event after resolution (TC7d):** a re-fire *after* the window opens a new
  incident record.
- **Acknowledge race (TC7b/TC18a):** UNIQUE on `acknowledgments.incident_id` → the
  second concurrent ack loses gracefully; exactly one is recorded.
- **Offline sensors (TC4d/TC23a):** a disconnected sensor (or a zone silent for
  `OFFLINE_AFTER_S`) shows **OFFLINE**, never a silent SAFE. A background sweeper
  enforces this.
- **Impossible values (TC23f):** rejected before fusion.
- **Restart recovery (TC9a):** zone state persists in the DB and is reloaded on
  startup, followed by one offline sweep.
- **Override vs sensor at once (TC23c):** overrides are logged with
  `source=manual_override`, distinct from `source=sensor`, so the record shows what
  caused the action.
- **Cross-component consistency (TC25):** the dashboard reads all state from the
  backend/DB, so node LED, stored state and dashboard never drift.
- **Auto-escalation:** a CRITICAL incident left **unacknowledged** past
  `ESCALATE_AFTER_S` is auto-escalated — the zone card pulses with an
  "UNACKNOWLEDGED — ESCALATED" banner and the incident is badged, logged as an
  `AUTO_ESCALATED` timeline event. Acknowledging it clears the escalation
  (reinforces TC15c).

---

## 10. Security & RBAC (Test Cases 10 & 13)

- **Zone auth:** per-zone API key checked against the `zones` table; unknown key →
  401 (TC10a).
- **Dashboard auth:** JWT bearer tokens; no/invalid token → 401 (TC10b). The
  live WebSocket feed also requires a valid token (passed as `?token=`), so the
  real-time channel isn't readable by an unauthenticated client either.
- **RBAC:** roles `staff` (view + ack) and `admin` (+ override + health). The role
  is checked **on the backend** in every admin handler (`require_admin`), so a
  staff token is blocked even via a direct API call, not just a hidden button
  (TC13b).

---

## 11. Resilience, backup & retention (Section D)

- **Backend resilience (TC9):** stateless-per-request; rebuilds from the DB on
  restart. Zone nodes **buffer readings locally while offline** (a fixed ring
  buffer in the firmware) and replay them oldest-first on reconnect; monotonic
  per-boot sequence numbers keep replayed readings from looking like duplicates.
- **Backup (TC20):** SQLite → `sqlite3 scsrg.db ".backup backup/scsrg-$(date +%F).db"`
  on a schedule (or `.dump` to SQL). Recovery = restore the file; the gap lost is
  at most the readings since the last backup (readings are high-frequency and
  reconstructable; incidents are the durable record).
- **Retention & access (TC21):** raw `readings` older than **90 days** are
  summarized and pruned; only **admin** may query raw historical readings, while
  staff see incident summaries — tying back to the RBAC roles.

---

## 12. Scaling to a real campus (Test Case 11)

Demonstrated with `simulator.py load --zones 30`: the async backend and WebSocket
dashboard stay responsive well beyond the 3-zone minimum. To run a real 30+ zone
campus: move SQLite → PostgreSQL, put the ingestion endpoint behind a load
balancer with several stateless backend workers, and use a shared pub/sub
(Redis) for the WebSocket broadcast so any worker can push to any dashboard.

---

## 13. Bonus features

- **Bonus 2 — Short-term risk trend:** slope of the last N risk scores per zone
  (`services._risk_slope`), surfaced as *rising / steady / falling* on each card.
- **Bonus 3 — ML risk prediction:** logistic regression (numpy, gradient descent)
  trained on **synthetic** data, validated on a 20% hold-out (accuracy/precision/
  recall reported at startup and in `/api/admin/health`). Shown as a separate
  **predicted risk %**; it is *never* read by the actuation path, so it can never
  trip the relay or buzzer on its own (`app/ml/predictor.py`).
- **Bonus 4 — Natural-language reporting:** free text → structured
  `(zone, hazard, severity)` via a deterministic keyword reasoner, then forced
  through the **same validation gate** as any input before it can affect ranking
  (`routers/report.py`). A hosted LLM can be dropped in behind `interpret()`
  without touching the gate.

---

*Team Ollama1831 — RoboFusion 1.0, Round 1, Segment SCS-RG.*
