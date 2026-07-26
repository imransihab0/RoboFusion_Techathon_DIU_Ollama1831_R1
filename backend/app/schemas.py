"""Pydantic request/response models (also serve as the API contract, TC8/TC28)."""
from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class Reading(BaseModel):
    """Raw payload a zone node POSTs to /api/ingest."""
    seq: int = Field(..., description="monotonic sequence number from the node (dedup)")
    fire_raw: int = Field(..., description="debounced flame, 0 or 1")
    gas_raw: int = Field(..., description="gas ADC 0..4095")
    water_raw: int = Field(..., description="water-level ADC 0..4095")
    motion_raw: int = Field(..., description="PIR 0 or 1")
    fire_online: bool = True
    gas_online: bool = True
    water_online: bool = True
    pir_online: bool = True


class Command(BaseModel):
    """Actuation command the backend returns to the node in the SAME response
    so CRITICAL response happens within ~1s (TC5a)."""
    state: str
    risk_score: float
    buzzer: bool
    relay: bool           # simulated power cutoff
    led: str              # green / yellow / red / off


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    username: str


class ZoneState(BaseModel):
    zone_key: str
    name: str
    hazard_profile: str
    state: str
    risk_score: float
    occupied: bool
    online: bool
    contributions: Dict[str, float] = {}
    hazard_types: List[str] = []
    predicted_risk: Optional[float] = None
    trend: Optional[str] = None
    last_seen: Optional[str] = None


class Snapshot(BaseModel):
    zones: List[ZoneState]
    priority_queue: List[dict]
    generated_at: str


class NLReport(BaseModel):
    text: str = Field(..., description="free-text note from staff, e.g. 'smell of gas near IoT bench'")


class NLReportResult(BaseModel):
    understood: bool
    zone_key: Optional[str]
    hazard_type: Optional[str]
    severity: Optional[str]
    reply: str
    incident_id: Optional[int] = None
