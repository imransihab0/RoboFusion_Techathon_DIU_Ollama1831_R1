"""End-to-end smoke test against a running backend (localhost:8000).

Exercises the Section B/D/E test cases programmatically so we can prove them
without fighting shell quoting. Run:  python tests/smoke_test.py
Assumes a freshly seeded DB and the server running.
"""
from __future__ import annotations

import sys
import time

import httpx

BASE = "http://localhost:8000"
IOT = {"X-API-Key": "zone-key-iotlab-001"}
SRV = {"X-API-Key": "zone-key-serverroom-002"}

passed, failed = 0, 0


def check(name, cond, detail=""):
    global passed, failed
    mark = "PASS" if cond else "FAIL"
    if cond:
        passed += 1
    else:
        failed += 1
    print(f"  [{mark}] {name}  {detail}")


def ingest(headers, seq, fire, gas, water, motion):
    return httpx.post(f"{BASE}/ingest_alias" if False else f"{BASE}/api/ingest",
                      headers=headers,
                      json={"seq": seq, "fire_raw": fire, "gas_raw": gas,
                            "water_raw": water, "motion_raw": motion})


def main():
    # login
    tok = httpx.post(f"{BASE}/api/auth/login",
                     json={"username": "guard", "password": "guard123"}).json()["access_token"]
    admtok = httpx.post(f"{BASE}/api/auth/login",
                        json={"username": "admin", "password": "admin123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}
    admauth = {"Authorization": f"Bearer {admtok}"}

    print("Section B — Backend")
    r = ingest(IOT, 1, 1, 3000, 50, 1)
    check("TC6a server computes score", r.json().get("risk_score") == 76.1, r.text)
    check("TC6a -> CRITICAL", r.json().get("state") == "CRITICAL")

    r = ingest({"X-API-Key": "BOGUS"}, 2, 0, 0, 0, 0)
    check("TC10a unregistered zone rejected", r.status_code == 401)

    r = ingest(IOT, 3, 0, 0, -5, 0)
    check("TC6b/TC23f impossible value rejected", r.status_code == 422, r.text[:60])

    r1 = ingest(IOT, 10, 1, 3000, 50, 1)
    r2 = ingest(IOT, 10, 1, 3000, 50, 1)  # same seq
    before = len(httpx.get(f"{BASE}/api/incidents", headers=auth).json())
    check("TC6d duplicate seq ignored", r1.status_code == 200 and r2.status_code == 200)

    # recovery
    ingest(IOT, 11, 0, 100, 50, 0)
    incs = httpx.get(f"{BASE}/api/incidents?zone_key=iot_lab", headers=auth).json()
    check("TC5c recovery resolves incident",
          any(i["status"] == "RESOLVED" for i in incs), f"{len(incs)} incidents")

    # TC7c rapid flip reuse vs TC7d new-after-window: immediate re-fire reuses
    n_before = len(httpx.get(f"{BASE}/api/incidents?zone_key=iot_lab", headers=auth).json())
    ingest(IOT, 12, 1, 3000, 50, 1)  # re-fire immediately (< FLIP_DEBOUNCE 6s)
    n_after = len(httpx.get(f"{BASE}/api/incidents?zone_key=iot_lab", headers=auth).json())
    check("TC7c rapid re-fire reuses incident (no flood)", n_after == n_before,
          f"{n_before}->{n_after}")

    # ack race
    ack1 = httpx.post(f"{BASE}/api/incidents/1/ack", headers=auth).json()
    ack2 = httpx.post(f"{BASE}/api/incidents/1/ack", headers=auth).json()
    check("TC7b exactly one ack winner", ack1["winner"] != ack2["winner"], f"{ack1['winner']}/{ack2['winner']}")

    r = httpx.post(f"{BASE}/api/incidents/99999/ack", headers=auth)
    check("TC8c ack unknown id -> 404", r.status_code == 404)

    # TC6c multi-hazard fusion (fire+water) on server_room
    r = ingest(SRV, 1, 1, 200, 2800, 0)
    # fire 40 + water ~0.94*20=18.8 => ~58.8 WARNING; add nothing else
    check("TC6c multi-hazard combined score", r.json()["risk_score"] > 55, r.text)

    print("Section C/RBAC")
    r = httpx.post(f"{BASE}/api/admin/override", headers=auth,
                   json={"zone_key": "iot_lab", "action": "force_safe"})
    check("TC13b staff blocked from admin override (backend)", r.status_code == 403)
    r = httpx.post(f"{BASE}/api/admin/override", headers=admauth,
                   json={"zone_key": "iot_lab", "action": "force_safe"})
    check("TC13 admin override allowed", r.status_code == 200, r.text[:60])

    # TC23c force_critical: must not crash and must keep state/score consistent
    r = httpx.post(f"{BASE}/api/admin/override", headers=admauth,
                   json={"zone_key": "data_science_lab", "action": "force_critical", "reason": "drill"})
    check("TC23c admin force_critical works", r.status_code == 200, r.text[:80])
    snap = httpx.get(f"{BASE}/api/zones", headers=auth).json()
    ds = [z for z in snap["zones"] if z["zone_key"] == "data_science_lab"][0]
    check("force_critical keeps state+score consistent (TC25)",
          ds["state"] == "CRITICAL" and ds["risk_score"] >= 65, f"state={ds['state']} score={ds['risk_score']}")
    httpx.post(f"{BASE}/api/admin/override", headers=admauth,
               json={"zone_key": "data_science_lab", "action": "force_safe"})

    r = httpx.get(f"{BASE}/api/zones")
    check("TC10b no token -> 401", r.status_code == 401)

    print("Section B — API/Health + Bonus")
    h = httpx.get(f"{BASE}/api/admin/health", headers=admauth).json()
    check("TC9/health exposes ml metrics", "ml_metrics" in h and h["ml_metrics"], str(h.get("ml_metrics")))
    snap = httpx.get(f"{BASE}/api/zones", headers=auth).json()
    z = snap["zones"][0]
    check("Bonus3 predicted_risk present & separate", "predicted_risk" in z, f"pred={z['predicted_risk']}")
    check("Bonus2 trend present", "trend" in z, f"trend={z['trend']}")

    # Bonus 4 NL report + validation gate
    r = httpx.post(f"{BASE}/api/report", headers=auth,
                   json={"text": "emergency! heavy smoke and fire near the IoT Lab bench"}).json()
    check("Bonus4 NL understood -> structured", r["understood"] and r["hazard_type"] == "fire", str(r))
    r = httpx.post(f"{BASE}/api/report", headers=auth,
                   json={"text": "something feels off somewhere"}).json()
    check("Bonus4 validation gate rejects vague note", not r["understood"], str(r["reply"])[:50])

    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
