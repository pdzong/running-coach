"""2027 rolling training harness: build, inspect (1-2 week focus + full-season peek), and adapt plans.

  py -3 scripts/planning/harness.py show [--weeks 2 | --all | --week YYYY-MM-DD | --from YYYY-MM-DD]
  py -3 scripts/planning/harness.py build [--season PATH] [--adjustments PATH]
  py -3 scripts/planning/harness.py adapt skip YYYY-MM-DD --reason "..."
  py -3 scripts/planning/harness.py adapt move FROM_DATE TO_DATE --reason "..."
  py -3 scripts/planning/harness.py adapt weather YYYY-MM-DD snow|ice|heat|wind --reason "..."
  py -3 scripts/planning/harness.py adapt deload WEEK_DATE --reason "..."
  py -3 scripts/planning/harness.py adapt disruption START_DATE DAYS --severity mild|moderate|heavy --reason "..."
  py -3 scripts/planning/harness.py adjustments [--undo ID]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from trainplan.adapt import apply_adjustments  # noqa: E402
from trainplan.expand import expand  # noqa: E402
from trainplan.export import add_structure, write_exports  # noqa: E402
from trainplan.generator import generate  # noqa: E402
from trainplan.layout import monday  # noqa: E402
from trainplan.method import load_method  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "data" / "plan"
DEFAULT_SEASON = ROOT / "athlete" / "plan" / "season-2027-spring.json"
DEFAULT_ADJUSTMENTS = ROOT / "athlete" / "plan" / "adjustments.json"


def load_json(path: Path, default=None):
    if not path.exists():
        if default is not None:
            return default
        raise SystemExit(f"Missing file: {path}")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_plan(season_path: Path, adjustments_path: Path | None, write: bool = True) -> tuple[dict, dict]:
    season = load_json(season_path)
    method = load_method(season.get("method"))
    spec = generate(season, method)
    adj_data = load_json(adjustments_path, default={"adjustments": []}) if adjustments_path else {"adjustments": []}
    adjustments = adj_data.get("adjustments", [])
    if adjustments:
        spec = apply_adjustments(spec, adjustments)
    plan = expand(spec)
    add_structure(plan)
    plan["adjustments_count"] = len(adjustments)
    if write:
        spec_path = season_path.with_name(season_path.stem + "-spec.json")
        save_json(spec_path, spec)
        write_exports(plan, OUT_DIR)
    return spec, plan


def print_week_detail(week: dict) -> None:
    m = week["metrics"]
    print(f"\n=== Week of {week['start']} | {week['label']} ({week['phase']}) ===")
    print(f"Signpost: ~{m['km']:.1f} km | {m['runs']} runs | {m['quality']} Q | long {m['long_km']:.1f} km | fast {m['fast_km']:.1f} km | gym {m['gym']}")
    print(f"Focus: {week['focus']}")
    for w in week["workouts"]:
        if w["kind"] == "rest":
            print(f"  {w['date']} {w['day']:3}  REST")
            continue
        if w["kind"] == "gym":
            note = w.get("note") or w.get("description") or ""
            print(f"  {w['date']} {w['day']:3}  {w['title']} ({w['minutes']}') — {note}")
            continue
        extra = f"  [{w['note']}]" if w.get("note") else ""
        print(f"  {w['date']} {w['day']:3}  {w['title']}  (~{w['km']:.1f} km, {w['minutes']}'){extra}")
        for line in w.get("structure", []):
            print(f"                  {line}")
    adj_notes = [d for d in week.get("decisions", []) if d.startswith("[A-")]
    if adj_notes:
        print("  Adjustments applied:")
        for d in adj_notes:
            print(f"    * {d}")


def print_season_table(plan: dict, highlight_starts: set[str] | None = None) -> None:
    print(f"\n{'week':10} {'phase':10} {'~km':>5} {'runs':>4} {'Q':>2} {'long':>5} {'fast':>5}  label")
    for week in plan["weeks"]:
        m = week["metrics"]
        mark = "*" if highlight_starts and week["start"] in highlight_starts else " "
        print(
            f"{mark}{week['start']:10} {week['phase']:10} {m['km']:5.1f} {m['runs']:4} {m['quality']:2} "
            f"{m['long_km']:5.1f} {m['fast_km']:5.1f}  {week['label']}"
        )


def cmd_build(args) -> None:
    _, plan = build_plan(args.season, args.adjustments, write=True)
    print(f"Built {plan['name']} (method: {plan['method']}, adjustments: {plan['adjustments_count']})")
    print_season_table(plan)
    print(f"\nWrote {OUT_DIR / 'plan.json'}, plan.csv, polar/ ({sum(1 for _ in (OUT_DIR / 'polar').glob('*.json'))} Polar payloads)")


def cmd_show(args) -> None:
    _, plan = build_plan(args.season, args.adjustments, write=False)
    weeks = plan["weeks"]
    if args.week:
        wk_start = monday(date.fromisoformat(args.week)).isoformat()
        match = [w for w in weeks if w["start"] == wk_start]
        if not match:
            raise SystemExit(f"No week starting {wk_start} in plan.")
        print_week_detail(match[0])
        return
    if args.all:
        print(f"{plan['name']} (method: {plan['method']}, adjustments: {plan['adjustments_count']})")
        print_season_table(plan)
        return

    anchor = monday(date.fromisoformat(args.from_date) if args.from_date else date.today()).isoformat()
    upcoming = [w for w in weeks if w["start"] >= anchor]
    window = upcoming[: args.weeks] if upcoming else weeks[: args.weeks]
    print(f"{plan['name']} — Active {len(window)}-week rolling window (method: {plan['method']}, adjustments: {plan['adjustments_count']})")
    for w in window:
        print_week_detail(w)
    print("\n--- Season lookahead (peek ahead; '*' = active window) ---")
    print_season_table(plan, highlight_starts={w["start"] for w in window})


def _next_id(adjustments: list[dict]) -> str:
    nums = []
    for a in adjustments:
        raw = str(a.get("id", ""))
        if raw.startswith("A-") and raw[2:].isdigit():
            nums.append(int(raw[2:]))
    return f"A-{max(nums, default=0) + 1:02d}"


def cmd_adapt(args) -> None:
    data = load_json(args.adjustments, default={"adjustments": []})
    items = data.setdefault("adjustments", [])
    adj: dict = {"id": _next_id(items), "created": date.today().isoformat(), "type": args.action, "reason": args.reason}
    if args.action == "skip":
        adj["date"] = args.date
    elif args.action == "move":
        adj["from"] = args.from_date
        adj["to"] = args.to_date
    elif args.action == "weather":
        adj["date"] = args.date
        adj["condition"] = args.condition
    elif args.action == "deload":
        adj["week"] = monday(date.fromisoformat(args.week)).isoformat()
    elif args.action == "disruption":
        adj["start"] = args.start
        adj["days"] = args.days
        adj["severity"] = args.severity
    items.append(adj)
    save_json(args.adjustments, data)
    _, plan = build_plan(args.season, args.adjustments, write=True)
    print(f"Recorded {adj['id']} ({adj['type']}) in {args.adjustments} and rebuilt plan.")
    anchor_date = adj.get("date") or adj.get("from") or adj.get("week") or adj.get("start")
    anchor = monday(date.fromisoformat(anchor_date)).isoformat()
    window = [w for w in plan["weeks"] if w["start"] >= anchor][:2]
    for w in window:
        print_week_detail(w)


def cmd_adjustments(args) -> None:
    data = load_json(args.adjustments, default={"adjustments": []})
    items = data.get("adjustments", [])
    if args.undo:
        before = len(items)
        items = [a for a in items if a.get("id") != args.undo]
        if len(items) == before:
            raise SystemExit(f"Adjustment {args.undo} not found.")
        data["adjustments"] = items
        save_json(args.adjustments, data)
        build_plan(args.season, args.adjustments, write=True)
        print(f"Removed {args.undo} and rebuilt plan.")
        return
    if not items:
        print("No active adjustments.")
        return
    for a in items:
        detail = {k: v for k, v in a.items() if k not in ("id", "created", "type", "reason")}
        print(f"{a['id']}  {a['created']}  {a['type']:10}  {detail}  — {a.get('reason', '')}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--season", type=Path, default=DEFAULT_SEASON)
    parser.add_argument("--adjustments", type=Path, default=DEFAULT_ADJUSTMENTS)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("build", help="Generate and export plan.json, plan.csv, and polar/*.json")

    p_show = sub.add_parser("show", help="Show active 1-2 week window + season lookahead")
    p_show.add_argument("--weeks", type=int, default=2, help="Number of active weeks to show in detail (default 2)")
    p_show.add_argument("--from", dest="from_date", help="Start anchor date YYYY-MM-DD (default today)")
    p_show.add_argument("--week", help="Inspect one specific week containing YYYY-MM-DD")
    p_show.add_argument("--all", action="store_true", help="Print the full-season table")

    p_adapt = sub.add_parser("adapt", help="Record an adjustment, reflow affected weeks, and rebuild")
    asub = p_adapt.add_subparsers(dest="action", required=True)

    p = asub.add_parser("skip", help="Skip one day without stacking")
    p.add_argument("date")
    p.add_argument("--reason", required=True)

    p = asub.add_parser("move", help="Move a workout to another day")
    p.add_argument("from_date")
    p.add_argument("to_date")
    p.add_argument("--reason", required=True)

    p = asub.add_parser("weather", help="Adapt a workout for snow, ice, heat, or wind")
    p.add_argument("date")
    p.add_argument("condition", choices=("snow", "ice", "heat", "wind"))
    p.add_argument("--reason", required=True)

    p = asub.add_parser("deload", help="Turn a week into a smart cutback week")
    p.add_argument("week", help="Any date inside the week (YYYY-MM-DD)")
    p.add_argument("--reason", required=True)

    p = asub.add_parser("disruption", help="Handle illness/travel disruption and reflow future weeks")
    p.add_argument("start", help="First missed date YYYY-MM-DD")
    p.add_argument("days", type=int, help="Number of missed days")
    p.add_argument("--severity", choices=("mild", "moderate", "heavy"), default="moderate")
    p.add_argument("--reason", required=True)

    p_adj = sub.add_parser("adjustments", help="List or undo recorded adjustments")
    p_adj.add_argument("--undo", help="Remove adjustment by ID (e.g. A-01) and rebuild")

    args = parser.parse_args()
    {
        "build": cmd_build,
        "show": cmd_show,
        "adapt": cmd_adapt,
        "adjustments": cmd_adjustments,
    }[args.command](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
