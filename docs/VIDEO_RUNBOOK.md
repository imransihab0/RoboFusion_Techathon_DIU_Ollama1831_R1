# Video Runbook (≤ 7 minutes)

The judges grade what they **see happening on screen**, narrated (TC31). Keep
each test case a short, labelled clip. Content past 7:00 is not reviewed.

## Before you record
1. `cd backend && source venv/bin/activate && python seed.py`
2. Start backend: `uvicorn app.main:app --port 8000`
3. Start dashboard: `cd frontend && npm run dev` → open `http://localhost:5173`
4. Have three terminals ready: backend log, simulator, and (optional) Wokwi.
5. Log in as **admin** in one browser tab, **guard** in a second (for RBAC).

## Suggested timeline

**0:00–0:30 — Intro & architecture.** One line on the problem; show the
architecture diagram (docs §2). "Node sends raw numbers; the backend computes
everything."

**0:30–1:30 — Zone node & sensing (Section A).** In Wokwi: brief flame flicker
(no trigger), then sustained flame → red LED + buzzer + relay fire within a
second; release → recovers to green. Turn the gas pot up → score rises
gradually. Mention 30s warm-up. Set `gas_online=false` → zone shows **OFFLINE**.

**1:30–2:30 — Live grid & risk fusion (Section B/C).** `python simulator.py
scenario fire_iot`. Narrate the score breakdown on the card (fire/gas/water/occ
bars) and the SAFE→CRITICAL→recovery. Show the score is computed server-side
(mention the node only sent raw numbers).

**2:30–3:30 — Multi-zone priority (TC12/TC22).** `python simulator.py scenario
multizone`. Two zones go CRITICAL; the **priority queue** ranks IoT Lab above
Server Room and shows **why** (occupied tie-break). Two **toasts** stack + audio
cue. Acknowledge the #1 zone as guard; watch it update live everywhere.

**3:30–4:15 — Incidents & timeline (TC14).** Open the Incidents tab; filter by
status/hazard; open an incident to show the full timeline
(TRIGGERED→ESCALATED→ACKNOWLEDGED→RECOVERED).

**4:15–5:00 — RBAC & override (TC13/TC23c).** Show guard has **no Admin tab**;
run the guard-token override curl → **403**. As admin, force-CRITICAL a zone,
then show the incident logged as `source=manual_override`.

**5:00–5:45 — Edge cases (TC23) & resilience (TC9).** Pick 3–4: rapid flip
(`scenario flip`, no incident flood); impossible value curl → 422; **restart the
backend mid-incident** and show zones reload from the DB; reconnect the dashboard
and show it catches up (not stale).

**5:45–6:30 — Bonuses.** Show the **predicted-risk %** and **trend** on a card
(and note it never triggers actuation). Use the **NL report** box: a clear note
("heavy smoke and fire near the IoT Lab") logs an incident; a vague note
("something feels off") is **rejected by the validation gate**.

**6:30–7:00 — Load & wrap (TC11).** `python simulator.py load --zones 30
--seconds 15` — dashboard stays responsive. One sentence on scaling (docs §12).
Close on the all-clear idle state.

## Tips
- Label each segment on-screen (a title card or spoken "Test Case N").
- Show the terminal command AND the dashboard reacting in the same shot.
- If Wokwi networking is fiddly, demo sensing in Wokwi briefly, then use the
  simulator for the rest — both feed the identical backend.
