# Test-Case Coverage Matrix

Maps every Round-1 test case (and bonuses) to **where it's implemented** and
**how to demonstrate it**. `smoke_test.py` = `backend/tests/smoke_test.py`.

## Section A — Hardware & Sensing (40)
| TC | Requirement | Implementation | Demo |
|----|-------------|----------------|------|
| 1 Fire | debounce, sustained→CRITICAL, decay | `firmware` flame N-consecutive; `risk.fuse` fire weight | Wokwi: flick switch briefly (no trigger) then hold (CRITICAL); release → recovers |
| 2 Gas | graded, threshold, 30s warm-up | `firmware` warm-up; `risk.normalize_gas` | Wokwi: turn gas pot up slowly → score rises proportionally; note first 30s ignored |
| 3 Water | dry→SAFE, graded, reset | `risk.normalize_water` | Wokwi: raise water pot → proportional; lower → resets |
| 4 PIR | empty/occupied, flicker, **offline** | `firmware` PIR hold; `services` OFFLINE on `pir_online=false` | Wokwi: trigger PIR; set `gas_online=false` → zone OFFLINE |
| 5 Actuation | CRITICAL→buzzer+LED+relay ≤1s; WARNING visual only; independence | `services.command_for`; returned in same response | Wokwi: CRITICAL lights red + buzzer + relay; WARNING = yellow only |

## Section B — Backend (35)
| TC | Requirement | Implementation | Demo |
|----|-------------|----------------|------|
| 6a | score computed server-side | `risk.fuse` (only place) | smoke_test → PASS (76.1) |
| 6b | malformed rejected | `risk.validate_raw` → 422 | smoke_test → PASS |
| 6c | multi-hazard combined | `risk.fuse` sum | smoke_test → PASS |
| 6d | duplicate not double-counted | `(zone,seq)` check + UNIQUE | smoke_test → PASS |
| 6e | concurrent ingestion | async + WAL | `simulator.py load` |
| 7a | 3 zones change in 1s, none dropped | async broadcast | `simulator.py scenario multizone` |
| 7b | one ack winner | UNIQUE ack constraint | smoke_test → PASS |
| 7c | rapid flip, no incident flood | `FLIP_DEBOUNCE_S` reuse | `simulator.py scenario flip`; smoke_test → PASS |
| 7d | new incident after resolution | latest-resolved window check | inspect incidents list |
| 8 API | status/history/ack/override | `routers/*` | `/docs`; smoke_test |
| 9 | restart recovery, offline cache | DB-persisted state; startup sweep | stop/start backend, zones reload |
| 10 | zone + dashboard auth (REST **and** WebSocket) | `security.py`, WS `?token=` gate | smoke_test + feature_test → PASS (401/403, WS rejected) |
| 11 | load + scaling reasoning | `simulator.py load`; docs §12 | run load test |

## Section C — Frontend (30)
| TC | Requirement | Implementation | Demo |
|----|-------------|----------------|------|
| 12 | live map, priority queue + why, 2s identify | `App` WS, `PriorityQueue` | multizone scenario, watch grid + queue update live |
| 13 | RBAC UI + backend | `App` (admin tab), `require_admin` | login as guard (no Admin tab); guard API override → 403 |
| 14 | searchable timeline | `Incidents` filters + detail | filter status/hazard; open an incident |
| 15 | attention beyond colour, multi-alert, clears | `Toasts` + `beep()`; **auto-escalation** banner on unacked criticals | trigger 2 zones → 2 toasts + audio; leave one unacked → it escalates; ack clears |
| 16 | mixed-state clarity, accessibility | icon+label+colour (`state.js`) | show grid in mixed states |

## Section D — Database (20)
| TC | Requirement | Implementation | Demo |
|----|-------------|----------------|------|
| 17 | normalized schema, explicit keys | `models.py` / `schema.sql` | show ER diagram |
| 18 | concurrent writes, integrity, ts order | WAL; ON DELETE RESTRICT; `ORDER BY ts` | load test; try delete zone |
| 19 | fast CRITICAL-in-24h query | index `(status, created_at)` | `EXPLAIN QUERY PLAN` |
| 20 | backup + recovery | docs §11; `sqlite3 .backup` | show backup command |
| 21 | retention/access policy | docs §11 | explain in video |

## Section E — Integration & Edge (15)
| TC | Requirement | Demo |
|----|-------------|------|
| 22 | end-to-end multi-zone (trigger→rank→ack→log→recover) | `simulator.py scenario multizone` narrated |
| 23 | edge cases (offline / 3+ critical / override+sensor / reconnect / power loss / impossible value) | pick 3–4; scripts + backend restart |
| 24 | stability under combined load | `flip` scenario + `load` together |
| 25 | node LED = backend state = dashboard | pause and compare all three |

## Section F — Documentation & Presentation (20)
| TC | Requirement | Where |
|----|-------------|-------|
| 26 | circuit diagram | `SYSTEM_DOCUMENTATION.md` §3 + `diagram.json` |
| 27 | software architecture diagram | §2 |
| 28 | API docs + examples | §8 + `/docs` |
| 29 | ER diagram | §7 |
| 30 | risk formula + justification | §5 |
| 31 | video ≤7 min | `VIDEO_RUNBOOK.md` |

## Bonus (+40)
| Bonus | Implementation | Demo |
|-------|----------------|------|
| 1 Camera occupancy | *not implemented* (Track B, no ESP32-CAM) | — |
| 2 Risk trend | `services._risk_slope`, card trend | raise gas slowly → "rising" |
| 3 ML prediction | `app/ml/predictor.py` (separate, advisory) | show predicted % + health metrics |
| 4 NL reporting | `routers/report.py` + validation gate | NL box: valid note logs; vague note rejected |
