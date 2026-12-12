"""Training method loading and validation.

A method file (methods/*.json) defines the phase layout, weekly frame, easy-run durations (content-first)
or optional volume curve, session ladders, gym cues, and constraints. A method may "extends" another;
dictionaries merge recursively, lists and values replace.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from .workouts import make

ROOT = Path(__file__).resolve().parents[3]
PUBLIC_METHODS = Path(__file__).resolve().parent.parent / "methods"
# Personal methods (e.g. tailored to an athlete's coach) live in the gitignored athlete folder.
PRIVATE_METHODS = ROOT / "athlete" / "plan" / "methods"
METHOD_DIRS = [PRIVATE_METHODS, PUBLIC_METHODS]
DEFAULT_METHOD = "coach"
SLOTS = {"gym", "easy", "easy_strides", "easy_opt", "q1", "q2", "q3", "ml", "long", "rest"}
LADDER_SLOTS = {"q1", "q2", "q3", "ml", "long"}
DEFAULT_CONSTRAINTS = {
    "max_quality": 2,
    "no_hills_with_progression_long": True,
    "long_max_share": 0.40,
    "after_race_drop_run": True,
    "intensity_caps": {},
    "downgrade_order": ["sat", "thu", "tue"],
    "fit_order": ["fri", "thu", "wed", "sat"],
    "volume_tolerance": [0.05, 3],
}


def merge(base, override):
    if isinstance(base, dict) and isinstance(override, dict):
        out = copy.deepcopy(base)
        for key, value in override.items():
            out[key] = merge(base[key], value) if key in base else copy.deepcopy(value)
        return out
    return copy.deepcopy(override)


def method_path(name: str | Path, dirs=None) -> Path:
    path = Path(name)
    if path.suffix == ".json" and path.exists():
        return path
    for folder in dirs or METHOD_DIRS:
        candidate = Path(folder) / f"{name}.json"
        if candidate.exists():
            return candidate
    raise ValueError(f"unknown method '{name}' (available: {', '.join(list_methods(dirs))})")


def list_methods(dirs=None) -> list[str]:
    """Method ids, default first; files starting with '_' are shared bases, not methods."""
    names = sorted({
        p.stem
        for folder in dirs or METHOD_DIRS
        if Path(folder).exists()
        for p in Path(folder).glob("*.json")
        if not p.stem.startswith("_")
    })
    return sorted(names, key=lambda n: (n != DEFAULT_METHOD, n != "default", n))


def default_method(dirs=None) -> str:
    names = list_methods(dirs)
    if not names:
        raise ValueError("no training methods found")
    return names[0]


def load_raw(name: str | Path, seen: tuple = (), dirs=None) -> dict:
    path = method_path(name, dirs)
    if path.stem in seen:
        raise ValueError(f"circular extends: {' -> '.join(seen + (path.stem,))}")
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if raw.get("extends"):
        parent = load_raw(raw["extends"], seen + (path.stem,), dirs)
        raw = merge(parent, raw)
    return raw


def load_method(name: str | Path | None = None, dirs=None) -> dict:
    method = load_raw(name or default_method(dirs), dirs=dirs)
    method["constraints"] = merge(DEFAULT_CONSTRAINTS, method.get("constraints", {}))
    errors = validate(method)
    if errors:
        raise ValueError(f"method '{method.get('id', name)}' is invalid:\n  " + "\n  ".join(errors))
    return method


def ladder_entries(method: dict):
    for slot, phases in method.get("ladders", {}).items():
        for phase, rungs in phases.items():
            for i, entry in enumerate(rungs if isinstance(rungs, list) else [rungs]):
                yield f"ladders.{slot}.{phase}[{i}]", entry
    for key, days in method.get("fixed_weeks", {}).items():
        for day, entry in days.items():
            yield f"fixed_weeks.{key}.{day}", entry
    for key, days in method.get("race_weeks", {}).items():
        for offset, entry in days.items():
            yield f"race_weeks.{key}.{offset}", entry


def coverage_errors(method: dict) -> list[str]:
    """Every ladder slot used by the frame needs a ladder for every phase not fully covered by fixed weeks."""
    lay = method["layout"]
    lengths = dict(lay["before"] + lay["after"])
    fixed = set(method.get("fixed_weeks", {}))
    phases = [lay["fill"]] + list(lengths)
    used = {s for s in method["frame"].values() if s in LADDER_SLOTS}
    errors = []
    for phase in phases:
        last_after = phase == lay["after"][-1][0] if lay["after"] else False
        length = lengths.get(phase)
        if length and not last_after and all(f"{phase}_{i}" in fixed for i in range(length)):
            continue
        for slot in sorted(used):
            if phase not in method["ladders"].get(slot, {}):
                errors.append(f"ladders.{slot}.{phase} missing")
    return errors


def validate(method: dict) -> list[str]:
    errors = []
    for key in ("id", "name", "layout", "labels", "frame", "ladders", "race_weeks"):
        if key not in method:
            errors.append(f"missing '{key}'")
    if errors:
        return errors
    content_first = bool(method.get("content_first"))
    if not content_first and "volume" not in method:
        errors.append("missing 'volume' (required unless content_first is true)")
    errors += [f"frame.{d}: unknown slot '{s}'" for d, s in method["frame"].items() if s not in SLOTS]
    errors += [f"ladders.{s}: unknown slot" for s in method["ladders"] if s not in LADDER_SLOTS]
    phases = [p for p, _ in method["layout"]["before"] + method["layout"]["after"]] + [method["layout"]["fill"]]
    for phase in phases:
        if not content_first and phase not in method.get("volume", {}):
            errors.append(f"volume.{phase} missing")
        if phase not in method["labels"]:
            errors.append(f"labels.{phase} missing")
    if not content_first:
        for key in ("race_A", "race_B"):
            if key not in method.get("volume", {}):
                errors.append(f"volume.{key} missing")
    errors += coverage_errors(method)
    for where, entry in ladder_entries(method):
        if entry is None:
            continue
        params = {k: v for k, v in entry.items() if k not in ("t", "auto", "note")}
        if entry["t"] == "easy":
            params.pop("km", None)
        try:
            make(entry["t"], params)
        except ValueError as error:
            errors.append(f"{where}: {error}")
    return errors
