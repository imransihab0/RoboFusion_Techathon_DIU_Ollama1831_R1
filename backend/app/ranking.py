"""Priority ranking — deciding which CRITICAL zone to check FIRST (TC12b, TC22).

When several zones are CRITICAL at once, security staff need a single ordered
list. We rank by, in order:
    1. risk_score            (higher first)
    2. occupancy             (an occupied zone endangers people => go first)
    3. time in CRITICAL      (older = has been dangerous longer => go first)

Every ranked entry carries a plain-English `reason` so the dashboard can show
*why* each zone sits where it does (TC12c). The ordering is deterministic — the
same set of zones always produces the same order (TC23b).
"""
from __future__ import annotations

from datetime import datetime
from typing import List

from .risk import CRITICAL


def _sort_key(z):
    # critical_since older => larger "age", so negate to sort ascending time -> higher rank
    age = 0.0
    if z.critical_since is not None:
        age = (datetime.utcnow() - z.critical_since).total_seconds()
    return (round(z.risk_score, 1), 1 if z.occupied else 0, age)


def rank_zones(zones) -> List[dict]:
    """Return the ordered priority queue of currently-CRITICAL zones."""
    critical = [z for z in zones if z.state == CRITICAL]
    critical.sort(key=_sort_key, reverse=True)

    ranked = []
    for i, z in enumerate(critical, start=1):
        bits = [f"risk {z.risk_score:.0f}"]
        bits.append("occupied" if z.occupied else "unoccupied")
        if z.critical_since is not None:
            secs = int((datetime.utcnow() - z.critical_since).total_seconds())
            bits.append(f"critical for {secs}s")
        ranked.append({
            "rank": i,
            "zone_key": z.zone_key,
            "name": z.name,
            "risk_score": round(z.risk_score, 1),
            "occupied": z.occupied,
            "critical_since": z.critical_since.isoformat() + "Z" if z.critical_since else None,
            "reason": "Ranked #%d — %s" % (i, ", ".join(bits)),
        })
    return ranked
