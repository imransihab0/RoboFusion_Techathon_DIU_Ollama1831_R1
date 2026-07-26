"""Tiny shared runtime state (process start time, for health/uptime)."""
from __future__ import annotations

from datetime import datetime


class Runtime:
    started_at: datetime = datetime.utcnow()


runtime = Runtime()
