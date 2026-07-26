"""ORM models — the normalized schema for Section D (Test Case 17).

Tables are deliberately separated by responsibility:
  Zones        -> what areas exist and their live state
  Sensors      -> which physical sensors belong to each zone
  Readings     -> the raw sensor history (append-only)
  Incidents    -> the derived "something happened" records
  IncidentEvents -> one row per state transition => a free timeline (TC14/TC22)
  Acknowledgments -> who ack'd which incident and when (first-write-wins, TC7b)
  Users        -> dashboard users + their role for RBAC (TC13)

Every relationship uses an explicit foreign key; deleting a zone that still has
incidents is blocked by ON DELETE RESTRICT (TC18b).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean, Column, DateTime, Float, ForeignKey, Index, Integer, String,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.utcnow()


class Zone(Base):
    __tablename__ = "zones"

    id = Column(Integer, primary_key=True)
    zone_key = Column(String, unique=True, nullable=False, index=True)  # e.g. "iot_lab"
    name = Column(String, nullable=False)                                # "IoT Lab"
    hazard_profile = Column(String, nullable=False, default="")
    api_key = Column(String, nullable=False)          # per-zone auth (TC10a)

    # Live/derived state — always re-computable from Readings + Incidents (TC9a).
    state = Column(String, nullable=False, default="SAFE")   # SAFE/WARNING/CRITICAL/OFFLINE
    risk_score = Column(Float, nullable=False, default=0.0)
    occupied = Column(Boolean, nullable=False, default=False)
    last_seen = Column(DateTime, nullable=True)
    critical_since = Column(DateTime, nullable=True)  # for priority tie-break

    sensors = relationship("Sensor", back_populates="zone", cascade="all, delete-orphan")
    readings = relationship("Reading", back_populates="zone")
    incidents = relationship("Incident", back_populates="zone")


class Sensor(Base):
    __tablename__ = "sensors"

    id = Column(Integer, primary_key=True)
    zone_id = Column(Integer, ForeignKey("zones.id", ondelete="RESTRICT"), nullable=False)
    kind = Column(String, nullable=False)   # fire / gas / water / pir
    model = Column(String, nullable=False, default="")
    online = Column(Boolean, nullable=False, default=True)

    zone = relationship("Zone", back_populates="sensors")


class Reading(Base):
    __tablename__ = "readings"

    id = Column(Integer, primary_key=True)
    zone_id = Column(Integer, ForeignKey("zones.id", ondelete="RESTRICT"), nullable=False, index=True)
    seq = Column(Integer, nullable=False)     # node sequence number (dedup, TC6d)
    ts = Column(DateTime, nullable=False, default=utcnow, index=True)

    # Raw values exactly as the node sent them — the backend, not the node,
    # turns these into a score (TC6a).
    fire_raw = Column(Integer, nullable=False, default=0)     # debounced flame 0/1
    gas_raw = Column(Integer, nullable=False, default=0)      # ADC 0..4095
    water_raw = Column(Integer, nullable=False, default=0)    # ADC 0..4095
    motion_raw = Column(Integer, nullable=False, default=0)   # PIR 0/1

    # Derived, stored for audit/replay.
    risk_score = Column(Float, nullable=False, default=0.0)
    state = Column(String, nullable=False, default="SAFE")

    zone = relationship("Zone", back_populates="readings")

    __table_args__ = (
        UniqueConstraint("zone_id", "seq", name="uq_zone_seq"),  # hard dedup guard (TC6d)
    )


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True)
    zone_id = Column(Integer, ForeignKey("zones.id", ondelete="RESTRICT"), nullable=False, index=True)
    hazard_types = Column(String, nullable=False, default="")   # "fire,gas"
    status = Column(String, nullable=False, default="OPEN")     # OPEN/ACKNOWLEDGED/RESOLVED
    peak_score = Column(Float, nullable=False, default=0.0)
    peak_state = Column(String, nullable=False, default="CRITICAL")
    source = Column(String, nullable=False, default="sensor")   # sensor / manual_override / nl_report

    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    acknowledged_at = Column(DateTime, nullable=True)
    acknowledged_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at = Column(DateTime, nullable=True)

    zone = relationship("Zone", back_populates="incidents")
    events = relationship("IncidentEvent", back_populates="incident",
                          cascade="all, delete-orphan", order_by="IncidentEvent.created_at")
    ack = relationship("Acknowledgment", back_populates="incident", uselist=False,
                       cascade="all, delete-orphan")

    __table_args__ = (
        # The single biggest win for "all CRITICAL incidents in the last 24h" (TC19).
        Index("ix_incidents_status_created", "status", "created_at"),
    )


class IncidentEvent(Base):
    """One row per transition => a complete, replayable timeline (TC14b/TC22)."""
    __tablename__ = "incident_events"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String, nullable=False)   # TRIGGERED/ESCALATED/DEESCALATED/ACKNOWLEDGED/RECOVERED/OVERRIDE
    state = Column(String, nullable=False, default="")
    risk_score = Column(Float, nullable=False, default=0.0)
    note = Column(String, nullable=False, default="")
    created_at = Column(DateTime, nullable=False, default=utcnow)

    incident = relationship("Incident", back_populates="events")


class Acknowledgment(Base):
    """Exactly one ack per incident is enforced by the unique constraint (TC7b)."""
    __tablename__ = "acknowledgments"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id", ondelete="CASCADE"),
                         nullable=False, unique=True)   # <= one ack wins
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    incident = relationship("Incident", back_populates="ack")
    user = relationship("User")


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False, default="staff")   # staff / admin (TC13)
    created_at = Column(DateTime, nullable=False, default=utcnow)
