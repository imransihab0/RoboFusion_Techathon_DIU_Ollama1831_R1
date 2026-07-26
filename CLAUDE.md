# CLAUDE.md — project context for Claude Code

> Auto-loaded each session. Read this first to know exactly where the project
> stands. Team **Ollama1831**, Segment **SCS-RG**, RoboFusion 1.0 Round 1.

## What this is
**Multi-Hazard Smart Campus Safety & Response Grid (SCS-RG)** — a full-stack IoT
system: ESP32 zone nodes sense fire/gas/water/occupancy → FastAPI backend fuses
them into a per-zone risk score **server-side**, ranks critical zones, manages
incidents → React dashboard shows it live. **Track B** (Wokwi simulation) +
real backend/DB/frontend. The full problem statement is in
`RoboFusion_1.0_SCS-RG_Round1_Case.pdf` (gitignored — confidential, do NOT push).

## Status: COMPLETE and pushed
All 6 deliverables done; committed and pushed to `origin/main`
(https://github.com/imransihab0/RoboFusion_Techathon_DIU_Ollama1831_R1).
Remaining is **not code**: the user records the ≤7-min video, uploads to Google
Drive (viewer access), and submits repo + Drive links. **Deadline was
27 Jul 2026 00:00 BST** — confirm with the user whether it's still open before
doing more work.

## Repo layout
- `firmware/zone_node/` — Wokwi ESP32 sketch + `diagram.json` (Section A)
- `backend/app/` — FastAPI: `risk.py` (fusion), `services.py` (ingest/incident/
  snapshot/escalation), `ranking.py`, `routers/`, `ml/predictor.py`, `security.py`
- `backend/seed.py`, `backend/simulator.py`, `backend/tests/`
- `database/schema.sql` (Section D)
- `frontend/` — React + Vite dashboard (Section C)
- `docs/` — `SYSTEM_DOCUMENTATION.md` (PDF source), `TEST_CASE_MATRIX.md`,
  `VIDEO_SCRIPT.md`, `VIDEO_RUNBOOK.md`, `build_pdf.mjs`, and the submission PDF
  `RoboFusion_SCS-RG_Ollama1831_R1.pdf`

## Run it
```bash
# backend  (Terminal A)
cd backend && source venv/bin/activate && python seed.py && uvicorn app.main:app --port 8000
# frontend (Terminal B)
cd frontend && npm run dev            # http://localhost:5173  (proxies /api + /ws)
# simulator (Terminal C) — drives zones / scenarios / load
cd backend && source venv/bin/activate
python simulator.py scenario multizone     # also: fire_iot | flip | offline | baseline
python simulator.py load --zones 30 --seconds 15   # TC11 load; then: simulator.py clean
```
Logins: **admin/admin123** (admin), **guard/guard123** (staff). Zone API keys
printed by `seed.py`.

## Test / verify
```bash
cd backend && source venv/bin/activate
python tests/smoke_test.py                                  # 20/20 (backend must be running)
SCSRG_ESCALATE_AFTER_S=3 uvicorn app.main:app --port 8000   # then:
python tests/feature_test.py                                # 5/5 (WS auth + escalation)
```

## Key design rules (don't break these)
- **Risk score/state are computed ONLY on the backend** (`risk.fuse`); the node
  sends raw numbers and obeys the returned command (case TC6a).
- Fusion (Section 13): `40·fire + 25·gas_norm + 20·water_norm + 15·occ`; SAFE<30,
  WARNING 30–65, CRITICAL≥65. Weights/thresholds live in `app/config.py`.
- Dedup by `(zone_id, seq)`; seq must be **monotonic across restarts** (simulator
  uses epoch base; firmware uses a random boot base) or readings look like dupes.
- Ack is **first-write-wins** (UNIQUE on `acknowledgments.incident_id`).
- Snapshots broadcast on state change OR meaningful score/occupancy change, and
  only when a dashboard is connected (`manager.has_clients()`).
- WebSocket `/ws` requires a valid JWT via `?token=`.
- Auto-escalation: OPEN (unacked) CRITICAL past `ESCALATE_AFTER_S` (default 20s;
  set small for demos) pulses an escalation banner; ack/recover clears it.

## Gotchas
- Port busy on restart: `lsof -ti:8000 | xargs kill -9`.
- Reset to a clean grid: (in `backend/`, venv active) `rm scsrg.db* && python seed.py`.
- Don't reuse a `seq` after restart against an existing DB (dedup will drop it).
- The case PDF and any exported chat logs must stay OUT of the public repo.
- Commit/push only when the user asks.

## Bonuses implemented
2 (risk trend), 3 (ML prediction — advisory, never actuates), 4 (NL reporting
with validation gate). Bonus 1 (camera) intentionally skipped (Track B).

## Finale ideas (Grand Finale = 8 Aug 2026, separate problem)
Spatial hazard-propagation prediction; evacuation routing on a floor plan;
floor-plan heatmap digital twin; sensor self-diagnostics; LLM incident copilot.
