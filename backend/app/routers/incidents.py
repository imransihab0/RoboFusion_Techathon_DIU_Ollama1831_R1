"""Incident history, timeline and acknowledgment (TC8b, TC8c, TC14, TC7b, TC19)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Incident, User, Zone
from ..security import current_user
from ..services import acknowledge, build_snapshot
from ..ws import manager

router = APIRouter(prefix="/api", tags=["incidents"])


def _incident_dict(inc: Incident, zone_name: str) -> dict:
    return {
        "id": inc.id, "zone": zone_name, "zone_id": inc.zone_id,
        "hazard_types": [h for h in inc.hazard_types.split(",") if h],
        "status": inc.status, "peak_score": inc.peak_score, "peak_state": inc.peak_state,
        "source": inc.source,
        "created_at": inc.created_at.isoformat() + "Z",
        "acknowledged_at": inc.acknowledged_at.isoformat() + "Z" if inc.acknowledged_at else None,
        "resolved_at": inc.resolved_at.isoformat() + "Z" if inc.resolved_at else None,
        "duration_s": ((inc.resolved_at or datetime.utcnow()) - inc.created_at).total_seconds(),
        # escalated == still OPEN (unacknowledged) past the deadline. Same age-based
        # rule as the zone flag so the two never disagree; the AUTO_ESCALATED event
        # in the timeline is the audit trail.
        "escalated": (inc.status == "OPEN" and inc.peak_state == "CRITICAL"
                      and inc.created_at < datetime.utcnow() - timedelta(seconds=settings.ESCALATE_AFTER_S)),
    }


@router.get("/incidents")
def list_incidents(
    db: Session = Depends(get_db), _: User = Depends(current_user),
    status_filter: Optional[str] = Query(None, alias="status"),
    zone_key: Optional[str] = None,
    hazard: Optional[str] = None,
    since: Optional[datetime] = Query(None, description="ISO start of date range"),
    until: Optional[datetime] = Query(None, description="ISO end of date range"),
    limit: int = 200,
):
    """Searchable/filterable incident log (TC8b date range, TC14a filters,
    TC19 fast 'all CRITICAL in last 24h' via the (status, created_at) index)."""
    q = db.query(Incident, Zone.name).join(Zone, Incident.zone_id == Zone.id)
    if status_filter:
        q = q.filter(Incident.status == status_filter.upper())
    if zone_key:
        q = q.filter(Zone.zone_key == zone_key)
    if hazard:
        q = q.filter(Incident.hazard_types.like(f"%{hazard}%"))
    if since:
        q = q.filter(Incident.created_at >= since)
    if until:
        q = q.filter(Incident.created_at <= until)
    rows = q.order_by(desc(Incident.created_at)).limit(limit).all()
    return [_incident_dict(inc, name) for inc, name in rows]


@router.get("/incidents/{incident_id}")
def incident_timeline(incident_id: int, db: Session = Depends(get_db),
                      _: User = Depends(current_user)):
    """Full timeline from first trigger through ack to recovery (TC14b/TC22)."""
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, "incident not found")
    zone = db.get(Zone, inc.zone_id)
    d = _incident_dict(inc, zone.name if zone else "?")
    d["timeline"] = [{
        "event_type": e.event_type, "state": e.state, "risk_score": e.risk_score,
        "note": e.note, "at": e.created_at.isoformat() + "Z",
    } for e in inc.events]
    return d


@router.post("/incidents/{incident_id}/ack")
async def ack_incident(incident_id: int, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    """Acknowledge an incident. Unknown id -> 404 (TC8c). Concurrent acks ->
    exactly one winner (TC7b)."""
    try:
        result = acknowledge(db, incident_id, user)
    except KeyError:
        raise HTTPException(404, "incident id does not exist")
    await manager.broadcast({"type": "snapshot", "data": build_snapshot(db)})
    return result
