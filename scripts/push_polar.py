"""Push a rolling 1-2 week slice of generated Polar PHASED targets directly to Polar Flow.

SAFETY:
- Dry-run by default: nothing is sent unless --apply is passed explicitly.
- Refuses to push more than 14 days at once unless --force is passed, so the watch only receives
  the live rolling window (not a stale multi-month dump).
- Before first real use, verify the write endpoint with one harmless dummy future target:
    py -3 scripts/push_polar.py --test-dummy 2027-06-30 --apply

Examples:
    py -3 scripts/push_polar.py --from 2026-12-28 --days 7            # preview only (dry run)
    py -3 scripts/push_polar.py --from 2026-12-28 --days 7 --apply    # push 1 week to Polar Flow
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

from extract_polar_fit import ROOT, say
from fetch_polar import HEADERS_JS, open_polar

POLAR_EXPORT_DIR = ROOT / "data" / "plan" / "polar"

POST_TARGET_JS = """async (payload) => {
    const h = Object.assign({'Content-Type': 'application/json'}, %s);
    const r = await fetch('/api/trainingtarget', {
        method: 'POST',
        credentials: 'include',
        headers: h,
        body: JSON.stringify(payload),
    });
    const text = await r.text();
    return {ok: r.ok, status: r.status, body: text.slice(0, 400)};
}""" % HEADERS_JS


def dummy_payload(target_date: str) -> dict:
    return {
        "name": "TEST target (safe to delete)",
        "description": "Connectivity test from running-coach harness. Safe to delete.",
        "type": "PHASED",
        "datetime": f"{target_date}T08:00:00.000",
        "exerciseTargets": [{
            "sportId": 1,
            "distance": 0,
            "duration": "00:10:00",
            "phases": [{
                "phaseType": "PHASE",
                "name": "Easy test",
                "goalType": "DURATION",
                "distance": 0,
                "duration": "00:10:00",
                "intensityType": "SPEED_ZONES",
                "lowerZone": 1,
                "upperZone": 2,
                "phaseChangeType": "AUTOMATIC",
            }],
        }],
    }


def collect_payloads(start: date, days: int) -> list[tuple[Path, dict]]:
    end = start + timedelta(days=days - 1)
    if not POLAR_EXPORT_DIR.exists():
        raise SystemExit(f"Missing {POLAR_EXPORT_DIR}. Run: py -3 scripts/planning/harness.py build")
    items = []
    for path in sorted(POLAR_EXPORT_DIR.glob("*.json")):
        day_str = path.name[:10]
        try:
            d = date.fromisoformat(day_str)
        except ValueError:
            continue
        if start <= d <= end:
            items.append((path, json.loads(path.read_text(encoding="utf-8"))))
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--from", dest="from_date", help="First day to push (YYYY-MM-DD, default tomorrow)")
    parser.add_argument("--days", type=int, default=7, help="Number of days to push (default 7, max 14 without --force)")
    parser.add_argument("--test-dummy", help="Push ONE harmless dummy target on YYYY-MM-DD to verify the endpoint")
    parser.add_argument("--apply", action="store_true", help="Actually POST to Polar Flow (without this, dry-run only)")
    parser.add_argument("--force", action="store_true", help="Allow pushing more than 14 days")
    args = parser.parse_args()

    if args.test_dummy:
        # Validate date format
        date.fromisoformat(args.test_dummy)
        payloads = [(Path(f"{args.test_dummy}-dummy.json"), dummy_payload(args.test_dummy))]
    else:
        if args.days > 14 and not args.force:
            raise SystemExit("Refusing to push >14 days at once (keep Polar synced to the live 1-2 week window, or pass --force).")
        start = date.fromisoformat(args.from_date) if args.from_date else date.today() + timedelta(days=1)
        payloads = collect_payloads(start, args.days)

    if not payloads:
        say("No Polar payloads found in that date range.")
        return 0

    for path, payload in payloads:
        say(f"  {payload['datetime'][:10]}  {payload['name']}  ({path.name})")

    if not args.apply:
        say(f"\nDRY RUN: {len(payloads)} target(s) listed above. Nothing was sent. Pass --apply after explicit approval.")
        return 0

    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        context, page = open_polar(playwright)
        try:
            failed = 0
            for path, payload in payloads:
                res = page.evaluate(POST_TARGET_JS, payload)
                if res.get("ok"):
                    say(f"pushed {payload['datetime'][:10]}  {payload['name']}  (HTTP {res['status']})")
                else:
                    failed += 1
                    say(f"FAILED {payload['datetime'][:10]}  {payload['name']}  (HTTP {res['status']}): {res.get('body')}")
        finally:
            context.close()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
