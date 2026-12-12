"""Exports: readable step text, Polar PHASED target payloads (never uploaded here), CSV, plan summaries."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

from .measure import FAST
from .paces import fmt_dist, fmt_dur, fmt_pace, pace_table


def describe(workout: dict, paces_raw: dict) -> list[str]:
    paces = pace_table(paces_raw)
    lines: list[str] = []

    def target(item):
        lo, hi = paces[item["int"]]
        return f"{fmt_pace(lo)}-{fmt_pace(hi)}/km"

    def render(steps, indent=""):
        for item in steps:
            if "repeat" in item:
                lines.append(f"{indent}{item['repeat']} x:")
                render(item["steps"], indent + "  ")
                continue
            goal = fmt_dist(item["dist"]) if "dist" in item else fmt_dur(item["dur"])
            if item["int"] == "easy" and "dur" in item:
                lines.append(f"{indent}{goal} {item['name']} @ RPE 1-4 (orientacyjnie {target(item)})")
            else:
                lines.append(f"{indent}{goal} {item['name']} @ {target(item)}")

    render(workout["steps"])
    return lines


def polar_phases(steps: list[dict], zones: dict) -> list[dict]:
    phases = []
    for item in steps:
        if "repeat" in item:
            phases.append({"phaseType": "REPEAT", "repeatCount": item["repeat"], "phases": polar_phases(item["steps"], zones)})
            continue
        lower, upper = zones.get(item["int"], [1, 2])
        seconds = item.get("dur", 0)
        phases.append({
            "phaseType": "PHASE", "name": item["name"][:20],
            "goalType": "DISTANCE" if "dist" in item else "DURATION",
            "distance": item.get("dist", 0),
            "duration": f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}",
            "intensityType": "SPEED_ZONES", "lowerZone": lower, "upperZone": upper,
            "phaseChangeType": "AUTOMATIC",
        })
    return phases


def polar_payload(workout: dict, plan: dict) -> dict | None:
    if workout["kind"] in ("rest", "gym"):
        return None
    minutes = workout["minutes"]
    return {
        "name": workout["title"][:45],
        "description": "\n".join([workout.get("description", "")] + workout["structure"])[:500],
        "type": "PHASED",
        "datetime": f"{workout['date']}T08:00:00.000",
        "exerciseTargets": [{
            "sportId": 1, "distance": 0, "duration": f"{minutes // 60:02d}:{minutes % 60:02d}:00",
            "phases": polar_phases(workout["steps"], plan.get("zones", {})),
        }],
    }


def add_structure(plan: dict) -> None:
    for week in plan["weeks"]:
        for workout in week["workouts"]:
            workout["structure"] = describe(workout, plan["paces"])


def write_exports(plan: dict, out_dir: Path) -> None:
    """plan.json, plan.csv and polar/*.json under out_dir. Nothing is uploaded."""
    out_dir.mkdir(parents=True, exist_ok=True)
    polar_dir = out_dir / "polar"
    if polar_dir.exists():
        shutil.rmtree(polar_dir)
    polar_dir.mkdir()
    rows = []
    for week in plan["weeks"]:
        for workout in week["workouts"]:
            payload = polar_payload(workout, plan)
            if payload:
                (polar_dir / f"{workout['date']}-{workout['template']}.json").write_text(
                    json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            if workout["kind"] != "rest":
                minutes = workout["params"]["minutes"] if workout["kind"] == "easy" else workout["minutes"]
                rows.append([workout["date"], week["phase"], workout["title"], workout["km"], minutes,
                             workout.get("description", ""), " | ".join(workout["structure"])])
    with (out_dir / "plan.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "phase", "title", "km", "minutes", "description", "structure"])
        writer.writerows(rows)
    (out_dir / "plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")


def summarize(plan: dict) -> dict:
    """Season totals used to compare methods side by side."""
    weeks = plan["weeks"]
    by_int: dict[str, float] = {}
    for week in weeks:
        for k, v in week["metrics"]["km_by_int"].items():
            by_int[k] = by_int.get(k, 0) + v
    km = sum(w["metrics"]["km"] for w in weeks)
    quality_weeks = [w for w in weeks if w["metrics"]["quality"]]
    return {
        "km": round(km),
        "peak_km": max(w["metrics"]["km"] for w in weeks),
        "hours": round(sum(w["metrics"]["minutes"] for w in weeks) / 60, 1),
        "quality_per_week": round(sum(w["metrics"]["quality"] for w in weeks) / len(weeks), 1),
        "longest_km": max(w["metrics"]["long_km"] for w in weeks),
        "fast_km": round(sum(v for k, v in by_int.items() if k in FAST)),
        "threshold_km": round(by_int.get("threshold", 0)),
        "subthreshold_km": round(by_int.get("subthreshold", 0)),
        "race_pace_km": round(by_int.get("half", 0)),
        "vo2_km": round(sum(by_int.get(k, 0) for k in ("vo2", "fivek", "rep", "hills_hard", "tenk"))),
        "steady_km": round(sum(by_int.get(k, 0) for k in ("steady", "iiz", "marathon", "float", "hills"))),
        "fast_share": round(sum(v for k, v in by_int.items() if k in FAST) / km, 3) if km else 0,
        "weeks_with_quality": len(quality_weeks),
    }
