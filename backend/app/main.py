"""SCS-RG backend entrypoint — wires routers, WebSocket, startup recovery and
the background offline sweeper.

Run:  uvicorn app.main:app --reload --port 8000   (from the backend/ dir)
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import Base, SessionLocal, engine
from .ml.predictor import predictor
from .routers import admin, auth, incidents, ingest, report, zones
from .security import decode_token
from .services import auto_escalate, build_snapshot, mark_stale_offline
from .ws import manager

_bg_task = None


async def _offline_sweeper():
    """Periodically flag zones that stopped reporting as OFFLINE (TC4d/TC23a)."""
    while True:
        await asyncio.sleep(3)
        db = SessionLocal()
        try:
            offline_changed = mark_stale_offline(db)
            escalated_changed = auto_escalate(db)
            if (offline_changed or escalated_changed) and manager.has_clients():
                await manager.broadcast({"type": "snapshot", "data": build_snapshot(db)})
        finally:
            db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    # 1) schema
    Base.metadata.create_all(bind=engine)
    # 2) train the (bonus) predictor once
    predictor.train()
    print("[startup] ML predictor trained:", predictor.metrics)
    # 3) state recovery: zone states persist in the DB, so on restart we simply
    #    reload them (TC9a). We also run one offline sweep so a zone that was
    #    mid-incident but silent while we were down shows OFFLINE, not SAFE.
    db = SessionLocal()
    try:
        mark_stale_offline(db)
        snap = build_snapshot(db)
        print("[startup] recovered %d zones from DB" % len(snap["zones"]))
    finally:
        db.close()
    # 4) background sweeper
    global _bg_task
    _bg_task = asyncio.create_task(_offline_sweeper())
    yield
    if _bg_task:
        _bg_task.cancel()


app = FastAPI(title="RoboFusion SCS-RG Backend", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(ingest.router)
app.include_router(zones.router)
app.include_router(incidents.router)
app.include_router(admin.router)
app.include_router(report.router)


@app.get("/api/ping")
def ping():
    return {"ok": True, "service": "scs-rg", "version": "1.0"}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    """Dashboards connect here for live state pushes (TC12a). On connect we send
    a full snapshot so a fresh/reconnecting client is never stale (TC23d).

    The live feed requires a valid JWT, passed as ?token= (browsers can't set an
    Authorization header on a WebSocket) — an unauthenticated client is rejected
    just like the REST API (TC10b)."""
    if decode_token(ws.query_params.get("token")) is None:
        await ws.close(code=1008)   # policy violation
        return
    await manager.connect(ws)
    db = SessionLocal()
    try:
        await ws.send_json({"type": "snapshot", "data": build_snapshot(db)})
    finally:
        db.close()
    try:
        while True:
            await ws.receive_text()   # we don't need client messages; keeps it open
    except WebSocketDisconnect:
        await manager.disconnect(ws)
    except Exception:
        await manager.disconnect(ws)
