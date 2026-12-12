"""Phase layout: which phase each week belongs to, counted backwards from the A race."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class WeekSlot:
    start: date
    phase: str
    index: int  # week number within this phase, from 0
    length: int  # weeks in this phase


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def weeks_between(first: date, last: date) -> list[date]:
    out, week = [], monday(first)
    while week <= monday(last):
        out.append(week)
        week += timedelta(weeks=1)
    return out


def a_race(races: list[dict], start: date, end: date) -> dict:
    candidates = [r for r in races if r["priority"] == "A" and monday(start) <= monday(date.fromisoformat(r["date"])) <= monday(end)]
    if not candidates:
        raise ValueError("the season needs an A race between start and end")
    return min(candidates, key=lambda r: r["date"])


def layout(start: date, end: date, races: list[dict], before: list, after: list, fill: str) -> list[WeekSlot]:
    """Race week of the A race is phase "race". Phases in `before` are placed backwards from it (nearest first);
    weeks before them belong to `fill`. Phases in `after` follow the race; the last one extends to `end`.
    A phase cut short by the season start keeps its first rungs (index restarts at 0)."""
    weeks = weeks_between(start, end)
    race_week = monday(date.fromisoformat(a_race(races, start, end)["date"]))
    assigned: dict[date, tuple[str, int, int]] = {race_week: ("race", 0, 1)}

    cursor = race_week
    for phase, length in before:
        span = [cursor - timedelta(weeks=k) for k in range(length, 0, -1)]
        kept = [w for w in span if w >= weeks[0]]
        for i, week in enumerate(kept):
            assigned[week] = (phase, i, len(kept))
        cursor -= timedelta(weeks=length)
    early = [w for w in weeks if w not in assigned and w < race_week]
    for i, week in enumerate(early):
        assigned[week] = (fill, i, len(early))

    late = [w for w in weeks if w > race_week]
    position = 0
    for n, (phase, length) in enumerate(after):
        last = n == len(after) - 1
        span = late[position:] if last else late[position:position + length]
        for i, week in enumerate(span):
            assigned[week] = (phase, i, len(span))
        position += len(span)
    return [WeekSlot(w, *assigned[w]) for w in weeks]
