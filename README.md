# RoboFusion 1.0 — Multi-Hazard Smart Campus Safety & Response Grid (SCS-RG)

**Team Ollama1831 · Segment SCS-RG · Round 1**
University of Frontier Technology, Bangladesh — RoboFusion 1.0 Techathon (Walton / UFTB Robotics Club)

A full-stack IoT system that senses **fire, gas, water/flood and occupancy** across
multiple campus lab zones, **fuses them server-side into a per-zone risk score**,
**ranks zones by response priority** when several are critical at once, and gives
campus security a **live command dashboard** they can trust during a real,
simultaneous, multi-zone emergency.

> Track **B — Simulation** (Wokwi ESP32) + a real FastAPI backend, SQLite database
> and React dashboard. The physical sensing layer is simulated; everything behind
> it is real, exactly as the case allows.

---

## What's in this repo

```
firmware/          Wokwi ESP32 zone-node sketch + wiring (diagram.json)   → Section A
backend/           FastAPI app: risk fusion, ingestion, API, auth, WS     → Sections B, E
  app/             application package (models, routers, services, ml)
  seed.py          creates DB + seeds 3 zones and demo users
  simulator.py     drives other zones + scripted scenarios + load test
  tests/           end-to-end smoke test of the graded behaviours
database/          schema.sql (canonical DDL) + notes                     → Section D
frontend/          React + Vite command dashboard                        → Section C
docs/              SYSTEM_DOCUMENTATION.md (PDF source), API, diagrams,    → Section F
                   test-case matrix, video runbook
```

## Architecture at a glance

```
 Zone Node (ESP32, Wokwi)                 Backend (FastAPI)            Dashboard (React)
 ┌───────────────────────┐  raw JSON     ┌────────────────────┐  WS   ┌──────────────────┐
 │ flame · gas · water   │ ───POST────▶  │ validate + dedup   │ ────▶ │ live zone grid   │
 │ PIR                   │  /api/ingest  │ RISK FUSION (score)│       │ priority queue   │
 │ buzzer · LEDs · relay │ ◀──command──  │ incident lifecycle │       │ incident timeline│
 └───────────────────────┘   (state)     │ priority ranking   │       │ RBAC · overrides │
                                          │ RBAC · WS broadcast│       │ toasts + audio   │
                                          └─────────┬──────────┘       └──────────────────┘
                                                    │ SQLite (WAL)
                                          zones·sensors·readings·incidents·events·acks·users
```

The zone node **never** computes its own risk or state — it sends raw numbers and
obeys the command the backend returns. See `docs/SYSTEM_DOCUMENTATION.md`.

---

## Quick start

Prerequisites: **Python 3.9+**, **Node 18+**. (Tested on macOS with Python 3.9, Node 26.)

### 1) Backend + database
```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python seed.py                      # creates scsrg.db, seeds 3 zones + users
uvicorn app.main:app --port 8000    # API at http://localhost:8000  (docs: /docs)
```
Seeded logins → **admin / admin123** (admin), **guard / guard123** (staff).
Zone API keys are printed by `seed.py`.

### 2) Frontend dashboard
```bash
cd frontend
npm install
npm run dev                         # http://localhost:5173  (proxies /api + /ws to :8000)
```

### 3) Feed it data (simulator — no hardware needed)
```bash
cd backend && source venv/bin/activate
python simulator.py baseline                 # all zones idle, streaming
python simulator.py scenario fire_iot        # IoT Lab -> CRITICAL -> recover
python simulator.py scenario multizone       # two zones CRITICAL -> ranking
python simulator.py scenario flip            # rapid CRITICAL/SAFE (no incident flood)
python simulator.py scenario offline         # a zone goes OFFLINE
python simulator.py load --zones 30 --seconds 20   # phantom-zone load test (TC11)
```

### 4) Wokwi zone node (Track B hardware layer)
See `firmware/README.md`. Point `BACKEND_URL` in `zone_node/zone_node.ino` at your
machine's LAN IP (VS Code Wokwi extension) or a tunnel (cloud Wokwi), then run.

### 5) Verify the graded behaviours
```bash
cd backend && source venv/bin/activate
python tests/smoke_test.py          # 18 checks across Sections B / D / E + bonus
```

---

## Risk Fusion Formula (Section 13)

```
risk_score(zone) = 40·fire_signal + 25·gas_norm + 20·water_norm + 15·occupancy
                   (fire∈{0,1}, others normalized 0..1, weights sum to 100 → 0..100)

SAFE  < 30      30 ≤ WARNING < 65      CRITICAL ≥ 65
```
Computed **only** on the backend (`app/risk.py`). Full justification for the
weights is in `docs/SYSTEM_DOCUMENTATION.md` (§ Risk Fusion) and in the PDF.

## Test-case coverage
Every Round-1 test case (TC1–TC31) and all four bonuses are mapped to the exact
file / feature that implements them in **`docs/TEST_CASE_MATRIX.md`**.

## Bonus features implemented
- **Bonus 2 — Short-term risk trend** (`services._risk_slope`, shown per zone).
- **Bonus 3 — ML risk prediction** (`app/ml/predictor.py`, logistic regression on
  synthetic data; shown as a separate "predicted risk", never triggers actuation).
- **Bonus 4 — Natural-language incident reporting** (`routers/report.py`, free text
  → structured signal through the same validation gate).

## Extra hardening / polish
- **Authenticated live feed** — the WebSocket requires a valid JWT (`?token=`), so
  the real-time channel isn't readable by an unauthenticated client either.
- **Auto-escalation** — a CRITICAL incident left unacknowledged past
  `ESCALATE_AFTER_S` pulses an "UNACKNOWLEDGED — ESCALATED" banner and is badged
  in the incident log; acknowledging clears it. (`backend/tests/feature_test.py`)

## Documentation & video
- `docs/SYSTEM_DOCUMENTATION.md` — the source for the required PDF (architecture,
  circuit diagram, API docs, DB schema/ER diagram, risk formula + justification).
- `docs/VIDEO_RUNBOOK.md` — a shot-by-shot script to record the ≤7-minute demo.

## License / academic honesty
Original work by Team Ollama1831 for RoboFusion 1.0 Round 1.
