"""Distance, duration and intensity accounting for workouts and weeks."""

from __future__ import annotations

from .paces import mid

# Work at threshold pace or faster.
FAST = frozenset({"threshold", "half", "tenk", "fivek", "vo2", "rep", "hills_hard"})
# Sustained work between easy and threshold.
STEADY = frozenset({"steady", "iiz", "marathon", "float", "hills", "subthreshold"})
RUN_KINDS = frozenset({"easy", "long", "quality", "race"})
# A long run with at least this many km at threshold pace or faster counts as a quality session.
QUALITY_LONG_FAST_KM = 2.0


def flatten(steps: list[dict], times: int = 1):
    """Yield (step, repetitions) for every leaf step."""
    for item in steps:
        if "repeat" in item:
            yield from flatten(item["steps"], times * item["repeat"])
        else:
            yield item, times


def intensities(steps: list[dict]) -> set[str]:
    return {item["int"] for item, _ in flatten(steps)}


def measure(workout: dict, paces: dict) -> dict:
    """Add km, minutes and km per intensity, using the middle of each pace range."""
    km_by: dict[str, float] = {}
    total_m = total_s = 0.0
    for item, times in flatten(workout["steps"]):
        pace = mid(paces, item["int"])
        dist = item.get("dist") or item["dur"] / pace * 1000
        dur = item.get("dur") or item["dist"] / 1000 * pace
        total_m += dist * times
        total_s += dur * times
        km_by[item["int"]] = km_by.get(item["int"], 0) + dist * times / 1000
    workout["km"] = round(total_m / 1000, 1)
    workout["minutes"] = round(total_s / 60) if workout["steps"] else workout.get("duration_min", 0)
    workout["km_by_int"] = {k: round(v, 2) for k, v in km_by.items()}
    return workout


def fast_km(workout: dict) -> float:
    return sum(v for k, v in workout["km_by_int"].items() if k in FAST)


def is_quality(workout: dict) -> bool:
    if workout["kind"] in ("quality", "race"):
        return True
    return workout["kind"] == "long" and fast_km(workout) >= QUALITY_LONG_FAST_KM


def extra_km(workout: dict) -> float:
    """Distance an easy run adds on top of its base (timed) step, e.g. strides."""
    return sum(item.get("dist", 0) * n for item, n in flatten(workout["steps"]) if item.get("role") != "base") / 1000


def week_metrics(workouts: list[dict]) -> dict:
    runs = [w for w in workouts if w["kind"] in RUN_KINDS]
    by_int: dict[str, float] = {}
    for w in runs:
        for k, v in w["km_by_int"].items():
            by_int[k] = by_int.get(k, 0) + v
    km = sum(w["km"] for w in runs)
    return {
        "km": round(km, 1),
        "runs": len(runs),
        "minutes": sum(w["minutes"] for w in runs),
        "quality": sum(1 for w in runs if is_quality(w)),
        "long_km": max((w["km"] for w in runs if w["kind"] == "long"), default=0),
        "fast_km": round(sum(v for k, v in by_int.items() if k in FAST), 1),
        "steady_km": round(sum(v for k, v in by_int.items() if k in STEADY), 1),
        "gym": sum(1 for w in workouts if w["kind"] == "gym"),
        "km_by_int": {k: round(v, 1) for k, v in sorted(by_int.items())},
    }
