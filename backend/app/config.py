"""Central configuration for the SCS-RG backend.

All tunable numbers (risk-fusion weights, thresholds, debounce windows,
normalization ranges) live here so the whole system has ONE source of truth.
The risk-fusion weights below are the numbers documented in Section 13 of the
case and re-explained in docs/SYSTEM_DOCUMENTATION.md.
"""
from __future__ import annotations

import os


class Settings:
    # --- Storage ---
    DB_PATH: str = os.getenv("SCSRG_DB", os.path.join(os.path.dirname(__file__), "..", "scsrg.db"))
    DATABASE_URL: str = f"sqlite:///{os.path.abspath(DB_PATH)}"

    # --- Auth ---
    JWT_SECRET: str = os.getenv("SCSRG_JWT_SECRET", "robofusion-scsrg-ollama1831-dev-secret")
    JWT_ALG: str = "HS256"
    JWT_TTL_MIN: int = 720  # dashboard sessions last 12h

    # --- Risk-fusion weights (Section 13). They sum to 100 => score is 0..100. ---
    W_FIRE: float = 40.0
    W_GAS: float = 25.0
    W_WATER: float = 20.0
    W_OCC: float = 15.0

    # --- Classification thresholds (Section 13) ---
    WARNING_AT: float = 30.0   # score >= 30 -> WARNING
    CRITICAL_AT: float = 65.0  # score >= 65 -> CRITICAL

    # --- Sensor normalization ranges (ADC 0..4095 on ESP32) ---
    GAS_BASELINE_ADC: int = 300     # clean-air reading; below this => ~0 contribution
    GAS_MAX_ADC: int = 3500         # datasheet-ish "dangerous" ceiling
    WATER_DRY_ADC: int = 80         # dry sensor floor
    WATER_MAX_ADC: int = 3000       # fully submerged ceiling

    # --- Timing / debounce (backend side) ---
    DEDUP_WINDOW_S: float = 5.0     # duplicate (zone, seq) inside this window is ignored (TC6d)
    OFFLINE_AFTER_S: float = 12.0   # no reading for this long => zone OFFLINE (TC4d / TC23a)
    RECOVERY_DECAY_S: float = 4.0   # informational: how long the node decays flame (TC1d)
    FLIP_DEBOUNCE_S: float = 6.0    # a zone that recovers then re-fires inside this window
                                    # re-uses the open incident instead of spamming (TC7c)
    ESCALATE_AFTER_S: float = float(os.getenv("SCSRG_ESCALATE_AFTER_S", "20"))
                                    # a CRITICAL incident left UNACKNOWLEDGED this long is
                                    # auto-escalated (louder alert on the dashboard)

    # --- Priority ranking ---
    # When several zones are CRITICAL at once we rank by risk, then occupancy,
    # then how long they've been critical (older = more urgent). See ranking.py.
    OCCUPANCY_TIEBREAK: float = 5.0

    CORS_ORIGINS = ["*"]  # dashboard is served separately in dev


settings = Settings()
