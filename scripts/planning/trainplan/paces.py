"""Pace parsing and formatting."""

from __future__ import annotations


def parse_pace(text: str) -> int:
    minutes, seconds = text.split(":")
    return int(minutes) * 60 + int(seconds)


def fmt_pace(seconds: float) -> str:
    seconds = int(round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def fmt_dur(seconds: float) -> str:
    seconds = int(round(seconds))
    if seconds < 60:
        return f'{seconds}"'
    if seconds % 60 == 0:
        return f"{seconds // 60}'"
    return f"{seconds // 60}'{seconds % 60:02d}\""


def fmt_dist(meters: float) -> str:
    if meters >= 1000:
        text = f"{meters / 1000:.1f}".rstrip("0").rstrip(".")
        return f"{text.replace('.', ',')} km"
    return f"{int(meters)} m"


def pace_table(raw: dict) -> dict[str, tuple[int, int]]:
    """{"easy": ["5:20", "5:50"]} -> {"easy": (320, 350)}, fastest first."""
    table = {}
    for key, (a, b) in raw.items():
        lo, hi = sorted((parse_pace(a), parse_pace(b)))
        table[key] = (lo, hi)
    return table


def mid(table: dict[str, tuple[int, int]], intensity: str) -> float:
    lo, hi = table[intensity]
    return (lo + hi) / 2
