import unittest

from helpers import PACES
from trainplan import rules
from trainplan.paces import pace_table

TABLE = pace_table(PACES)
BOUNDS = (35, 70)


def draft(days, target=60):
    return rules.WeekDraft(days, target, TABLE, BOUNDS, long_day="sun")


def frame(**over):
    days = {
        "mon": {"t": "gym"},
        "tue": {"t": "easy", "auto": True, "strides": 8},
        "wed": {"t": "prog", "reps": 8, "dist": 1000},
        "thu": {"t": "easy", "auto": True},
        "fri": {"t": "easy", "auto": True},
        "sat": {"t": "cross", "minutes": 30},
        "sun": {"t": "long", "km": 18},
    }
    days.update(over)
    return {k: v for k, v in days.items() if v is not None}


class LimitQualityTest(unittest.TestCase):
    def test_fast_long_counts_as_quality_and_saturday_is_downgraded(self):
        d = draft(frame(sun={"t": "long", "km": 22, "variant": "segments", "segments": [[14, "easy"], [6, "half"], [2, "easy"]]}))
        rules.limit_quality(d, 2, ["sat"])
        self.assertEqual(d.days["sat"]["t"], "easy")
        self.assertIn("long run counts", d.decisions[-1])

    def test_within_limit_nothing_changes(self):
        d = draft(frame())
        rules.limit_quality(d, 2, ["sat"])
        self.assertEqual(d.days["sat"]["t"], "cross")
        self.assertEqual(d.decisions, [])

    def test_three_allowed(self):
        d = draft(frame(thu={"t": "tempo", "minutes": 20, "intensity": "threshold"}))
        rules.limit_quality(d, 3, ["sat", "thu"])
        self.assertEqual(d.days["thu"]["t"], "tempo")


class HillsRuleTest(unittest.TestCase):
    def test_bnp_with_steady_segments_removes_hill_session(self):
        d = draft(frame(sun={"t": "long", "km": 18, "variant": "bnp", "segments": [[8, "easy"], [6, "steady"], [4, "iiz"]]}))
        rules.no_hills_with_progression_long(d)
        self.assertEqual(d.days["sat"], {"t": "easy", "auto": True, "strides": 8})

    def test_alternating_long_run_keeps_hills(self):
        d = draft(frame(sun={"t": "long", "km": 18, "variant": "arytmia"}))
        rules.no_hills_with_progression_long(d)
        self.assertEqual(d.days["sat"]["t"], "cross")

    def test_bnp_with_race_pace_is_left_to_the_quality_limit(self):
        d = draft(frame(sun={"t": "long", "km": 24, "variant": "bnp", "segments": [[10, "easy"], [6, "steady"], [6, "half"], [2, "easy"]]}))
        rules.no_hills_with_progression_long(d)
        self.assertEqual(d.days["sat"]["t"], "cross")


class CapLongTest(unittest.TestCase):
    def test_flat_long_capped_to_share(self):
        d = draft(frame(sun={"t": "long", "km": 24}), target=50)
        rules.cap_long(d, 0.35)
        self.assertEqual(d.days["sun"]["km"], 17)

    def test_bnp_cut_from_easy_then_steady_keeping_race_pace(self):
        d = draft(frame(sun={"t": "long", "km": 24, "variant": "bnp", "segments": [[10, "easy"], [6, "steady"], [6, "half"], [2, "easy"]]}), target=50)
        rules.cap_long(d, 0.35)
        segs = d.days["sun"]["segments"]
        self.assertEqual(sum(s[0] for s in segs), 17)
        self.assertEqual([s for s in segs if s[1] == "half"], [[6, "half"]])

    def test_short_enough_untouched(self):
        d = draft(frame(sun={"t": "long", "km": 16}), target=60)
        rules.cap_long(d, 0.35)
        self.assertEqual(d.decisions, [])


class CapIntensityTest(unittest.TestCase):
    def test_reps_cut_to_cap(self):
        d = draft(frame(wed={"t": "reps", "reps": 6, "dist": 1000, "intensity": "vo2", "rec_s": 180}), target=50)
        rules.cap_intensity(d, {"vo2": 0.08})
        self.assertEqual(d.days["wed"]["reps"], 4)

    def test_no_caps_no_change(self):
        d = draft(frame())
        rules.cap_intensity(d, {})
        self.assertEqual(d.decisions, [])


class FitVolumeTest(unittest.TestCase):
    def test_removes_easy_runs_in_order_before_touching_quality(self):
        d = draft(frame(), target=52)
        before = d.km()
        rules.fit_volume(d, ["fri", "thu", "sat"], (0.05, 3))
        self.assertNotIn("fri", d.days)
        self.assertEqual(d.days["sat"]["t"], "cross")
        self.assertLess(d.km(), before)

    def test_downgrades_quality_only_after_easy_runs_are_gone(self):
        d = draft(frame(), target=40)
        rules.fit_volume(d, ["fri", "thu", "sat"], (0.05, 3))
        self.assertNotIn("fri", d.days)
        self.assertNotIn("thu", d.days)
        self.assertEqual(d.days["sat"]["t"], "easy")

    def test_never_touches_long_or_race(self):
        d = draft({"sun": {"t": "long", "km": 30}}, target=10)
        rules.fit_volume(d, ["sun"], (0.05, 3))
        self.assertEqual(d.days["sun"]["km"], 30)


class RaceWeekFitTest(unittest.TestCase):
    def test_drops_auto_easy_runs_furthest_from_race_first(self):
        days = {"mon": {"t": "easy", "auto": True}, "wed": {"t": "cont", "km": 5, "intensity": "threshold"},
                "thu": {"t": "easy", "auto": True}, "sat": {"t": "easy", "km": 4, "strides": 3},
                "sun": {"t": "race", "km": 21.1, "title": "Half", "intensity": "half"}}
        d = draft(days, target=42)
        rules.fit_race_week(d, "sun", (0.05, 3))
        self.assertNotIn("mon", d.days)
        self.assertIn("sat", d.days)
        self.assertIn("wed", d.days)


class AfterRaceTest(unittest.TestCase):
    def test_drops_first_easy_day_in_order(self):
        d = draft(frame())
        rules.drop_run_after_race(d, ["fri", "thu"])
        self.assertNotIn("fri", d.days)
        self.assertIn("thu", d.days)


if __name__ == "__main__":
    unittest.main()
