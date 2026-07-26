"""Core service layer: ingestion -> fusion -> incident lifecycle -> snapshot.

This is where the "backend decides everything" rules live (Sections B & E):
  * scores are computed server-side (TC6a)
  * duplicates are ignored (TC6d)
  * multi-hazard is combined from the real formula (TC6c)
  * rapid CRITICAL/SAFE flips reuse one incident (TC7c) but a genuinely new
    event after resolution opens a new incident (TC7d)
  * acknowledgment is first-write-wins (TC7b)
  * offline sensors show OFFLINE, never a silent SAFE (TC4d/TC23a)
  * on restart, zone states are rebuilt from the DB (TC9a)
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy import desc
from sqlalchemy.orm import Session

from . import risk
from .config import settings
from .ml.predictor import predictor
from .models import Acknowledgment, Incident, IncidentEvent, Reading, User, Zone
from .ranking import rank_zones


# ---------------------------------------------------------------- actuation ---
def command_for(state: str, score: float) -> dict:
    """What the node should do RIGHT NOW. WARNING is visual-only (TC5b)."""
    if state == risk.CRITICAL:
        return {"state": state, "risk_score": score, "buzzer": True, "relay": True, "led": "red"}
    if state == risk.WARNING:
        return {"state": state, "risk_score": score, "buzzer": False, "relay": False, "led": "yellow"}
    if state == risk.OFFLINE:
        return {"state": state, "risk_score": score, "buzzer": False, "relay": False, "led": "off"}
    return {"state": risk.SAFE, "risk_score": score, "buzzer": False, "relay": False, "led": "green"}


# ---------------------------------------------------------------- incidents ---
def _open_incident(db: Session, zone_id: int) -> Optional[Incident]:
    return (db.query(Incident)
            .filter(Incident.zone_id == zone_id,
                    Incident.status.in_(["OPEN", "ACKNOWLEDGED"]))
            .order_by(desc(Incident.created_at))
            .first())


def _latest_incident(db: Session, zone_id: int) -> Optional[Incident]:
    return (db.query(Incident)
            .filter(Incident.zone_id == zone_id)
            .order_by(desc(Incident.created_at))
            .first())


def _log(db: Session, inc: Incident, etype: str, state: str, score: float, note: str = "") -> None:
    db.add(IncidentEvent(incident_id=inc.id, event_type=etype, state=state,
                         risk_score=score, note=note))


# ---------------------------------------------------------------- ingestion ---
def process_reading(db: Session, zone: Zone, payload) -> Tuple[dict, bool]:
    """Validate -> dedup -> fuse -> update zone -> manage incident. Returns
    (command_for_node, state_changed)."""
    # 1) duplicate guard (network retry sends same seq) -> ignore (TC6d)
    dup = (db.query(Reading)
           .filter(Reading.zone_id == zone.id, Reading.seq == payload.seq)
           .first())
    if dup:
        return command_for(zone.state, zone.risk_score), False

    all_online = payload.fire_online and payload.gas_online and payload.water_online and payload.pir_online

    # 2) fuse raw -> score/state (server-side only, TC6a/TC6c)
    result = risk.fuse(payload.fire_raw, payload.gas_raw, payload.water_raw, payload.motion_raw)
    new_state = result.state if all_online else risk.OFFLINE

    prev_state = zone.state
    prev_score = zone.risk_score
    prev_occupied = zone.occupied
    now = datetime.utcnow()

    # 3) persist the raw reading (append-only history)
    db.add(Reading(
        zone_id=zone.id, seq=payload.seq, ts=now,
        fire_raw=payload.fire_raw, gas_raw=payload.gas_raw,
        water_raw=payload.water_raw, motion_raw=payload.motion_raw,
        risk_score=result.score, state=new_state,
    ))

    # 4) update zone live state
    zone.risk_score = result.score
    zone.occupied = bool(payload.motion_raw) and payload.pir_online
    zone.last_seen = now
    zone.state = new_state

    # Broadcast not only on a state transition, but also when the score or
    # occupancy moves meaningfully, so the dashboard reflects a hazard climbing
    # WITHIN a band live (e.g. gas rising while still SAFE/WARNING), not just at
    # threshold crossings (TC12a / graded response in TC2b/TC3b).
    changed = (new_state != prev_state
               or abs(result.score - prev_score) >= 0.5
               or zone.occupied != prev_occupied)

    # 5) incident lifecycle
    if new_state == risk.CRITICAL:
        zone.critical_since = zone.critical_since or now
        inc = _open_incident(db, zone.id)
        if inc is None:
            recent = _latest_incident(db, zone.id)
            if recent and recent.status == "RESOLVED" and recent.resolved_at and \
                    (now - recent.resolved_at) <= timedelta(seconds=settings.FLIP_DEBOUNCE_S):
                # rapid flip back to CRITICAL -> reuse the same incident (no flood, TC7c)
                recent.status = "OPEN"
                recent.resolved_at = None
                inc = recent
                _log(db, inc, "ESCALATED", new_state, result.score,
                     "re-entered CRITICAL within debounce window")
                changed = True
            else:
                # genuinely new critical event (or first ever) -> new incident (TC7d)
                inc = Incident(zone_id=zone.id, hazard_types=",".join(result.hazard_types),
                               status="OPEN", peak_score=result.score, peak_state=new_state,
                               source="sensor", created_at=now)
                db.add(inc)
                db.flush()
                _log(db, inc, "TRIGGERED", new_state, result.score,
                     "hazards: " + (",".join(result.hazard_types) or "n/a"))
                changed = True
        else:
            # already critical; track peak + widen hazard set (TC6c)
            if result.score > inc.peak_score:
                inc.peak_score = result.score
            merged = set(filter(None, inc.hazard_types.split(","))) | set(result.hazard_types)
            new_haz = ",".join(sorted(merged))
            if new_haz != inc.hazard_types:
                inc.hazard_types = new_haz
                _log(db, inc, "ESCALATED", new_state, result.score, "hazard set: " + new_haz)
                changed = True
    elif new_state != risk.OFFLINE:
        # zone is online and no longer CRITICAL (SAFE or WARNING). Close any
        # open incident and log the recovery. Works even if the zone briefly
        # went OFFLINE in between (OFFLINE -> SAFE still recovers).
        inc = _open_incident(db, zone.id)
        if inc is not None:
            _log(db, inc, "DEESCALATED", new_state, result.score, "dropped below CRITICAL")
            inc.status = "RESOLVED"
            inc.resolved_at = now
            _log(db, inc, "RECOVERED", new_state, result.score, "zone recovered")
            changed = True
        zone.critical_since = None

    db.commit()
    return command_for(zone.state, zone.risk_score), changed


# ------------------------------------------------------------- acknowledge ---
def acknowledge(db: Session, incident_id: int, user: User) -> dict:
    """First-write-wins ack (TC7b/TC18a). Rejects unknown incident id (TC8c)."""
    inc = db.get(Incident, incident_id)
    if inc is None:
        raise KeyError("incident not found")

    # Conditional insert: the UNIQUE(incident_id) constraint means the second
    # concurrent ack fails, so exactly one is recorded.
    try:
        db.add(Acknowledgment(incident_id=incident_id, user_id=user.id))
        inc.acknowledged_at = datetime.utcnow()
        inc.acknowledged_by = user.id
        if inc.status == "OPEN":
            inc.status = "ACKNOWLEDGED"
        _log(db, inc, "ACKNOWLEDGED", inc.peak_state, inc.peak_score,
             "ack by %s" % user.username)
        db.commit()
        return {"acknowledged": True, "by": user.username, "incident_id": incident_id, "winner": True}
    except Exception:
        db.rollback()
        existing = (db.query(Acknowledgment)
                    .filter(Acknowledgment.incident_id == incident_id).first())
        by = existing.user.username if existing and existing.user else "another user"
        return {"acknowledged": True, "by": by, "incident_id": incident_id, "winner": False}


# --------------------------------------------------------- auto-escalation ---
def auto_escalate(db: Session) -> bool:
    """Escalate any CRITICAL incident that has stayed OPEN (unacknowledged) longer
    than ESCALATE_AFTER_S. Logged once per incident as AUTO_ESCALATED so it shows
    up in the timeline and the dashboard can raise a louder alert. Acknowledging
    the incident moves it out of OPEN, so it stops escalating."""
    cutoff = datetime.utcnow() - timedelta(seconds=settings.ESCALATE_AFTER_S)
    changed = False
    overdue = (db.query(Incident)
               .filter(Incident.status == "OPEN", Incident.peak_state == risk.CRITICAL,
                       Incident.created_at < cutoff)
               .all())
    for inc in overdue:
        already = (db.query(IncidentEvent)
                   .filter(IncidentEvent.incident_id == inc.id,
                           IncidentEvent.event_type == "AUTO_ESCALATED")
                   .first())
        if not already:
            _log(db, inc, "AUTO_ESCALATED", inc.peak_state, inc.peak_score,
                 "unacknowledged for over %ds — escalated" % int(settings.ESCALATE_AFTER_S))
            changed = True
    if changed:
        db.commit()
    return changed


def _zone_escalated(db: Session, zone_id: int) -> bool:
    """True if the zone has an OPEN (unacknowledged) incident past the deadline."""
    inc = _open_incident(db, zone_id)
    if inc is None or inc.status != "OPEN" or inc.peak_state != risk.CRITICAL:
        return False
    return inc.created_at < datetime.utcnow() - timedelta(seconds=settings.ESCALATE_AFTER_S)


# --------------------------------------------------------- offline sweeping ---
def mark_stale_offline(db: Session) -> bool:
    """Any zone that hasn't reported within OFFLINE_AFTER_S becomes OFFLINE,
    never a silent SAFE (TC4d/TC23a). Returns True if anything changed."""
    cutoff = datetime.utcnow() - timedelta(seconds=settings.OFFLINE_AFTER_S)
    changed = False
    for zone in db.query(Zone).all():
        if zone.last_seen is not None and zone.last_seen < cutoff and zone.state != risk.OFFLINE:
            zone.state = risk.OFFLINE
            changed = True
    if changed:
        db.commit()
    return changed


# ------------------------------------------------------------------ trend ----
def _risk_slope(db: Session, zone_id: int, window: int = 6) -> float:
    """Bonus 2: normalized slope of the last N risk scores (per reading)."""
    rows = (db.query(Reading.risk_score)
            .filter(Reading.zone_id == zone_id)
            .order_by(desc(Reading.ts)).limit(window).all())
    scores = [r[0] for r in rows][::-1]
    if len(scores) < 2:
        return 0.0
    # simple average step, normalized to 0..1 scale
    steps = [scores[i + 1] - scores[i] for i in range(len(scores) - 1)]
    return round((sum(steps) / len(steps)) / 100.0, 4)


def _trend_label(slope: float, state: str) -> str:
    if state in (risk.CRITICAL, risk.OFFLINE):
        return "critical" if state == risk.CRITICAL else "offline"
    if slope > 0.02:
        return "rising"        # Bonus 2: trending toward CRITICAL
    if slope < -0.02:
        return "falling"
    return "steady"


# --------------------------------------------------------------- snapshot ----
def build_snapshot(db: Session) -> dict:
    """Full state for the dashboard / WebSocket (TC12, TC25 consistency)."""
    zones = db.query(Zone).order_by(Zone.id).all()
    zstates = []
    for z in zones:
        online = z.state != risk.OFFLINE
        # recompute contributions from the latest reading for the "why" panel
        latest = (db.query(Reading).filter(Reading.zone_id == z.id)
                  .order_by(desc(Reading.ts)).first())
        contribs, hazards = {}, []
        if latest:
            r = risk.fuse(latest.fire_raw, latest.gas_raw, latest.water_raw, latest.motion_raw)
            contribs, hazards = r.contributions, r.hazard_types
            slope = _risk_slope(db, z.id)
            predicted = predictor.predict(r.fire_signal, r.gas_norm, r.water_norm,
                                          r.occupancy_factor, slope)
            trend = _trend_label(slope, z.state)
        else:
            predicted, trend = 0.0, "steady"

        zstates.append({
            "zone_key": z.zone_key, "name": z.name, "hazard_profile": z.hazard_profile,
            "state": z.state, "risk_score": round(z.risk_score, 1), "occupied": z.occupied,
            "online": online, "contributions": contribs, "hazard_types": hazards,
            "predicted_risk": predicted, "trend": trend,
            "escalated": _zone_escalated(db, z.id),
            "last_seen": z.last_seen.isoformat() + "Z" if z.last_seen else None,
        })

    return {
        "zones": zstates,
        "priority_queue": rank_zones(zones),
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }
