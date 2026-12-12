"""Season parameters + method -> week spec. Deterministic: the same inputs give the same spec.

Supports both content-first methods (easy runs sized by time per phase, weekly km computed as a signpost)
and legacy volume-targeted methods (easy runs auto-sized to a fraction of peak_km).
"""

from __future__ import annotations

import copy
from datetime import date

from . import rules
from .expand import DAYS
from .layout import WeekSlot, layout, monday
from .paces import pace_table
from .workouts import make


def rung(table, index: int):
    """Ladder lookup: a list is indexed by week in phase (the last rung repeats); a scalar applies to every week."""
    if isinstance(table, list):
        return copy.deepcopy(table[min(index, len(table) - 1)]) if table else None
    return copy.deepcopy(table)


def race_in(week: date, races: list[dict]) -> dict | None:
    return next((r for r in races if monday(date.fromisoformat(r["date"])) == week), None)


def title_of(entry: dict | None) -> str | None:
    if not entry or entry.get("t") in (None, "easy", "gym", "rest"):
        return None
    return make(entry["t"], {k: v for k, v in entry.items() if k not in ("t", "auto", "note")})["title"]


def round5(minutes: float, lo: int = 30, hi: int = 70) -> int:
    return int(max(lo, min(hi, 5 * round(minutes / 5))))


class Generator:
    def __init__(self, season: dict, method: dict):
        self.season = season
        self.method = method
        self.c = method["constraints"]
        self.paces = pace_table(season["paces"])
        self.bounds = tuple(method.get("easy_minutes", (35, 70)))
        self.peak = season.get("peak_km", 80)
        self.content_first = bool(method.get("content_first"))

    def easy_entry(self, phase: str, day: str, lighter: bool, strides: int = 0) -> dict:
        if not self.content_first:
            return rules.easy_with_strides(strides) if strides else dict(rules.EASY)
        phase_days = self.method.get("easy_days", {}).get(phase, {})
        base_min = phase_days.get(day, 45)
        if lighter:
            scale = float(self.method.get("lighter_scale", 0.8))
            base_min = round5(base_min * scale, self.bounds[0], self.bounds[1])
        out = {"t": "easy", "minutes": int(base_min)}
        if strides:
            out["strides"] = strides
        return out

    def gym_entry(self, phase: str) -> dict | None:
        notes = self.method.get("gym_notes", {})
        if phase in notes and notes[phase] is None:
            return None
        entry: dict = {"t": "gym"}
        if notes.get(phase):
            entry["note"] = notes[phase]
        return entry

    # --- week types ---------------------------------------------------------

    def race_week(self, slot: WeekSlot, race: dict) -> tuple[dict, list[str]]:
        key = race["priority"]
        race_day = date.fromisoformat(race["date"]).weekday()
        days = {}
        for offset, entry in self.method["race_weeks"][key].items():
            index = race_day + int(offset)
            if 0 <= index < 7:
                days[DAYS[index]] = copy.deepcopy(entry)
        days[DAYS[race_day]] = {
            "t": "race",
            "km": race["km"],
            "title": f"{race['name']} ({key})",
            "intensity": race["intensity"],
        }
        return days, [f"Race week ({key}): template placed relative to race day ({DAYS[race_day]})."]

    def frame_week(self, slot: WeekSlot, lighter: bool) -> tuple[dict, list[str]]:
        phase, index = slot.phase, slot.index
        ladders = self.method["ladders"]
        runs_target = rung(self.method.get("runs", {}).get(phase, 5), index)
        strides = phase in self.method.get("strides_phases", []) or lighter
        days, optional, notes = {}, [], []
        for day in DAYS:
            slot_name = self.method["frame"].get(day, "rest")
            if slot_name == "gym":
                g = self.gym_entry(phase)
                if g:
                    days[day] = g
            elif slot_name == "easy":
                days[day] = self.easy_entry(phase, day, lighter)
            elif slot_name == "easy_strides":
                days[day] = self.easy_entry(phase, day, lighter, strides=8 if strides else 0)
            elif slot_name == "easy_opt":
                optional.append(day)
            elif slot_name in ladders:
                entry = rung(ladders[slot_name].get(phase, []), index)
                if entry:
                    days[day] = entry
                    if entry.get("t") != "easy":
                        notes.append(f"{slot_name} ({day}): ladder step {min(index, len(ladders[slot_name][phase]) - 1) + 1} → {title_of(entry)}.")
                else:
                    # Empty quality slot becomes easy (+ strides in easy/intro phases, matching the coach's Wed/Sat rhythm).
                    days[day] = self.easy_entry(phase, day, lighter, strides=8 if strides else 0)
        runs = sum(1 for e in days.values() if e and e["t"] != "gym")
        for day in optional:
            if runs >= runs_target:
                break
            days[day] = self.easy_entry(phase, day, lighter)
            runs += 1
        notes.insert(0, f"Frame: {runs} runs (method: {runs_target}).")
        return days, notes

    def fixed_week(self, slot: WeekSlot, fixed: dict) -> tuple[dict, list[str]]:
        days = {}
        for d, s in self.method["frame"].items():
            if s == "gym":
                g = self.gym_entry(slot.phase)
                if g:
                    days[d] = g
        long_day = self.long_day()
        if long_day:
            long_run = rung(self.method["ladders"].get("long", {}).get(slot.phase, []), slot.index)
            if long_run:
                days[long_day] = long_run
        for day, entry in fixed.items():
            if entry is None:
                days.pop(day, None)
            else:
                days[day] = copy.deepcopy(entry)
        return days, [f"Fixed template for {slot.phase} week {slot.index + 1}."]

    def long_day(self) -> str | None:
        return next((d for d, s in self.method["frame"].items() if s == "long"), None)

    # --- assembly -----------------------------------------------------------

    def volume(self, slot: WeekSlot, race: dict | None) -> float | None:
        vol = self.method.get("volume")
        if not vol:
            return None
        if race:
            return vol.get(f"race_{race['priority']}")
        return rung(vol.get(slot.phase), slot.index)

    def build(self, slot: WeekSlot, prev_race: bool) -> dict:
        race = race_in(slot.start, self.season["races"])
        labels = self.method["labels"]
        lighter = slot.index in self.method.get("lighter_weeks", {}).get(slot.phase, [])
        fixed = self.method.get("fixed_weeks", {}).get(f"{slot.phase}_{slot.index}")
        decisions = [] if race else [f"{labels[slot.phase]}: week {slot.index + 1} of {slot.length}" + (" (lighter week)." if lighter else ".")]

        if race:
            days, notes = self.race_week(slot, race)
        elif fixed is not None:
            days, notes = self.fixed_week(slot, fixed)
        else:
            days, notes = self.frame_week(slot, lighter)
        decisions += notes

        fraction = self.volume(slot, race)
        if self.content_first or fraction is None:
            target = 0
            decisions.append("Content-first week: easy runs sized by time (weekly km is a signpost).")
        else:
            target = round(fraction * self.peak)
            decisions.append(f"Volume: {fraction:.2f} × peak {self.peak} km = {target} km.")

        draft = rules.WeekDraft(days, target or 999, self.paces, self.bounds, long_day=self.long_day(), decisions=decisions)
        tolerance = tuple(self.c["volume_tolerance"])
        if race:
            if not self.content_first and target:
                rules.fit_race_week(draft, DAYS[date.fromisoformat(race["date"]).weekday()], tolerance)
        elif fixed is not None:
            if not self.content_first and target:
                rules.cap_long(draft, self.c["long_max_share"])
        else:
            if prev_race and self.c["after_race_drop_run"]:
                rules.drop_run_after_race(draft, self.c["fit_order"])
            if not self.content_first and target:
                rules.cap_long(draft, self.c["long_max_share"])
            if self.c["no_hills_with_progression_long"]:
                rules.no_hills_with_progression_long(draft)
            rules.limit_quality(draft, self.c["max_quality"], self.c["downgrade_order"])
            if self.c.get("intensity_caps") and target:
                rules.cap_intensity(draft, self.c["intensity_caps"])
            if not self.content_first and target:
                rules.fit_volume(draft, self.c["fit_order"], tolerance)

        # In content-first mode, if quality downgrade inserted an auto easy run, give it the phase's natural easy minutes.
        if self.content_first:
            for d, entry in list(draft.days.items()):
                if entry and entry.get("t") == "easy" and entry.get("auto"):
                    draft.days[d] = self.easy_entry(slot.phase, d, lighter, strides=entry.get("strides", 0))

        signpost_km = round(draft.km())
        phase = "race" if race and race["priority"] == "A" else slot.phase
        if race:
            label = f"Start {race['priority']}: {race['name']}"
        else:
            label = f"{labels[slot.phase]} {slot.index + 1}" + (" (lżejszy)" if lighter else "")
        sessions = [t for t in (title_of(draft.days.get(d)) for d in DAYS) if t]
        focus = (
            self.method.get("phase_focus", {}).get(phase, labels.get(phase, phase))
            + (": " + ", ".join(sessions) if sessions else ": tylko spokojne bieganie.")
        )
        week = {
            "start": slot.start.isoformat(),
            "phase": phase,
            "phase_label": labels.get(phase, phase),
            "label": label,
            "target_km": target or signpost_km,
            "content_first": self.content_first,
            "focus": focus,
            "days": {d: e for d, e in draft.days.items() if e},
            "decisions": draft.decisions,
        }
        self.apply_overrides(week)
        return week

    def apply_overrides(self, week: dict) -> None:
        extra = self.season.get("weeks", {}).get(week["start"], {})
        for key in ("label", "focus", "target_km"):
            if key in extra:
                week[key] = extra[key]
        for day, entry in extra.get("days", {}).items():
            if entry is None:
                week["days"].pop(day, None)
            else:
                week["days"][day] = copy.deepcopy(entry)
        if extra:
            week["decisions"].append("Season override applied: " + ", ".join(sorted(extra)) + ".")

    def generate(self) -> dict:
        lay = self.method["layout"]
        slots = layout(
            date.fromisoformat(self.season["start"]),
            date.fromisoformat(self.season["end"]),
            self.season["races"],
            lay["before"],
            lay["after"],
            lay["fill"],
        )
        weeks, prev_race = [], False
        for slot in slots:
            weeks.append(self.build(slot, prev_race))
            prev_race = race_in(slot.start, self.season["races"]) is not None
        return {
            "name": self.season["name"],
            "method": self.method["id"],
            "method_name": self.method["name"],
            "races": [{k: r[k] for k in ("date", "name", "priority")} for r in self.season["races"]],
            "paces": self.season["paces"],
            "zones": self.season.get("zones", {}),
            "easy_minutes": list(self.bounds),
            "weeks": weeks,
        }


def generate(season: dict, method: dict) -> dict:
    return Generator(season, method).generate()
