"""Admin-only endpoints: manual override + system health (TC13, TC9, TC23c).

Both the override and health routes are gated by require_admin, which checks the
role on the BACKEND — a staff token is rejected here even if it calls the API
directly, bypassing the UI (TC13b).
"""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import risk
from ..config import settings
from ..database import get_db
from ..models import Incident, IncidentEvent, User, Zone
from ..security import current_user, require_admin
from ..services import build_snapshot
from ..ws import manager
from ..ml.predictor import predictor
from ..runtime import runtime

router = APIRouter(prefix="/api/admin", tags=["admin"])


class OverrideRequest(BaseModel):
    zone_key: str
    action: str = "force_critical"   # force_critical | force_safe | mute
    reason: str = ""


@router.post("/override")
async def manual_override(body: OverrideRequest, db: Session = Depends(get_db),
                          admin: User = Depends(require_admin)):
    """Admin forces a zone state. Logged as source=manual_override so the record
    clearly shows the override caused the action, distinct from a sensor trigger
    happening at the same instant (TC23c)."""
    zone = db.query(Zone).filter(Zone.zone_key == body.zone_key).one_or_none()
    if not zone:
        raise HTTPException(404, "zone not found")

    now = datetime.utcnow()
    note = "manual override by %s: %s. %s" % (admin.username, body.action, body.reason)

    if body.action == "force_critical":
        zone.state = risk.CRITICAL
        # keep the displayed score consistent with the forced state so the
        # dashboard number, the state and the ranking all agree (TC25).
        zone.risk_score = max(zone.risk_score, settings.CRITICAL_AT)
        zone.critical_since = zone.critical_since or now
        # Reuse an already-open incident instead of spawning a duplicate every
        # click — otherwise a zone accrues multiple OPEN incidents that each
        # auto-escalate forever and only one ever gets resolved.
        inc = (db.query(Incident)
               .filter(Incident.zone_id == zone.id,
                       Incident.status.in_(["OPEN", "ACKNOWLEDGED"]))
               .first())
        if inc is None:
            inc = Incident(zone_id=zone.id, hazard_types="manual", status="OPEN",
                           peak_score=zone.risk_score,
                           peak_state=risk.CRITICAL, source="manual_override", created_at=now)
            db.add(inc)
            db.flush()
        else:
            inc.peak_score = max(inc.peak_score, zone.risk_score)
        db.add(IncidentEvent(incident_id=inc.id, event_type="OVERRIDE",
                             state=risk.CRITICAL, risk_score=inc.peak_score, note=note))
    elif body.action == "force_safe":
        zone.state = risk.SAFE
        # reset the score too so the state and the number agree (TC25) — a SAFE
        # zone must not keep showing a CRITICAL score.
        zone.risk_score = 0.0
        zone.critical_since = None
        # resolve EVERY open incident for the zone, not just the first, so none
        # is orphaned OPEN (and left auto-escalating) after a clear.
        open_incs = (db.query(Incident)
                     .filter(Incident.zone_id == zone.id,
                             Incident.status.in_(["OPEN", "ACKNOWLEDGED"]))
                     .all())
        for open_inc in open_incs:
            open_inc.status = "RESOLVED"
            open_inc.resolved_at = now
            db.add(IncidentEvent(incident_id=open_inc.id, event_type="OVERRIDE",
                                 state=risk.SAFE, risk_score=0.0, note=note))
    else:
        raise HTTPException(400, "unknown action")

    db.commit()
    await manager.broadcast({"type": "snapshot", "data": build_snapshot(db)})
    return {"ok": True, "zone": body.zone_key, "action": body.action, "by": admin.username}


@router.get("/health")
def health(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    zones = db.query(Zone).all()
    return {
        "status": "ok",
        "uptime_s": round((datetime.utcnow() - runtime.started_at).total_seconds(), 1),
        "zones_total": len(zones),
        "zones_online": sum(1 for z in zones if z.state != risk.OFFLINE),
        "zones_critical": sum(1 for z in zones if z.state == risk.CRITICAL),
        "open_incidents": db.query(Incident).filter(
            Incident.status.in_(["OPEN", "ACKNOWLEDGED"])).count(),
        "ws_clients": len(manager._clients),
        "ml_metrics": predictor.metrics,
    }
