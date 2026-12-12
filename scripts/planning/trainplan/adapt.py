"""Rolling plan adjustments: adapt the upcoming 1-2 weeks and reflow future weeks when life gets messy.

Adjustments are stored in a JSON list (e.g. athlete/plan/adjustments.json) and applied deterministically
on top of the generated season spec, so every change is auditable and reversible (--undo).
"""

from __future__ import annotations

import copy
from datetime import date, timedelta

from .expand import DAYS
from .layout import monday
from .measure import FAST

QUALITY_TYPES = frozenset({"zb", "zb_ladder", "reps", "prog", "vo2", "alt", "cont", "tempo", "tempo_reps", "cross", "upflat", "hill_reps"})
FAST_TRACK_TYPES = frozenset({"prog", "vo2", "tempo_reps", "reps"})


def round5(minutes: float, lo: int = 30, hi: int = 70) -> int:
    return int(max(lo, min(hi, 5 * round(minutes / 5))))


def is_quality_entry(entry: dict | None) -> bool:
    if not entry:
        return False
    t = entry.get("t")
    if t in QUALITY_TYPES or t == "race":
        return True
    if t == "long" and entry.get("segments"):
        return any(seg[1] in FAST for seg in entry["segments"])
    return False


def locate(spec: dict, day_str: str) -> tuple[int, str] | None:
    target = date.fromisoformat(day_str)
    wk_start = monday(target).isoformat()
    for idx, week in enumerate(spec["weeks"]):
        if week["start"] == wk_start:
            return idx, DAYS[target.weekday()]
    return None


def _note(entry: dict, text: str) -> dict:
    out = copy.deepcopy(entry)
    prev = out.get("note", "").strip()
    out["note"] = f"{prev} | {text}" if prev else text
    return out


def _apply_skip(spec: dict, adj: dict) -> None:
    loc = locate(spec, adj["date"])
    if not loc:
        return
    idx, day = loc
    week = spec["weeks"][idx]
    removed = week["days"].pop(day, None)
    reason = adj.get("reason") or "pominięty dzień"
    tag = f"[{adj.get('id', 'adj')}]"
    if removed:
        week["decisions"].append(f"{tag} Skip {adj['date']} ({day}): dropped {removed.get('t')} — {reason} (not stacked).")
    else:
        week["decisions"].append(f"{tag} Skip {adj['date']} ({day}): already rest — {reason}.")


def _apply_move(spec: dict, adj: dict) -> None:
    src = locate(spec, adj["from"])
    dst = locate(spec, adj["to"])
    if not src or not dst:
        return
    s_idx, s_day = src
    d_idx, d_day = dst
    s_week, d_week = spec["weeks"][s_idx], spec["weeks"][d_idx]
    moved = s_week["days"].pop(s_day, None)
    if not moved:
        return
    existing = d_week["days"].get(d_day)
    d_week["days"][d_day] = moved
    if existing and existing.get("t") != "rest":
        s_week["days"][s_day] = existing
    tag = f"[{adj.get('id', 'adj')}]"
    reason = adj.get("reason") or "przesunięcie w tygodniu"
    d_week["decisions"].append(f"{tag} Move {adj['from']} ({s_day}) → {adj['to']} ({d_day}): {moved.get('t')} — {reason}.")
    if is_quality_entry(moved):
        di = DAYS.index(d_day)
        adj_days = [DAYS[k] for k in (di - 1, di + 1) if 0 <= k < 7]
        if any(is_quality_entry(d_week["days"].get(ad)) for ad in adj_days):
            d_week["decisions"].append(f"{tag} Warning: moving {moved.get('t')} to {d_day} places quality on back-to-back days.")


def _apply_weather(spec: dict, adj: dict) -> None:
    loc = locate(spec, adj["date"])
    if not loc:
        return
    idx, day = loc
    week = spec["weeks"][idx]
    entry = week["days"].get(day)
    if not entry or entry.get("t") in ("rest", "gym", "race"):
        return
    cond = adj.get("condition", "snow").lower()
    reason = adj.get("reason") or cond
    tag = f"[{adj.get('id', 'adj')}]"
    t = entry.get("t")

    if cond in ("snow", "ice"):
        if t in FAST_TRACK_TYPES or (t == "cont" and entry.get("intensity") in FAST):
            if cond == "snow" and t == "vo2":
                week["days"][day] = {
                    "t": "zb",
                    "reps": 12,
                    "on": 40,
                    "off": 140,
                    "note": f"Zamiana za {t} ({reason}): na wysiłek/RPE, nie na tempo.",
                }
            else:
                week["days"][day] = {
                    "t": "cross",
                    "minutes": 30,
                    "note": f"Zamiana za {t} ({reason}): ciągła praca siłowo-tlenowa bez ryzyka poślizgu.",
                }
            week["decisions"].append(f"{tag} Weather ({cond}) on {adj['date']}: swapped {t} → {week['days'][day]['t']} ({reason}).")
        elif t == "long" and entry.get("variant") in ("bnp", "segments", "arytmia"):
            km = sum(s[0] for s in entry["segments"]) if entry.get("segments") else entry["km"]
            week["days"][day] = {
                "t": "long",
                "km": km,
                "note": f"Warunki ({reason}): długi na płasko bez szybkiej końcówki.",
            }
            week["decisions"].append(f"{tag} Weather ({cond}) on {adj['date']}: simplified long run to flat {km:g} km.")
        else:
            week["days"][day] = _note(entry, f"Warunki ({reason}): bieg na wysiłek/RPE, ostrożnie na nawierzchni.")
            week["decisions"].append(f"{tag} Weather ({cond}) on {adj['date']}: kept {t} with surface-caution cue.")
    elif cond == "heat":
        updated = _note(entry, f"Upał ({reason}): kontroluj tętno i RPE zamiast sztywnego tempa.")
        if t in QUALITY_TYPES and isinstance(updated.get("reps"), int) and updated["reps"] >= 6:
            new_reps = max(4, round(updated["reps"] * 0.85))
            if new_reps < updated["reps"]:
                week["decisions"].append(f"{tag} Weather (heat) on {adj['date']}: trimmed reps {updated['reps']} → {new_reps}.")
                updated["reps"] = new_reps
        week["days"][day] = updated
        week["decisions"].append(f"{tag} Weather (heat) on {adj['date']}: added HR/RPE pacing cue ({reason}).")
    else:  # wind or general adverse weather
        week["days"][day] = _note(entry, f"Warunki ({cond}: {reason}): biegnij na wysiłek/RPE, nie walcz z zegarkiem pod wiatr.")
        week["decisions"].append(f"{tag} Weather ({cond}) on {adj['date']}: added effort cue.")


def _apply_deload(spec: dict, adj: dict) -> None:
    wk_start = monday(date.fromisoformat(adj["week"])).isoformat()
    week = next((w for w in spec["weeks"] if w["start"] == wk_start), None)
    if not week:
        return
    tag = f"[{adj.get('id', 'adj')}]"
    reason = adj.get("reason") or "tydzień lżejszy"
    days = week["days"]
    run_count = sum(1 for e in days.values() if e and e.get("t") not in ("gym", "rest"))
    if run_count >= 6 and days.get("fri", {}).get("t") == "easy":
        days.pop("fri")
    for d, entry in list(days.items()):
        if not entry:
            continue
        t = entry.get("t")
        if t == "easy":
            mins = entry.get("minutes", 45)
            days[d] = {**entry, "minutes": round5(mins * 0.8, 35, 60)}
        elif d == "sat" and t in QUALITY_TYPES:
            days[d] = {"t": "easy", "minutes": 40, "strides": 6, "note": f"Deload ({reason}): zamiast drugiego akcentu."}
        elif t == "long":
            km = sum(s[0] for s in entry["segments"]) if entry.get("segments") else entry["km"]
            days[d] = {"t": "long", "km": max(14, round(km * 0.75)), "note": f"Deload ({reason}): krótsze długie na płasko."}
    week["label"] = f"{week['label']} [deload]"
    week["decisions"].append(f"{tag} Deload week ({wk_start}): trimmed easy/long volume, downgraded Sat quality — {reason}.")


def _reflow_ladders(spec: dict, from_week_idx: int, shift_weeks: int, tag: str, reason: str) -> None:
    """Shift quality/long ladder slots forward by `shift_weeks` so returning athletes repeat earlier rungs
    rather than jumping straight to peak difficulty, while keeping taper and A/B race weeks anchored."""
    if shift_weeks <= 0:
        return
    eligible = []
    for idx in range(from_week_idx, len(spec["weeks"])):
        wk = spec["weeks"][idx]
        if wk["phase"] in ("taper", "race", "recovery"):
            break
        if any(e.get("t") == "race" for e in wk["days"].values() if e):
            continue
        eligible.append(idx)
    if len(eligible) <= shift_weeks:
        return
    snapshots = {idx: copy.deepcopy(spec["weeks"][idx]["days"]) for idx in eligible}
    for pos in range(len(eligible) - 1, -1, -1):
        dst_idx = eligible[pos]
        src_idx = eligible[max(0, pos - shift_weeks)]
        for slot in ("wed", "sat", "sun"):
            if slot in snapshots[src_idx]:
                spec["weeks"][dst_idx]["days"][slot] = copy.deepcopy(snapshots[src_idx][slot])
        spec["weeks"][dst_idx]["decisions"].append(
            f"{tag} Reflowed key slots (-{shift_weeks} wk on progression ladder) after disruption — {reason}."
        )


def _apply_disruption(spec: dict, adj: dict) -> None:
    start = date.fromisoformat(adj["start"])
    n_days = max(1, int(adj.get("days", 1)))
    severity = adj.get("severity", "mild").lower()
    reason = adj.get("reason") or "przerwa"
    tag = f"[{adj.get('id', 'adj')}]"

    # 1. Mark disrupted days as rest (never stack missed sessions).
    touched_weeks: set[int] = set()
    for offset in range(n_days):
        cur = start + timedelta(days=offset)
        loc = locate(spec, cur.isoformat())
        if not loc:
            continue
        idx, day = loc
        touched_weeks.add(idx)
        spec["weeks"][idx]["days"].pop(day, None)
    for idx in sorted(touched_weeks):
        spec["weeks"][idx]["decisions"].append(
            f"{tag} Disruption ({severity}, {start} +{n_days}d): cleared missed days — {reason} (not stacked)."
        )

    if severity == "mild":
        return

    return_start = start + timedelta(days=n_days)
    if severity == "moderate":
        # 5-day easy return window, then reflow future weeks by 1 rung.
        return_weeks: set[int] = set()
        for offset in range(5):
            cur = return_start + timedelta(days=offset)
            loc = locate(spec, cur.isoformat())
            if not loc:
                continue
            idx, day = loc
            return_weeks.add(idx)
            entry = spec["weeks"][idx]["days"].get(day)
            if not entry or entry.get("t") == "race":
                continue
            t = entry.get("t")
            if t == "gym" and offset < 3:
                spec["weeks"][idx]["days"].pop(day, None)
            elif t in QUALITY_TYPES:
                strides = 6 if offset >= 3 else 0
                spec["weeks"][idx]["days"][day] = {
                    "t": "easy",
                    "minutes": 40,
                    **({"strides": strides} if strides else {}),
                    "note": f"Powrót po przerwie ({reason}): spokojnie zamiast akcentu.",
                }
            elif t == "easy":
                spec["weeks"][idx]["days"][day] = {
                    **entry,
                    "minutes": round5(entry.get("minutes", 45) * 0.75, 35, 50),
                    "note": f"Powrót po przerwie ({reason}).",
                }
            elif t == "long":
                km = sum(s[0] for s in entry["segments"]) if entry.get("segments") else entry["km"]
                spec["weeks"][idx]["days"][day] = {
                    "t": "long",
                    "km": max(14, round(km * 0.75)),
                    "note": f"Powrót po przerwie ({reason}): spokojne długie na płasko.",
                }
        for idx in sorted(return_weeks):
            spec["weeks"][idx]["decisions"].append(
                f"{tag} Moderate disruption return: easy-only re-entry window before resuming quality."
            )
        next_full = locate(spec, (return_start + timedelta(days=5)).isoformat())
        if next_full:
            start_idx = next_full[0] + (1 if next_full[0] in return_weeks else 0)
            _reflow_ladders(spec, start_idx, shift_weeks=1, tag=tag, reason=reason)
    elif severity == "heavy":
        # Full easy rebuild week after return_start, then reflow future weeks by 2 rungs.
        first_return_monday = monday(return_start)
        if return_start.weekday() > 1:
            # Clear remaining days of the partial week to easy-only, then make next Monday a full rebuild week.
            for offset in range(7 - return_start.weekday()):
                cur = return_start + timedelta(days=offset)
                loc = locate(spec, cur.isoformat())
                if loc:
                    idx, day = loc
                    entry = spec["weeks"][idx]["days"].get(day)
                    if entry and entry.get("t") not in ("rest", "race"):
                        spec["weeks"][idx]["days"][day] = {"t": "easy", "minutes": 35, "note": f"Pierwsze rozbieganie po przerwie ({reason})."}
            rebuild_monday = first_return_monday + timedelta(weeks=1)
        else:
            rebuild_monday = first_return_monday
        loc = locate(spec, rebuild_monday.isoformat())
        if loc:
            idx, _ = loc
            wk = spec["weeks"][idx]
            if wk["phase"] not in ("race",):
                wk["days"] = {
                    "tue": {"t": "easy", "minutes": 40, "note": f"Tydzień powrotu ({reason})."},
                    "wed": {"t": "easy", "minutes": 45, "strides": 6, "note": f"Tydzień powrotu ({reason})."},
                    "thu": {"t": "easy", "minutes": 45, "note": f"Tydzień powrotu ({reason})."},
                    "sat": {"t": "easy", "minutes": 40, "strides": 6, "note": f"Tydzień powrotu ({reason})."},
                    "sun": {"t": "long", "km": 15, "note": f"Tydzień powrotu ({reason}): płasko i spokojnie."},
                }
                wk["label"] = f"{wk['label']} [powrót]"
                wk["decisions"].append(f"{tag} Heavy disruption rebuild week: pure easy + strides + 15 km flat long — {reason}.")
            _reflow_ladders(spec, idx + 1, shift_weeks=2, tag=tag, reason=reason)


def _apply_override(spec: dict, adj: dict) -> None:
    loc = locate(spec, adj["date"])
    if not loc:
        return
    idx, day = loc
    week = spec["weeks"][idx]
    tag = f"[{adj.get('id', 'adj')}]"
    reason = adj.get("reason") or "ręczna zmiana"
    if adj.get("workout") is None:
        week["days"].pop(day, None)
        week["decisions"].append(f"{tag} Override {adj['date']} ({day}): set to rest — {reason}.")
    else:
        week["days"][day] = copy.deepcopy(adj["workout"])
        week["decisions"].append(f"{tag} Override {adj['date']} ({day}): set {adj['workout'].get('t')} — {reason}.")


HANDLERS = {
    "skip": _apply_skip,
    "move": _apply_move,
    "weather": _apply_weather,
    "deload": _apply_deload,
    "disruption": _apply_disruption,
    "override": _apply_override,
}


def apply_adjustments(spec: dict, adjustments: list[dict]) -> dict:
    """Return a new spec with all adjustments applied in chronological/list order."""
    out = copy.deepcopy(spec)
    for adj in adjustments:
        kind = adj.get("type")
        if kind not in HANDLERS:
            raise ValueError(f"unknown adjustment type '{kind}' (known: {', '.join(sorted(HANDLERS))})")
        HANDLERS[kind](out, adj)
    return out
