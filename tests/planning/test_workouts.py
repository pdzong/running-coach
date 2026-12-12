import unittest

from helpers import PACES  # noqa: F401  (sets sys.path)
from trainplan.expand import easy_minutes, expand_week
from trainplan.measure import extra_km, flatten, is_quality, measure
from trainplan.paces import fmt_dist, fmt_dur, fmt_pace, pace_table, parse_pace
from trainplan.workouts import TEMPLATES, make, step

TABLE = pace_table(PACES)


class PacesTest(unittest.TestCase):
    def test_parse_and_format(self):
        self.assertEqual(parse_pace("4:05"), 245)
        self.assertEqual(fmt_pace(245), "4:05")
        self.assertEqual(fmt_dur(90), "1'30\"")
        self.assertEqual(fmt_dur(120), "2'")
        self.assertEqual(fmt_dur(30), '30"')
        self.assertEqual(fmt_dist(1200), "1,2 km")
        self.assertEqual(fmt_dist(400), "400 m")

    def test_pace_table_orders_fast_first(self):
        self.assertEqual(pace_table({"x": ["6:00", "5:30"]})["x"], (330, 360))


class TemplateTest(unittest.TestCase):
    def test_step_requires_exactly_one_goal(self):
        with self.assertRaises(ValueError):
            step("x", "easy")
        with self.assertRaises(ValueError):
            step("x", "easy", dist=100, dur=10)

    def test_unknown_template_and_bad_params_fail_loudly(self):
        with self.assertRaises(ValueError):
            make("nope", {})
        with self.assertRaises(ValueError):
            make("prog", {"reps": 8, "distance": 1000})

    def test_prog_structure_and_title(self):
        w = make("prog", {"reps": 8, "dist": 1000})
        self.assertEqual(w["title"], "PRÓG: 8 x (1 km + p. 200 m)")
        work = [(s, n) for s, n in flatten(w["steps"]) if s["int"] == "threshold"]
        self.assertEqual(sum(s["dist"] * n for s, n in work), 8000)

    def test_recovery_by_time(self):
        w = make("reps", {"reps": 5, "dist": 1600, "intensity": "threshold", "rec_s": 60})
        self.assertIn("p. 1'", w["title"])
        self.assertTrue(any(s.get("dur") == 60 for s, _ in flatten(w["steps"])))

    def test_easy_is_timed_and_strides_are_extra(self):
        w = measure(make("easy", {"minutes": 45, "strides": 8}), TABLE)
        self.assertEqual(w["title"], "BS 45' + 8 x 100/100 m")
        self.assertAlmostEqual(extra_km(w), 1.6)

    def test_long_variants(self):
        bnp = make("long", {"km": 18, "variant": "bnp", "segments": [[10, "easy"], [6, "steady"], [2, "easy"]]})
        self.assertEqual(bnp["steps"][-1]["name"], "Schłodzenie")
        seg = measure(make("long", {"km": 20, "variant": "segments", "segments": [[12, "easy"], [6, "half"], [2, "easy"]]}), TABLE)
        self.assertTrue(is_quality(seg))
        flat = measure(make("long", {"km": 20}), TABLE)
        self.assertFalse(is_quality(flat))
        with self.assertRaises(ValueError):
            make("long", {"km": 20, "variant": "zigzag"})

    def test_hill_templates_are_tagged(self):
        for name, params in (("cross", {"minutes": 30}), ("upflat", {"minutes": 30}), ("hill_reps", {"reps": 6, "dur": 60})):
            self.assertIn("hills", make(name, params)["tags"], name)

    def test_every_template_registered(self):
        for name in ("easy", "long", "zb", "zb_ladder", "reps", "prog", "vo2", "alt", "cont", "tempo", "tempo_reps",
                     "cross", "upflat", "hill_reps", "race", "gym", "rest"):
            self.assertIn(name, TEMPLATES)

    def test_gym_is_always_45_minutes(self):
        w = measure(make("gym", {}), TABLE)
        self.assertEqual(w["minutes"], 45)


class MeasureTest(unittest.TestCase):
    def test_distance_and_time_from_mid_pace(self):
        w = measure(make("long", {"km": 10}), TABLE)
        self.assertEqual(w["km"], 10.0)
        self.assertEqual(w["minutes"], 58)  # 10 km at 5:45

    def test_easy_minutes_rounds_to_five_and_clamps(self):
        self.assertEqual(easy_minutes(8, TABLE), 45)
        self.assertEqual(easy_minutes(1, TABLE), 35)
        self.assertEqual(easy_minutes(30, TABLE), 70)

    def test_auto_easy_runs_fill_the_target(self):
        week = {"start": "2027-01-04", "target_km": 40, "days": {
            "tue": {"t": "easy", "auto": True}, "thu": {"t": "easy", "auto": True}, "sun": {"t": "long", "km": 16}}}
        out = expand_week(week, TABLE)
        self.assertLessEqual(abs(out["metrics"]["km"] - 40), 2)

    def test_missing_pace_is_reported(self):
        week = {"start": "2027-01-04", "target_km": 10, "days": {"tue": {"t": "cont", "km": 5, "intensity": "warp"}}}
        with self.assertRaisesRegex(ValueError, "warp"):
            expand_week(week, TABLE)


if __name__ == "__main__":
    unittest.main()
