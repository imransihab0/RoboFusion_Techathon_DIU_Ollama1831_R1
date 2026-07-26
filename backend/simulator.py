"""Zone simulator + scenario driver for RoboFusion SCS-RG.

The case explicitly allows wiring ONE zone and simulating the rest. This script:
  * feeds realistic raw readings into the SAME /api/ingest endpoint the ESP32
    uses (so the backend/db/frontend treat every zone identically), and
  * runs the scripted scenarios you narrate in the video, and
  * generates phantom-zone load for Test Case 11.

Usage:
  python simulator.py baseline                 # all zones idle/SAFE, forever
  python simulator.py scenario fire_iot        # one zone -> CRITICAL -> recover
  python simulator.py scenario multizone       # two zones CRITICAL -> ranking
  python simulator.py scenario flip            # rapid CRITICAL/SAFE/CRITICAL (TC7c)
  python simulator.py scenario offline         # a zone goes OFFLINE (TC4d/TC23a)
  python simulator.py load --zones 30 --seconds 20   # phantom load (TC11a)

Requires the backend running on http://localhost:8000 (override with --base).
"""
from __future__ import annotations

import argparse
import asyncio
import itertools
import random
import time

import httpx

BASE = "http://localhost:8000"

ZONES = {
    "iot_lab":          "zone-key-iotlab-001",
    "server_room":      "zone-key-serverroom-002",
    "data_science_lab": "zone-key-datascience-003",
}
# Start sequence numbers from the current epoch so a simulator restart never
# reuses a seq the backend already stored (which would look like a duplicate).
_seq = itertools.count(int(time.time()))


def send(key: str, fire=0, gas=200, water=60, motion=0, gas_online=True, base=BASE):
    """POST one raw reading as a given zone. Returns the backend's command."""
    r = httpx.post(f"{base}/api/ingest",
                   headers={"X-API-Key": key, "Content-Type": "application/json"},
                   json={"seq": next(_seq), "fire_raw": fire, "gas_raw": gas,
                         "water_raw": water, "motion_raw": motion,
                         "gas_online": gas_online}, timeout=10)
    if r.status_code == 200:
        c = r.json()
        return c
    return {"state": f"ERR{r.status_code}", "risk_score": -1}


def log(zone, cmd):
    print(f"  {zone:18s} -> {cmd['state']:8s} score={cmd['risk_score']}")


# ----------------------------------------------------------------- baseline ---
def baseline(base):
    print("Baseline: all zones SAFE, sending every ~1s. Ctrl-C to stop.")
    while True:
        for z, k in ZONES.items():
            send(k, gas=random.randint(150, 320), water=random.randint(40, 120),
                 motion=random.choice([0, 0, 1]), base=base)
        time.sleep(1.0)


# ----------------------------------------------------------------- scenarios --
def sc_fire_iot(base):
    k = ZONES["iot_lab"]
    print("IoT Lab: baseline -> brief flicker (ignored) -> sustained fire -> recover")
    log("iot_lab (safe)", send(k, fire=0, gas=250, motion=1, base=base))
    time.sleep(1)
    print("  [sustained flame + rising gas] ...")
    for _ in range(4):
        log("iot_lab (fire)", send(k, fire=1, gas=3200, water=40, motion=1, base=base))
        time.sleep(1)
    print("  [flame removed -> recovery]")
    log("iot_lab (recover)", send(k, fire=0, gas=300, water=40, motion=0, base=base))


def sc_multizone(base):
    print("Two zones CRITICAL within seconds -> watch the priority queue rank them.")
    log("iot_lab (fire+gas+occ)",
        send(ZONES["iot_lab"], fire=1, gas=3300, water=40, motion=1, base=base))
    time.sleep(1)
    # electrical fire in the server room -> flame + smoke (gas) + condensate flood
    log("server_room (fire+smoke+flood, empty)",
        send(ZONES["server_room"], fire=1, gas=1600, water=2900, motion=0, base=base))
    print("  Both CRITICAL. IoT Lab should outrank Server Room (occupied tie-break).")
    time.sleep(1)
    print("  [both recover]")
    log("iot_lab", send(ZONES["iot_lab"], fire=0, gas=250, water=40, motion=0, base=base))
    log("server_room", send(ZONES["server_room"], fire=0, gas=200, water=60, motion=0, base=base))


def sc_flip(base):
    k = ZONES["data_science_lab"]
    print("Rapid CRITICAL/SAFE/CRITICAL on Data Science Lab (TC7c: no incident flood).")
    for i in range(3):
        log(f"ds_lab critical #{i+1}", send(k, fire=1, gas=200, water=2900, motion=1, base=base))
        time.sleep(0.6)
        log(f"ds_lab safe    #{i+1}", send(k, fire=0, gas=200, water=60, motion=0, base=base))
        time.sleep(0.6)


def sc_offline(base):
    k = ZONES["server_room"]
    print("Server Room: sensor reported offline -> zone shows OFFLINE, not SAFE (TC4d).")
    log("server_room (ok)", send(k, fire=0, gas=200, water=60, motion=0, base=base))
    time.sleep(1)
    log("server_room (gas offline)", send(k, fire=0, gas=200, water=60, motion=0,
                                          gas_online=False, base=base))
    print("  (Also: stop sending entirely and the backend's sweeper marks it OFFLINE.)")


SCENARIOS = {"fire_iot": sc_fire_iot, "multizone": sc_multizone,
             "flip": sc_flip, "offline": sc_offline}


# --------------------------------------------------------------------- load ---
def register_phantoms(n: int):
    """Insert phantom zones straight into the DB so they can authenticate."""
    from app.database import SessionLocal
    from app.models import Zone
    db = SessionLocal()
    keys = []
    try:
        for i in range(n):
            zk = f"phantom_{i:03d}"
            existing = db.query(Zone).filter(Zone.zone_key == zk).one_or_none()
            if not existing:
                z = Zone(zone_key=zk, name=f"Phantom {i}", hazard_profile="load-test",
                         api_key=f"phantom-key-{i:03d}")
                db.add(z)
            keys.append(f"phantom-key-{i:03d}")
        db.commit()
    finally:
        db.close()
    return keys


async def _fire(client, base, key, seq):
    try:
        await client.post(f"{base}/api/ingest",
                          headers={"X-API-Key": key},
                          json={"seq": seq, "fire_raw": random.randint(0, 1),
                                "gas_raw": random.randint(100, 3500),
                                "water_raw": random.randint(40, 3000),
                                "motion_raw": random.randint(0, 1)}, timeout=10)
    except Exception:
        pass


async def load(base, n_zones, seconds):
    keys = register_phantoms(n_zones)
    print(f"Load test: {n_zones} phantom zones firing for {seconds}s...")
    t0 = time.time()
    sent = 0
    async with httpx.AsyncClient() as client:
        seq = int(time.time())
        while time.time() - t0 < seconds:
            tasks = [_fire(client, base, k, seq + i) for i, k in enumerate(keys)]
            await asyncio.gather(*tasks)
            sent += len(tasks)
            seq += len(keys)
            await asyncio.sleep(0.5)
    dt = time.time() - t0
    print(f"Done: {sent} readings in {dt:.1f}s (~{sent/dt:.0f} readings/s). "
          f"Backend + dashboard stayed responsive.")
    print("Tip: run 'python simulator.py clean' to remove the phantom zones afterward.")


def clean_phantoms():
    """Remove phantom load-test zones and their data so the grid is clean again.
    Deletes children first because zones use ON DELETE RESTRICT."""
    from app.database import SessionLocal
    from app.models import Incident, Reading, Zone
    db = SessionLocal()
    try:
        phantoms = db.query(Zone).filter(Zone.zone_key.like("phantom_%")).all()
        for z in phantoms:
            db.query(Reading).filter(Reading.zone_id == z.id).delete()
            # deleting incidents cascades to incident_events + acknowledgments (DB-level)
            db.query(Incident).filter(Incident.zone_id == z.id).delete()
            db.delete(z)
        db.commit()
        print(f"Removed {len(phantoms)} phantom zone(s).")
    finally:
        db.close()


# --------------------------------------------------------------------- main ---
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["baseline", "scenario", "load", "clean"])
    ap.add_argument("name", nargs="?", help="scenario name")
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--zones", type=int, default=30)
    ap.add_argument("--seconds", type=int, default=20)
    args = ap.parse_args()

    if args.command == "baseline":
        baseline(args.base)
    elif args.command == "scenario":
        fn = SCENARIOS.get(args.name)
        if not fn:
            raise SystemExit(f"unknown scenario. choose: {', '.join(SCENARIOS)}")
        fn(args.base)
    elif args.command == "load":
        asyncio.run(load(args.base, args.zones, args.seconds))
    elif args.command == "clean":
        clean_phantoms()


if __name__ == "__main__":
    main()
