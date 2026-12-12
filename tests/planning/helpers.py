"""Shared fixtures for planning tests: a synthetic season with generic paces (no personal data)."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

PLANNING = Path(__file__).resolve().parents[2] / "scripts" / "planning"
sys.path.insert(0, str(PLANNING))

PUBLIC_METHODS = [PLANNING / "methods"]

PACES = {
    "easy": ["5:30", "6:00"], "jog": ["6:15", "6:50"], "steady": ["5:05", "5:20"], "iiz": ["4:50", "5:00"],
    "subthreshold": ["4:35", "4:45"], "marathon": ["4:45", "4:55"], "half": ["4:30", "4:35"], "threshold": ["4:22", "4:30"],
    "tenk": ["4:12", "4:18"], "fivek": ["4:02", "4:08"], "vo2": ["4:05", "4:15"], "rep": ["3:50", "3:58"],
    "float": ["4:45", "5:00"], "strides": ["3:40", "4:00"], "hills": ["5:10", "5:40"], "hills_hard": ["5:00", "5:30"],
}
ZONES = {k: [1, 2] for k in PACES}

SEASON = {
    "name": "Test season",
    "start": "2027-01-04",
    "end": "2027-05-30",
    "peak_km": 70,
    "races": [
        {"date": "2027-03-28", "name": "Test 10K", "priority": "B", "km": 10, "intensity": "tenk"},
        {"date": "2027-05-02", "name": "Test Half", "priority": "A", "km": 21.1, "intensity": "half"},
    ],
    "paces": PACES,
    "zones": ZONES,
    "weeks": {},
}


def season(**changes) -> dict:
    out = copy.deepcopy(SEASON)
    out.update(changes)
    return out
