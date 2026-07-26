# Video Presentation Script (≤ 7 minutes)

**RoboFusion 1.0 · SCS-RG · Team Ollama1831**

A word-for-word narration script. Each beat has **[SCREEN]** (what the judge
sees), **[DO]** (your action), and **[SAY]** (read this aloud). Total narration
is ~950 words ≈ 6:30 at a normal pace, leaving buffer under the 7:00 cutoff.
Say the test-case number out loud when a beat covers one — judges grade what
they see and hear.

> **Tip:** put a small on-screen title card for each section (or just say
> "Test Case N"). Show the terminal command *and* the dashboard reacting in the
> same frame wherever possible.

---

## PRE-FLIGHT (before you hit record)
```bash
# Terminal 1 — backend
cd backend && source venv/bin/activate && python seed.py && uvicorn app.main:app --port 8000
# Terminal 2 — dashboard
cd frontend && npm run dev            # open http://localhost:5173
# Terminal 3 — simulator (kept ready)
cd backend && source venv/bin/activate
```
Open two browser tabs: **admin/admin123** and **guard/guard123**. Have Wokwi
open if demoing hardware. Start on the login screen.

---

## 0:00 – 0:35 · Intro & architecture
**[SCREEN]** Title slide, then the architecture diagram (docs §2 or the PDF).
**[SAY]**
> "Hi, we're Team Ollama1831, and this is our Multi-Hazard Smart Campus Safety
> and Response Grid. Campus labs face fire, gas, flood and occupancy hazards,
> but today they're handled ad-hoc. Our system puts a sensor node in each zone,
> fuses those signals into a single risk score **on the backend**, ranks zones
> by urgency when several go critical at once, and gives security one live
> command dashboard. The golden rule: the node only sends raw numbers — the
> backend decides everything."

## 0:35 – 1:35 · Zone node & sensing (Section A)
**[SCREEN]** Wokwi zone node (or simulator if Wokwi networking is fiddly).
**[DO]** Flick the flame switch briefly, then hold it on.
**[SAY]**
> "Here's a zone node — flame, gas, water and PIR sensors, with a buzzer, LEDs
> and a relay. **Test Case 1:** a brief flame flicker is ignored by our
> debounce — nothing happens. But a *sustained* flame is confirmed, and within a
> second the backend sends back the command: red LED, buzzer, and the relay cuts
> power. Release the flame and it recovers to green."
**[DO]** Turn the gas potentiometer up slowly.
**[SAY]**
> "**Test Case 2:** as gas rises, the score climbs *proportionally* — not in one
> jump — and we ignore the first 30 seconds for sensor warm-up. **Test Case 4:**
> if a sensor drops offline, the zone shows OFFLINE — never a silent 'safe'."

## 1:35 – 2:30 · Live grid & server-side risk fusion (Sections B/C)
**[SCREEN]** Dashboard Live Grid. **[DO]** Run `python simulator.py scenario fire_iot`.
**[SAY]**
> "On the dashboard, the IoT Lab card updates live over WebSocket — no refresh.
> **Test Case 6:** the node sent only raw numbers; the backend computed this
> score using our fusion formula — 40 for fire, 25 gas, 20 water, 15 occupancy,
> out of 100. You can see the exact contribution of each hazard on the card.
> It crosses 65 into CRITICAL, then decays back to SAFE on recovery, and the
> whole incident is logged."

## 2:30 – 3:30 · Multi-zone priority & alerts (TC12, TC15, TC22)
**[SCREEN]** Live Grid + priority queue. **[DO]** Run `python simulator.py scenario multizone`.
**[SAY]**
> "Now two zones go critical within seconds — the hard part. **Test Case 12:**
> the priority queue ranks them. IoT Lab outranks the Server Room because it's
> occupied — and it tells you *why*, right there. **Test Case 15:** each alert
> gets its own stacked toast plus an audio cue, so nothing is missed."
**[DO]** As **guard**, acknowledge the #1 zone.
**[SAY]**
> "Security acknowledges the top zone first, and that updates everywhere
> instantly. **Test Case 7:** if two staff acknowledge at once, exactly one is
> recorded — first write wins."

## 3:30 – 4:10 · Incidents & timeline (TC14)
**[SCREEN]** Incidents tab. **[DO]** Filter by status/hazard; open an incident.
**[SAY]**
> "Every incident is a searchable, filterable record. **Test Case 14:** open one
> and you get the full timeline — triggered, escalated, acknowledged by whom and
> when, and recovered. We store each transition as its own row, so this history
> is complete and auditable."

## 4:10 – 4:55 · Security, RBAC & override (TC13, TC23c)
**[SCREEN]** Guard tab (no Admin), then admin tab.
**[SAY]**
> "**Test Case 13:** the guard has no Admin tab — and this isn't just hidden UI."
**[DO]** Run the guard-token override curl (from the runbook).
**[SAY]**
> "A staff token calling the admin API directly is rejected with 403 — the role
> is enforced on the backend. As admin, I can force a zone critical for a drill;
> **Test Case 23:** it's logged as a manual override, clearly distinct from a
> real sensor trigger."

## 4:55 – 5:40 · Edge cases & resilience (TC9, TC18, TC23)
**[SCREEN]** Terminal + dashboard. **[DO]** Run `scenario flip`; send an impossible value; restart the backend.
**[SAY]**
> "Edge cases. A zone flipping critical-safe-critical rapidly does **not** flood
> us with duplicate incidents. An impossible value — a negative water level — is
> rejected with a clear error, never fed to the formula. And **Test Case 9:** I
> stop the backend mid-incident and restart it — it rebuilds every zone's state
> from the database, not a blank slate. The database also blocks deleting a zone
> that still has incidents."

## 5:40 – 6:25 · Bonuses (2, 3, 4)
**[SCREEN]** Zone card predicted-risk + trend; then the NL report box.
**[SAY]**
> "Three bonuses. **Bonus 2:** each card shows a short-term trend — rising toward
> critical before it crosses. **Bonus 3:** a machine-learning model predicts the
> probability of going critical soon; it's shown separately and, by design, can
> never trigger the relay on its own. **Bonus 4:** I can type a plain-English
> note — 'heavy smoke and fire near the IoT Lab' — and it becomes a structured
> incident. A vague note like 'something feels off' is rejected by the same
> validation gate, so free text can never act unchecked."

## 6:25 – 7:00 · Load test & close (TC11)
**[SCREEN]** Terminal. **[DO]** Run `python simulator.py load --zones 30 --seconds 12`.
**[SAY]**
> "Finally, scale: we fire 30 phantom zones at once and the backend and
> dashboard stay responsive — well past the three-zone minimum. To run a real
> 30-plus-zone campus we'd move to Postgres and a shared pub-sub for the
> WebSocket. That's our Smart Campus Safety and Response Grid — real sensing,
> real server-side fusion, real ranking, and a dashboard security can trust.
> Thanks for watching."
**[DO]** `python simulator.py clean` (off-camera) to tidy phantom zones.

---

## If you run over time
Cut in this order: (1) shorten the edge-case beat to just the restart, (2) drop
the load test to one sentence over the dashboard, (3) trim the intro. Keep
Sections A, the risk fusion, the priority queue, and RBAC — those carry the most
marks.
