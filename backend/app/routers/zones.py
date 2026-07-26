"""Zone status endpoints (TC8a). Any logged-in dashboard user may read zones."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, Zone
from ..security import current_user
from ..services import build_snapshot

router = APIRouter(prefix="/api", tags=["zones"])


@router.get("/zones")
def all_zones(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Current state of ALL zones + the priority queue in a single call (TC8a)."""
    return build_snapshot(db)


@router.get("/zones/{zone_key}")
def one_zone(zone_key: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    z = db.query(Zone).filter(Zone.zone_key == zone_key).one_or_none()
    if not z:
        raise HTTPException(404, "zone not found")
    snap = build_snapshot(db)
    for zs in snap["zones"]:
        if zs["zone_key"] == zone_key:
            return zs
    raise HTTPException(404, "zone not found")
