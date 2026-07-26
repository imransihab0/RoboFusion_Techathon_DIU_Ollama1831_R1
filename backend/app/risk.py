"""The Risk Fusion Formula (Section 13) — computed SERVER-SIDE only.

    risk_score(zone) =
          W_FIRE  * fire_signal        (0 or 1, debounced)
        + W_GAS   * gas_level_norm     (0.0 .. 1.0)
        + W_WATER * water_level_norm   (0.0 .. 1.0)
        + W_OCC   * occupancy_factor   (0.0 .. 1.0)

    W_FIRE=40, W_GAS=25, W_WATER=20, W_OCC=15  (sum to 100 => score in 0..100)

    SAFE      : score < 30
    WARNING   : 30 <= score < 65
    CRITICAL  : score >= 65

Why these weights (also in the PDF's justification, TC30):
  * Fire is weighted highest — in a lab full of electronics it escalates
    fastest and does the most damage, so a confirmed flame alone (40) already
    lifts a zone into WARNING and any second hazard tips it to CRITICAL.
  * Gas is next: soldering fumes / battery off-gassing precede or accompany fire.
  * Water/flood matters most in the Server Room (high asset value) but is
    slower-moving, so it sits below gas.
  * Occupancy is lowest on its own (an empty hazardous zone is still dangerous
    to responders) but it is the key *tie-breaker between zones* in ranking.py.

The node never sends a score or a state — only raw numbers. This module is the
only place a score is produced (TC6a).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

from .config import settings

SAFE, WARNING, CRITICAL, OFFLINE = "SAFE", "WARNING", "CRITICAL", "OFFLINE"


def _clamp01(x: float) -> float:
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def normalize_gas(gas_raw: int) -> float:
    """Map raw ADC to 0..1 using the datasheet-ish range, not the raw ADC (TC2)."""
    span = settings.GAS_MAX_ADC - settings.GAS_BASELINE_ADC
    return _clamp01((gas_raw - settings.GAS_BASELINE_ADC) / span)


def normalize_water(water_raw: int) -> float:
    span = settings.WATER_MAX_ADC - settings.WATER_DRY_ADC
    return _clamp01((water_raw - settings.WATER_DRY_ADC) / span)


@dataclass
class FusionResult:
    score: float
    state: str
    fire_signal: int
    gas_norm: float
    water_norm: float
    occupancy_factor: float
    contributions: dict          # per-hazard points, for the dashboard "why"
    hazard_types: List[str]      # which hazards are meaningfully active


def classify(score: float) -> str:
    if score >= settings.CRITICAL_AT:
        return CRITICAL
    if score >= settings.WARNING_AT:
        return WARNING
    return SAFE


def fuse(fire_raw: int, gas_raw: int, water_raw: int, motion_raw: int) -> FusionResult:
    """Combine the four raw signals into one score + state (TC6a, TC6c)."""
    fire_signal = 1 if fire_raw >= 1 else 0
    gas_norm = normalize_gas(gas_raw)
    water_norm = normalize_water(water_raw)
    occ = 1.0 if motion_raw >= 1 else 0.0

    c_fire = settings.W_FIRE * fire_signal
    c_gas = settings.W_GAS * gas_norm
    c_water = settings.W_WATER * water_norm
    c_occ = settings.W_OCC * occ
    score = round(c_fire + c_gas + c_water + c_occ, 1)

    # A hazard "counts" once it contributes a non-trivial share of a WARNING.
    hazards: List[str] = []
    if fire_signal:
        hazards.append("fire")
    if c_gas >= 8:
        hazards.append("gas")
    if c_water >= 8:
        hazards.append("water")

    return FusionResult(
        score=score,
        state=classify(score),
        fire_signal=fire_signal,
        gas_norm=round(gas_norm, 3),
        water_norm=round(water_norm, 3),
        occupancy_factor=occ,
        contributions={
            "fire": round(c_fire, 1),
            "gas": round(c_gas, 1),
            "water": round(c_water, 1),
            "occupancy": round(c_occ, 1),
        },
        hazard_types=hazards,
    )


def validate_raw(fire_raw, gas_raw, water_raw, motion_raw) -> Tuple[bool, str]:
    """Reject impossible / out-of-range values instead of feeding them to the
    formula (TC6b, TC23f). Returns (ok, error_message)."""
    def _int(v):
        if isinstance(v, bool):
            return None
        return v if isinstance(v, int) else None

    if _int(fire_raw) is None or fire_raw not in (0, 1):
        return False, "fire_raw must be 0 or 1"
    if _int(gas_raw) is None or not (0 <= gas_raw <= 4095):
        return False, "gas_raw out of ADC range 0..4095"
    if _int(water_raw) is None or not (0 <= water_raw <= 4095):
        return False, "water_raw out of ADC range 0..4095 (negative/impossible rejected)"
    if _int(motion_raw) is None or motion_raw not in (0, 1):
        return False, "motion_raw must be 0 or 1"
    return True, ""
