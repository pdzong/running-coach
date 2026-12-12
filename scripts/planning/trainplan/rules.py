"""Constraint rules applied to a drafted week, in a fixed order.

Each rule changes the draft only when its condition holds and records a plain-language decision, so the
generated plan can explain why a week looks the way it does.
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field

from .expand import expand_week
from .measure import FAST, STEADY, is_quality

EASY = {"t": "easy", "auto": True}
DAY_INDEX = {d: i for i, d in enumerate(("mon", "tue", "wed", "thu", "fri", "sat", "sun"))}


def easy_with_strides(count: int) -> dict:
    return {**EASY, "strides": count}


@dataclass
class WeekDraft:
    days: dict  # day -> entry (None or absent means rest)
    target_km: float
    paces: dict
    bounds: tuple
    long_day: str | None = None
    decisions: list[str] = field(default_factory=list)

    def note(self, text: str) -> None:
        self.decisions.append(text)

    def workouts(self) -> list[dict]:
        week = {"start": "2000-01-03", "target_km": self.target_km, "days": copy.deepcopy(self.days)}
        return expand_week(week, self.paces, self.bounds)["workouts"]

    def km(self) -> float:
        return round(sum(w["km"] for w in self.workouts() if w["kind"] not in ("gym", "rest")), 1)

    def by_day(self) -> dict[str, dict]:
        return {w["day"]: w for w in self.workouts()}

    def is_easy(self, day: str) -> bool:
        entry = self.days.get(day)
        return bool(entry) and entry.get("t") == "easy"


def drop_run_after_race(draft: WeekDraft, order: list[str]) -> None:
    """The week after a race has one run fewer: the first easy day in the fit order is removed."""
    for day in order:
        if draft.is_easy(day):
            draft.days.pop(day)
            draft.note(f"Week after a race: one run fewer ({day} easy run removed).")
            return


def cap_long(draft: WeekDraft, share: float) -> None:
    """The long run is at most `share` of the weekly target. A progression (BNP) run is shortened from its
    easy segments first, then its steady ones; race-pace segments are kept."""
    entry = draft.days.get(draft.long_day or "")
    if not entry or entry.get("t") != "long":
        return
    limit = math.floor(share * draft.target_km)
    km = sum(s[0] for s in entry["segments"]) if entry.get("segments") else entry["km"]
    if km <= limit:
        return
    entry = copy.deepcopy(entry)
    if entry.get("segments"):
        cut = km - limit
        for group in (("easy",), tuple(STEADY)):
            for seg in entry["segments"]:
                if cut <= 0:
                    break
                if seg[1] in group:
                    take = min(cut, seg[0] - 1)
                    seg[0] -= take
                    cut -= take
        entry["km"] = sum(s[0] for s in entry["segments"])
    else:
        entry["km"] = limit
    draft.days[draft.long_day] = entry
    draft.note(f"Long run capped at {share:.0%} of the week: {km:g} → {entry['km']:g} km.")


def no_hills_with_progression_long(draft: WeekDraft) -> None:
    """A week whose long run is a progression (BNP) with steady segments and no race-pace work gets no hill
    session. Alternating long runs (e.g. ARYTMIA) do not trigger this."""
    entry = draft.days.get(draft.long_day or "")
    if not entry or entry.get("t") != "long" or entry.get("variant") != "bnp":
        return
    kinds = {seg[1] for seg in entry["segments"]}
    if not (kinds & STEADY) or kinds & FAST:
        return
    for day, w in draft.by_day().items():
        if "hills" in w.get("tags", []):
            draft.days[day] = easy_with_strides(8)
            draft.note(f"{w['title']} on {day} replaced by easy + strides: the BNP long run already has steady work.")


def limit_quality(draft: WeekDraft, max_quality: int, order: list[str]) -> None:
    """At most `max_quality` quality sessions; a long run with race-pace km counts as one. Sessions are
    downgraded to easy + strides in the method's downgrade order."""
    while True:
        workouts = draft.by_day()
        count = sum(1 for w in workouts.values() if is_quality(w))
        if count <= max_quality:
            return
        for day in order:
            w = workouts.get(day)
            if w and w["kind"] == "quality":
                draft.days[day] = easy_with_strides(6)
                draft.note(f"{w['title']} on {day} replaced by easy + strides: {count} quality sessions, limit {max_quality}"
                           + (" (the long run counts as one)" if any(x["kind"] == "long" and is_quality(x) for x in workouts.values()) else "")
                           + ".")
                break
        else:
            return


def cap_intensity(draft: WeekDraft, caps: dict[str, float]) -> None:
    """Work at a capped intensity in one session is at most cap × weekly target km; repetitions are cut."""
    if not caps:
        return
    for day, w in draft.by_day().items():
        entry = draft.days.get(day)
        if w["kind"] != "quality" or not entry or "reps" not in entry:
            continue
        for intensity, cap in caps.items():
            work = w["km_by_int"].get(intensity, 0)
            limit = cap * draft.target_km
            if work <= limit or work == 0:
                continue
            per_rep = work / entry["reps"]
            reps = max(1, math.floor(limit / per_rep))
            if reps < entry["reps"]:
                draft.note(f"{w['title']}: {work:.1f} km at {intensity} exceeds {cap:.0%} of the week; {entry['reps']} → {reps} reps.")
                draft.days[day] = {**entry, "reps": reps}


def fit_race_week(draft: WeekDraft, race_day: str, tolerance: tuple[float, float]) -> None:
    """A race week that overshoots drops its auto-sized easy runs, furthest from race day first. The race,
    the taper session and the shakeout are never touched."""
    rel, absolute = tolerance
    limit = max(draft.target_km * (1 + rel), draft.target_km + absolute)
    order = sorted((d for d, e in draft.days.items() if e and e.get("t") == "easy" and e.get("auto")),
                   key=lambda d: -abs(DAY_INDEX[race_day] - DAY_INDEX[d]))
    for day in order:
        km = draft.km()
        if km <= limit:
            return
        draft.days.pop(day)
        draft.note(f"Race week at {km:g} km over target {draft.target_km:g}: {day} easy run removed.")


def fit_volume(draft: WeekDraft, order: list[str], tolerance: tuple[float, float]) -> None:
    """If the week overshoots its target, remove easy runs and then downgrade quality sessions in `order`,
    one change at a time, until it fits. Long runs and races are never touched."""
    rel, absolute = tolerance
    limit = max(draft.target_km * (1 + rel), draft.target_km + absolute)
    for day in order:
        km = draft.km()
        if km <= limit:
            return
        entry = draft.days.get(day)
        if not entry:
            continue
        if entry.get("t") == "easy":
            draft.days.pop(day)
            draft.note(f"Week at {km:g} km over target {draft.target_km:g}: {day} easy run removed.")
        elif entry.get("t") not in ("long", "race", "gym"):
            draft.days[day] = easy_with_strides(6)
            draft.note(f"Week at {km:g} km over target {draft.target_km:g}: {day} session made easy.")
