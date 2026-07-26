"""Zone-node ingestion endpoint (Section B, Test Case 6).

* Authenticated by per-zone API key (TC10a).
* Validates the payload and rejects malformed / impossible values (TC6b/TC23f).
* Computes the score server-side, manages the incident, returns the actuation
  command in the SAME response (TC5a), and broadcasts the new state (TC7a).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from .. import risk
from ..database import get_db
from ..models import Zone
from ..schemas import Command, Reading
from ..security import authenticate_zone
from ..services import build_snapshot, process_reading
from ..ws import manager

router = APIRouter(prefix="/api", tags=["ingest"])


@router.post("/ingest", response_model=Command)
async def ingest(payload: Reading,
                 zone: Zone = Depends(authenticate_zone),
                 db: Session = Depends(get_db)):
    ok, err = risk.validate_raw(payload.fire_raw, payload.gas_raw,
                                payload.water_raw, payload.motion_raw)
    if not ok:
        # rejected with a clear error, not silently absorbed (TC6b)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, err)

    command, changed = process_reading(db, zone, payload)
    # Only build+push a snapshot if something changed AND a dashboard is actually
    # listening — this keeps the ingest hot path cheap under heavy load (TC11a),
    # e.g. 30+ phantom zones firing with no dashboard open.
    if changed and manager.has_clients():
        await manager.broadcast({"type": "snapshot", "data": build_snapshot(db)})
    return command
