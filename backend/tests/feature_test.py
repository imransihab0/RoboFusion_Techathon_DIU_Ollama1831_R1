"""Verifies the two hardening/polish features:
  * WebSocket now requires a valid JWT (?token=)
  * CRITICAL incidents left unacknowledged auto-escalate, and ack clears it

Run the backend with a short escalation window, then this test:
  SCSRG_ESCALATE_AFTER_S=3 uvicorn app.main:app --port 8000
  python tests/feature_test.py
"""
from __future__ import annotations

import asyncio
import sys
import time

import httpx
import websockets

BASE = "http://localhost:8000"
passed = failed = 0


def check(name, cond, detail=""):
    global passed, failed
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}  {detail}")
    if cond:
        passed += 1
    else:
        failed += 1


async def ws_open(url):
    async with websockets.connect(url) as ws:
        import json
        return json.loads(await asyncio.wait_for(ws.recv(), timeout=5))


def main():
    tok = httpx.post(f"{BASE}/api/auth/login",
                     json={"username": "guard", "password": "guard123"}).json()["access_token"]
    auth = {"Authorization": f"Bearer {tok}"}

    print("WebSocket auth")
    # no token -> rejected (connection closed by policy)
    rejected = False
    try:
        asyncio.run(ws_open("ws://localhost:8000/ws"))
    except Exception:
        rejected = True
    check("TC10b unauthenticated WS rejected", rejected)
    # valid token -> snapshot received
    ok = False
    try:
        msg = asyncio.run(ws_open(f"ws://localhost:8000/ws?token={tok}"))
        ok = msg.get("type") == "snapshot"
    except Exception as e:
        ok = False
    check("authenticated WS receives snapshot", ok)

    print("Auto-escalation (needs SCSRG_ESCALATE_AFTER_S small, e.g. 3)")
    # raise a CRITICAL sensor incident and DO NOT acknowledge it
    seq = int(time.time())
    httpx.post(f"{BASE}/api/ingest", headers={"X-API-Key": "zone-key-iotlab-001"},
               json={"seq": seq, "fire_raw": 1, "gas_raw": 3200, "water_raw": 50, "motion_raw": 1})
    # poll until the sweeper escalates it (or time out)
    escalated = False
    for _ in range(16):
        z = [x for x in httpx.get(f"{BASE}/api/zones", headers=auth).json()["zones"]
             if x["zone_key"] == "iot_lab"][0]
        if z.get("escalated"):
            escalated = True
            break
        time.sleep(1)
    check("unacknowledged CRITICAL auto-escalates", escalated)

    # find its open incident and acknowledge -> escalation clears
    incs = httpx.get(f"{BASE}/api/incidents", headers=auth, params={"zone_key": "iot_lab"}).json()
    open_inc = next((i for i in incs if i["status"] in ("OPEN", "ACKNOWLEDGED")), incs[0])
    check("escalated flag present on incident", any(i.get("escalated") for i in incs))
    httpx.post(f"{BASE}/api/incidents/{open_inc['id']}/ack", headers=auth)
    time.sleep(1)
    z = [x for x in httpx.get(f"{BASE}/api/zones", headers=auth).json()["zones"]
         if x["zone_key"] == "iot_lab"][0]
    check("acknowledging clears escalation (TC15c)", not z.get("escalated"))

    print(f"\n{passed} passed, {failed} failed")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
