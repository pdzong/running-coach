"""Workout templates: named session types that expand into structured steps.

A step is {"name", "int", "dist" (m) | "dur" (s)} plus optional "role"; a repeat block is
{"repeat": n, "steps": [...]}. Every template returns {"kind", "title", "steps", "description", "tags"}.
Template signatures are strict, so a misspelt parameter in a method file fails loudly.
"""

from __future__ import annotations

from typing import Callable

from .paces import fmt_dist, fmt_dur

INTENSITY_LABEL = {
    "easy": "spokojnie", "jog": "trucht", "steady": "średnio (BNP)", "iiz": "II zakres", "subthreshold": "pod progiem",
    "marathon": "tempo M", "half": "tempo HM", "threshold": "próg", "tenk": "tempo 10 km", "fivek": "tempo 5 km",
    "vo2": "VO2max", "rep": "rytm (R)", "float": "płynnie (L)", "strides": "przebieżki", "hills": "teren / podbiegi",
    "hills_hard": "podbiegi mocno",
}
TITLE_LABEL = {
    "subthreshold": "POD PROGIEM", "threshold": "PRÓG", "vo2": "VO2 max", "rep": "RYTM", "half": "TEMPO HM",
    "marathon": "TEMPO M", "tenk": "TEMPO 10 KM", "fivek": "TEMPO 5 KM", "steady": "BIEG CIĄGŁY", "iiz": "II Z",
}

KINDS = ("easy", "long", "quality", "race", "gym", "rest")
TEMPLATES: dict[str, Callable[..., dict]] = {}


def template(name: str):
    def register(func):
        TEMPLATES[name] = func
        return func
    return register


def make(name: str, params: dict) -> dict:
    if name not in TEMPLATES:
        raise ValueError(f"unknown workout template '{name}' (known: {', '.join(sorted(TEMPLATES))})")
    try:
        return TEMPLATES[name](**params)
    except TypeError as error:
        raise ValueError(f"template '{name}' with {params}: {error}") from None


def workout(kind: str, title: str, steps: list, description: str = "", tags: tuple = ()) -> dict:
    return {"kind": kind, "title": title, "steps": steps, "description": description, "tags": list(tags)}


# --- steps -----------------------------------------------------------------

def step(name: str, intensity: str, dist: float | None = None, dur: float | None = None, role: str | None = None) -> dict:
    if (dist is None) == (dur is None):
        raise ValueError(f"step '{name}' needs exactly one of dist or dur")
    out = {"name": name, "int": intensity}
    if dist is not None:
        out["dist"] = int(round(dist))
    else:
        out["dur"] = int(round(dur))
    if role:
        out["role"] = role
    return out


def repeat(count: int, steps: list[dict]) -> dict:
    if count < 1:
        raise ValueError("repeat count must be at least 1")
    return {"repeat": int(count), "steps": steps}


def warmup(km: float = 3, strides: int = 0) -> list[dict]:
    steps = [step("Rozgrzewka", "easy", dist=km * 1000)]
    if strides:
        steps.append(repeat(strides, [step("Przebieżka", "strides", dist=150), step("Trucht", "jog", dist=100)]))
    return steps


def cooldown(km: float = 2) -> list[dict]:
    return [step("Schłodzenie", "easy", dist=km * 1000)]


def recovery(rec: float | None, rec_s: float | None, intensity: str = "jog") -> dict:
    name = "Przerwa" if intensity == "jog" else "Płynnie"
    return step(name, intensity, dur=rec_s) if rec_s else step(name, intensity, dist=rec or 200)


def rec_label(rec: float | None, rec_s: float | None) -> str:
    return fmt_dur(rec_s) if rec_s else f"{int(rec or 200)} m"


# --- easy and long ---------------------------------------------------------

@template("easy")
def easy(minutes: int = 45, strides: int = 0) -> dict:
    steps = [step("Bieg spokojny", "easy", dur=minutes * 60, role="base")]
    title = f"Spokojne rozbieganie {minutes}'"
    if strides:
        steps.append(repeat(strides, [step("Przebieżka", "strides", dist=100), step("Trucht", "jog", dist=100)]))
        title = f"BS {minutes}' + {strides} x 100/100 m"
    return workout("easy", title, steps, "Oczekiwane RPE: 1-4, ma być łatwo. Wyznacznikiem jest czas, tempo tylko orientacyjnie.")


@template("long")
def long(km: float, variant: str = "flat", segments: list | None = None, title: str | None = None) -> dict:
    if variant == "bnp":
        if not segments:
            raise ValueError("BNP long run needs segments")
        steps = [step("Schłodzenie" if i and seg[1] == "easy" else f"Odcinek {i + 1}", seg[1], dist=seg[0] * 1000)
                 for i, seg in enumerate(segments)]
        total = sum(seg[0] for seg in segments)
        return workout("long", title or f"BNP {total:g} km", steps,
                       "Bieg z narastającą prędkością: każdy odcinek szybciej od poprzedniego.")
    if variant == "segments":
        if not segments:
            raise ValueError("segmented long run needs segments")
        steps = [step(INTENSITY_LABEL.get(seg[1], seg[1]).capitalize(), seg[1], dist=seg[0] * 1000) for seg in segments]
        total = sum(seg[0] for seg in segments)
        fast = [f"{seg[0]:g} km {INTENSITY_LABEL.get(seg[1], seg[1])}" for seg in segments if seg[1] != "easy"]
        return workout("long", title or f"LONG {total:g} km ({', '.join(fast)})", steps,
                       "Długi bieg z odcinkami w zadanym tempie, reszta spokojnie.")
    if variant == "arytmia":
        blocks = int((km - 4) // 3)
        rest = km - 4 - blocks * 3
        steps = [step("Rozgrzewka", "easy", dist=3000),
                 repeat(blocks, [step("Spokojnie", "easy", dist=2000), step("II zakres", "iiz", dist=1000)])]
        if rest > 0:
            steps.append(step("Spokojnie", "easy", dist=rest * 1000))
        steps += cooldown(1)
        return workout("long", title or f"LONG {km:g} km ARYTMIA", steps,
                       f"Długie wybieganie ze zmianami tempa: {blocks} x (2 km spokojnie + 1 km II zakres).")
    if variant != "flat":
        raise ValueError(f"unknown long-run variant '{variant}'")
    return workout("long", title or "LONG PŁASKO", [step("Długie wybieganie", "easy", dist=km * 1000)],
                   f"{km:g} km spokojnie, płaska trasa.")


# --- quality ---------------------------------------------------------------

@template("zb")
def zb(reps: int, on: int, off: int) -> dict:
    main = repeat(reps, [step("Mocno", "vo2", dur=on), step("Trucht", "jog", dur=off)])
    return workout("quality", f"ZB {reps} x ({fmt_dur(on)} + {fmt_dur(off)})", warmup(4) + [main] + cooldown(2),
                   "Zabawa biegowa w stałym cyklu. Odcinki żwawo w intensywności 3-5 km, przerwy truchtem.")


@template("zb_ladder")
def zb_ladder(sets: int) -> dict:
    block = [step("Mocno 2'", "vo2", dur=120), step("Trucht", "jog", dur=60),
             step("Mocno 1'", "vo2", dur=60), step("Trucht", "jog", dur=30),
             step('Mocno 30"', "vo2", dur=30), step("Trucht", "jog", dur=30)]
    return workout("quality", f"ZB {sets} x (2' p. 1' + 1' p. 30\" + 30\" p. 30\")",
                   warmup(4) + [repeat(sets, block)] + cooldown(2),
                   "Drabinka: odcinki skracają się, przerwy o połowę krótsze od odcinka.")


def repetitions(count: int, intensity: str, dist: float | None = None, dur: float | None = None,
                rec: float | None = None, rec_s: float | None = None, rec_int: str = "jog", title: str | None = None,
                strides: int = 3, description: str = "") -> dict:
    """Repetitions by distance or duration with a recovery by distance or duration."""
    goal = fmt_dist(dist) if dist else fmt_dur(dur)
    work = step(INTENSITY_LABEL.get(intensity, intensity).capitalize(), intensity, dist=dist, dur=dur)
    main = repeat(count, [work, recovery(rec, rec_s, rec_int)])
    label = TITLE_LABEL.get(intensity, intensity.upper())
    return workout("quality", title or f"{label}: {count} x ({goal} + p. {rec_label(rec, rec_s)})",
                   warmup(3, strides=strides) + [main] + cooldown(2),
                   description or f"Odcinki w tempie: {INTENSITY_LABEL.get(intensity, intensity)}.")


@template("reps")
def reps_template(reps: int, intensity: str, dist: float | None = None, dur: float | None = None,
                  rec: float | None = None, rec_s: float | None = None, rec_int: str = "jog",
                  title: str | None = None, strides: int = 3, description: str = "") -> dict:
    return repetitions(reps, intensity, dist, dur, rec, rec_s, rec_int, title, strides, description)


@template("prog")
def prog(reps: int, dist: float, rec: float = 200, rec_s: float | None = None) -> dict:
    return repetitions(reps, "threshold", dist=dist, rec=rec, rec_s=rec_s,
                       title=f"PRÓG: {reps} x ({fmt_dist(dist)} + p. {rec_label(rec, rec_s)})",
                       description="Odcinki w tempie progowym. Równo, ostatni nie wolniej niż pierwszy.")


@template("vo2")
def vo2(reps: int, dist: float, rec: float = 200, rec_s: float | None = None) -> dict:
    return repetitions(reps, "vo2", dist=dist, rec=rec, rec_s=rec_s,
                       title=f"VO2 max: {reps} x ({fmt_dist(dist)} + p. {rec_label(rec, rec_s)})",
                       description="Odcinki ok. tempa na 5 km, przerwa truchtem.")


@template("alt")
def alt(reps: int, on: float, off: float) -> dict:
    main = repeat(reps, [step("H", "threshold", dist=on), step("L", "float", dist=off)])
    title = f"PRÓG: {reps} x ({on / 1000:g} km H / {off / 1000:g} L)".replace(".", ",")
    return workout("quality", title, warmup(4) + [main] + cooldown(1.5),
                   "Zmiany tempa bez zatrzymania: H w tempie progowym, L płynnie, wyraźnie wolniej, ale nie trucht.")


@template("cont")
def cont(km: float, intensity: str, title: str | None = None) -> dict:
    label = INTENSITY_LABEL.get(intensity, intensity)
    main = step(label.capitalize(), intensity, dist=km * 1000)
    return workout("quality", title or f"{TITLE_LABEL.get(intensity, intensity.upper())} {km:g} KM",
                   warmup(3) + [main] + cooldown(2), f"{km:g} km ciągłym tempem ({label}).")


@template("tempo")
def tempo(minutes: int, intensity: str = "threshold", title: str | None = None) -> dict:
    label = INTENSITY_LABEL.get(intensity, intensity)
    main = step(label.capitalize(), intensity, dur=minutes * 60)
    return workout("quality", title or f"TEMPO {minutes}' ({label})", warmup(3) + [main] + cooldown(2),
                   f"{minutes}' ciągłym tempem ({label}).")


@template("tempo_reps")
def tempo_reps(reps: int, km: float, rec: float, intensity: str = "half", title: str | None = None) -> dict:
    main = repeat(reps, [step(INTENSITY_LABEL.get(intensity, intensity).capitalize(), intensity, dist=km * 1000),
                         step("Przerwa", "float", dist=rec)])
    label = TITLE_LABEL.get(intensity, intensity.upper())
    return workout("quality", title or f"{label}: {reps} x {km:g} km (p. {fmt_dist(rec)} płynnie)",
                   warmup(3, strides=3) + [main] + cooldown(1.5),
                   f"Odcinki w tempie: {INTENSITY_LABEL.get(intensity, intensity)}, przerwa płynnym biegiem.")


@template("cross")
def cross(minutes: int, sprints: int = 0) -> dict:
    steps = warmup(3) + [step("Teren pagórkowaty", "hills", dur=minutes * 60)]
    title = f"CROSS {minutes}'"
    if sprints:
        steps.append(repeat(sprints, [step("Sprint pod górę", "strides", dur=10), step("Powrót marszem", "jog", dur=50)]))
        title += " + SPRINTY"
    return workout("quality", title, steps + cooldown(2),
                   "Ciągły bieg w terenie z podbiegami, wysiłek umiarkowany, podbiegi mocniej, bez zatrzymywania.",
                   tags=("hills",))


@template("upflat")
def upflat(minutes: int, final_up: bool = False) -> dict:
    up = round(minutes * 0.4)
    main = [step("UP: podbiegi", "hills", dur=up * 60), step("FLAT: płasko", "iiz", dur=(minutes - up) * 60)]
    title = f"UP -> FLAT {minutes}'"
    if final_up:
        main.append(step("UP: podbieg", "hills", dur=300))
        title += " -> UP"
    return workout("quality", title, warmup(3) + main + cooldown(2),
                   "Najpierw podbiegi, potem płasko w II zakresie, ciągłe przejście bez przerwy.", tags=("hills",))


@template("hill_reps")
def hill_reps(reps: int, dur: int, title: str | None = None) -> dict:
    main = repeat(reps, [step("Pod górę", "hills_hard", dur=dur), step("Zbieg truchtem", "jog", dur=int(dur * 1.5))])
    return workout("quality", title or f"PODBIEGI: {reps} x {fmt_dur(dur)}", warmup(3) + [main] + cooldown(2),
                   "Mocno pod górę (skip, sprężyste odbicie), zbieg truchtem jako przerwa.", tags=("hills",))


@template("race")
def race(km: float, title: str, intensity: str) -> dict:
    return workout("race", title, warmup(3, strides=3) + [step("Start", intensity, dist=km * 1000)] + cooldown(1.5),
                   "Zawody.")


@template("gym")
def gym(note: str = "") -> dict:
    out = workout("gym", "SIŁOWNIA", [], note or "Siła ogólna, tętno regeneracyjne.")
    out["duration_min"] = 45
    return out


@template("rest")
def rest() -> dict:
    return workout("rest", "Odpoczynek", [])
