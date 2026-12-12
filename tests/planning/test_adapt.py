import unittest

from helpers import PUBLIC_METHODS, season
from trainplan.adapt import apply_adjustments
from trainplan.expand import expand
from trainplan.generator import generate
from trainplan.method import load_method


def base_spec():
    return generate(season(), load_method("default", dirs=PUBLIC_METHODS))


class AdaptTest(unittest.TestCase):
    def test_skip_removes_workout_without_stacking(self):
        spec = base_spec()
        wk = spec["weeks"][4]  # Wed quality
        wed_date = wk["start"][:8] + f"{int(wk['start'][8:]) + 2:02d}"
        # Use locate-safe date from expanded week
        plan_before = expand(spec)
        target_date = next(w["date"] for w in plan_before["weeks"][4]["workouts"] if w["day"] == "wed")
        out = apply_adjustments(spec, [{"id": "A-01", "type": "skip", "date": target_date, "reason": "travel"}])
        self.assertNotIn("wed", out["weeks"][4]["days"])
        self.assertTrue(any("A-01" in d for d in out["weeks"][4]["decisions"]))
        expand(out)

    def test_move_swaps_days_and_warns_on_back_to_back_quality(self):
        spec = base_spec()
        plan = expand(spec)
        # Pick a week with Wed quality and Sat quality; move Wed -> Fri (adjacent to Sat quality)
        wk_idx = next(i for i, w in enumerate(plan["weeks"]) if w["phase"] == "general" and w["metrics"]["quality"] == 2)
        wed_date = next(w["date"] for w in plan["weeks"][wk_idx]["workouts"] if w["day"] == "wed")
        fri_date = next(w["date"] for w in plan["weeks"][wk_idx]["workouts"] if w["day"] == "fri")
        orig_wed = spec["weeks"][wk_idx]["days"]["wed"]["t"]
        out = apply_adjustments(spec, [{"id": "A-02", "type": "move", "from": wed_date, "to": fri_date, "reason": "work"}])
        self.assertEqual(out["weeks"][wk_idx]["days"]["fri"]["t"], orig_wed)
        self.assertTrue(any("back-to-back" in d for d in out["weeks"][wk_idx]["decisions"]))
        expand(out)

    def test_weather_snow_swaps_fast_intervals_to_safe_effort(self):
        spec = base_spec()
        plan = expand(spec)
        wk_idx = next(i for i, w in enumerate(spec["weeks"]) if w["days"].get("wed", {}).get("t") == "prog")
        wed_date = next(w["date"] for w in plan["weeks"][wk_idx]["workouts"] if w["day"] == "wed")
        out = apply_adjustments(spec, [{"id": "A-03", "type": "weather", "date": wed_date, "condition": "snow", "reason": "deep snow"}])
        self.assertEqual(out["weeks"][wk_idx]["days"]["wed"]["t"], "cross")
        expand(out)

    def test_weather_heat_trims_reps_and_adds_cue(self):
        spec = base_spec()
        plan = expand(spec)
        wk_idx = next(i for i, w in enumerate(spec["weeks"]) if w["days"].get("wed", {}).get("t") == "vo2")
        before_reps = spec["weeks"][wk_idx]["days"]["wed"]["reps"]
        wed_date = next(w["date"] for w in plan["weeks"][wk_idx]["workouts"] if w["day"] == "wed")
        out = apply_adjustments(spec, [{"id": "A-04", "type": "weather", "date": wed_date, "condition": "heat", "reason": "28C"}])
        self.assertLess(out["weeks"][wk_idx]["days"]["wed"]["reps"], before_reps)
        self.assertIn("Upał", out["weeks"][wk_idx]["days"]["wed"]["note"])
        expand(out)

    def test_deload_trims_volume_and_keeps_wed_quality(self):
        spec = base_spec()
        wk_idx = next(i for i, w in enumerate(spec["weeks"]) if w["phase"] == "general" and w["days"].get("sat", {}).get("t") != "easy")
        wk_start = spec["weeks"][wk_idx]["start"]
        before_km = expand(spec)["weeks"][wk_idx]["metrics"]["km"]
        out = apply_adjustments(spec, [{"id": "A-05", "type": "deload", "week": wk_start, "reason": "fatigue"}])
        after_km = expand(out)["weeks"][wk_idx]["metrics"]["km"]
        self.assertLess(after_km, before_km)
        self.assertEqual(out["weeks"][wk_idx]["days"]["sat"]["t"], "easy")
        self.assertEqual(out["weeks"][wk_idx]["days"]["wed"]["t"], spec["weeks"][wk_idx]["days"]["wed"]["t"])

    def test_moderate_disruption_clears_days_and_reflows_future_weeks_without_moving_race(self):
        spec = base_spec()
        # Disrupt 5 days in mid-general block
        wk_idx = next(i for i, w in enumerate(spec["weeks"]) if w["phase"] == "general")
        start_date = spec["weeks"][wk_idx]["start"]
        out = apply_adjustments(
            spec,
            [{"id": "A-06", "type": "disruption", "start": start_date, "days": 5, "severity": "moderate", "reason": "cold"}],
        )
        # First 5 days of that week cleared
        for d in ("mon", "tue", "wed", "thu", "fri"):
            self.assertNotIn(d, out["weeks"][wk_idx]["days"])
        # Race week stays anchored at the exact same date
        race_before = next(w["start"] for w in spec["weeks"] if w["phase"] == "race")
        race_after = next(w["start"] for w in out["weeks"] if w["phase"] == "race")
        self.assertEqual(race_before, race_after)
        # Future week got a reflow note
        self.assertTrue(any("Reflowed" in d for w in out["weeks"] for d in w["decisions"]))
        expand(out)

    def test_heavy_disruption_creates_rebuild_week_and_reflows(self):
        spec = base_spec()
        wk_idx = next(i for i, w in enumerate(spec["weeks"]) if w["phase"] == "intro")
        start_date = spec["weeks"][wk_idx]["start"]
        out = apply_adjustments(
            spec,
            [{"id": "A-07", "type": "disruption", "start": start_date, "days": 8, "severity": "heavy", "reason": "flu"}],
        )
        self.assertTrue(any("[powrót]" in w["label"] for w in out["weeks"]))
        self.assertTrue(any("Reflowed" in d for w in out["weeks"] for d in w["decisions"]))
        expand(out)


if __name__ == "__main__":
    unittest.main()
