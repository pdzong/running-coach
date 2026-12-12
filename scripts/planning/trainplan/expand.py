"""Expand a week spec into dated, measured workouts.

Spec: {"name", "paces", "zones", "easy_minutes": [lo, hi], "weeks": [{"start", "target_km", "days": {day: entry | [entries]}}]}
Entry: {"t": template, ...params, "auto": bool, "note": str}. Easy runs are prescribed by time; an easy entry
with "km" is converted to minutes, and "auto" easy runs share whatever the fixed sessions leave of target_km.
"""

from __future__ import annotations

import copy
from datetime import date, timedelta

from .measure import extra_km, flatten, measure, week_metrics
from .paces import mid, pace_table
from .workouts import make

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
ENTRY_META = ("t", "auto", "note")
DEFAULT_EASY_MINUTES = (35, 70)


def easy_minutes(km: float, paces: dict, bounds=DEFAULT_EASY_MINUTES) -> int:
    """Convert easy km to minutes at the middle easy pace, rounded to 5 and clamped to bounds."""
    lo, hi = bounds
    return int(max(lo, min(hi, 5 * round(km * mid(paces, "easy") / 60 / 5))))


def day_entries(days: dict, day: str) -> list[dict]:
    entries = days.get(day) or [{"t": "rest"}]
    return [entries] if isinstance(entries, dict) else list(entries)


def build_workout(entry: dict, paces: dict, bounds) -> dict:
    params = {k: v for k, v in entry.items() if k not in ENTRY_META}
    if entry["t"] == "easy" and "km" in params:
        params["minutes"] = easy_minutes(params.pop("km"), paces, bounds)
    out = make(entry["t"], params)
    out["template"], out["params"] = entry["t"], params
    if entry.get("note"):
        out["note"] = entry["note"]
    return out


def check_paces(workouts: list[dict], paces: dict) -> None:
    missing = {item["int"] for w in workouts for item, _ in flatten(w["steps"])} - set(paces)
    if missing:
        raise ValueError(f"no pace defined for intensities: {', '.join(sorted(missing))}")


def expand_week(week: dict, paces: dict, bounds=DEFAULT_EASY_MINUTES) -> dict:
    start = date.fromisoformat(week["start"])
    workouts, auto = [], []
    for index, day in enumerate(DAYS):
        for entry in day_entries(week["days"], day):
            w = build_workout(entry, paces, bounds)
            w.update({"date": (start + timedelta(days=index)).isoformat(), "day": day})
            workouts.append(w)
            if entry.get("auto"):
                if entry["t"] != "easy":
                    raise ValueError(f"{w['date']}: only easy runs can be auto-sized")
                auto.append(w)
    check_paces(workouts, paces)
    for w in workouts:
        measure(w, paces)
    if auto:
        fixed = sum(w["km"] for w in workouts if not any(w is a for a in auto))
        share = (week["target_km"] - fixed) / len(auto)
        for w in auto:
            minutes = easy_minutes(share - extra_km(w), paces, bounds)
            w["params"]["minutes"] = minutes
            rebuilt = make("easy", w["params"])
            w["title"], w["steps"] = rebuilt["title"], rebuilt["steps"]
            measure(w, paces)
    out = {k: copy.deepcopy(v) for k, v in week.items() if k != "days"}
    out["workouts"] = workouts
    out["metrics"] = week_metrics(workouts)
    return out


def expand(spec: dict) -> dict:
    paces = pace_table(spec["paces"])
    bounds = tuple(spec.get("easy_minutes", DEFAULT_EASY_MINUTES))
    plan = {k: copy.deepcopy(v) for k, v in spec.items() if k != "weeks"}
    plan.setdefault("zones", {})
    plan["weeks"] = [expand_week(week, paces, bounds) for week in spec["weeks"]]
    return plan
