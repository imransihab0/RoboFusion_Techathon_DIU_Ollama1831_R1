"""Bonus 4 — Natural-Language Incident Reporting.

A staff member types a free-text note ("smell of gas near the IoT Lab bench,
not sure how bad"). A light reasoning layer turns it into a STRUCTURED signal
(zone, hazard, severity) and replies confirming what it understood.

Crucially, that structured signal must pass the SAME deterministic validation
gate as any other input before it is allowed to affect the ranking — it can
never act on its own unchecked output (Bonus 4, second criterion):
  * the zone must resolve to a real registered zone
  * the hazard must be one we actually model (fire/gas/water/occupancy)
  * the severity must be in a known set
Only then do we raise a source="nl_report" incident that enters the queue.

The parser here is rule-based keyword extraction (offline, deterministic). A
hosted LLM could be dropped in behind the same `interpret()` signature without
touching the validation gate — see docs for the swap point.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional, Tuple

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from .. import risk
from ..config import settings
from ..database import get_db
from ..models import Incident, IncidentEvent, User, Zone
from ..schemas import NLReport, NLReportResult
from ..security import current_user
from ..services import build_snapshot
from ..ws import manager

router = APIRouter(prefix="/api", tags=["nl-report"])

HAZARD_KEYWORDS = {
    "fire": ["fire", "flame", "smoke", "burning", "spark", "hot", "overheat"],
    "gas": ["gas", "fume", "smell", "odor", "odour", "leak of gas", "co2", "co "],
    "water": ["water", "flood", "leak", "wet", "condensate", "coolant", "drip"],
    "occupancy": ["people", "person", "occupied", "someone", "crowd", "trapped"],
}
SEVERITY_KEYWORDS = {
    "high": ["emergency", "urgent", "bad", "serious", "severe", "lot", "heavy", "big"],
    "low": ["slight", "minor", "small", "faint", "not sure", "maybe", "little"],
}


def interpret(text: str, zones) -> Tuple[Optional[str], Optional[str], str]:
    """Free text -> (zone_key, hazard, severity). Deterministic keyword match."""
    t = " " + text.lower() + " "

    zone_key = None
    for z in zones:
        name = z.name.lower()
        if name in t or z.zone_key.replace("_", " ") in t or z.zone_key in t:
            zone_key = z.zone_key
            break

    hazard = None
    for h, kws in HAZARD_KEYWORDS.items():
        if any(k in t for k in kws):
            hazard = h
            break

    severity = "medium"
    for sev, kws in SEVERITY_KEYWORDS.items():
        if any(k in t for k in kws):
            severity = sev
            break
    return zone_key, hazard, severity


def _validation_gate(zone_key, hazard, severity, zones) -> Tuple[bool, str]:
    """The deterministic gate every input must pass (Bonus 4)."""
    keys = {z.zone_key for z in zones}
    if zone_key not in keys:
        return False, "could not match a known zone"
    if hazard not in ("fire", "gas", "water", "occupancy"):
        return False, "could not identify a modelled hazard type"
    if severity not in ("low", "medium", "high"):
        return False, "severity not understood"
    return True, ""


@router.post("/report", response_model=NLReportResult)
async def nl_report(body: NLReport, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    zones = db.query(Zone).all()
    zone_key, hazard, severity = interpret(body.text, zones)

    ok, why = _validation_gate(zone_key, hazard, severity, zones)
    if not ok:
        # rejected BEFORE it can affect ranking (unchecked output blocked)
        return NLReportResult(understood=False, zone_key=zone_key, hazard_type=hazard,
                              severity=severity if severity in ("low", "medium", "high") else None,
                              reply="I couldn't safely act on that: %s. Please name the "
                                    "zone and the hazard clearly." % why)

    zone = next(z for z in zones if z.zone_key == zone_key)
    score = {"low": 35.0, "medium": 55.0, "high": 70.0}[severity]
    now = datetime.utcnow()
    inc = Incident(zone_id=zone.id, hazard_types=hazard, status="OPEN",
                   peak_score=score, peak_state=risk.classify(score),
                   source="nl_report", created_at=now)
    db.add(inc)
    db.flush()
    db.add(IncidentEvent(incident_id=inc.id, event_type="TRIGGERED",
                         state=risk.classify(score), risk_score=score,
                         note='NL report by %s: "%s"' % (user.username, body.text)))
    # a high-severity human report escalates the zone into the queue
    escalated_to_queue = score >= settings.CRITICAL_AT and zone.state != risk.OFFLINE
    if escalated_to_queue:
        zone.state = risk.CRITICAL
        zone.critical_since = zone.critical_since or now
    db.commit()

    await manager.broadcast({"type": "snapshot", "data": build_snapshot(db)})
    # Only claim a priority-queue entry when the report actually put the zone into
    # it — a low/medium note is logged as an incident but doesn't raise the zone
    # to CRITICAL, so promising a queue slot would be untrue.
    tail = ("added to the priority queue." if escalated_to_queue
            else "flagged for review (below the CRITICAL threshold, so not added to "
                 "the priority queue).")
    reply = ("Understood: %s hazard in %s, severity %s. Logged as incident #%d and "
             "%s" % (hazard, zone.name, severity, inc.id, tail))
    return NLReportResult(understood=True, zone_key=zone_key, hazard_type=hazard,
                          severity=severity, reply=reply, incident_id=inc.id)
