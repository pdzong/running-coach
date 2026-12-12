import json
import unittest

from helpers import PUBLIC_METHODS, season
from trainplan.expand import expand
from trainplan.export import add_structure, polar_payload, summarize
from trainplan.generator import generate, rung
from trainplan.method import list_methods, load_method, merge


def build(method_id="default", **season_changes):
    return generate(season(**season_changes), load_method(method_id, dirs=PUBLIC_METHODS))


class RungTest(unittest.TestCase):
    def test_last_rung_repeats_and_scalars_apply_everywhere(self):
        self.assertEqual(rung([1, 2, 3], 0), 1)
        self.assertEqual(rung([1, 2, 3], 7), 3)
        self.assertEqual(rung(5, 3), 5)
        self.assertIsNone(rung([], 0))


class GeneratorTest(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(json.dumps(build()), json.dumps(build()))

    def test_content_first_sizes_easy_runs_by_time_and_records_signpost(self):
        spec = build()
        intro = next(w for w in spec["weeks"] if w["phase"] == "intro")
        self.assertTrue(intro["content_first"])
        self.assertEqual(intro["days"]["tue"]["minutes"], 50)
        self.assertGreater(intro["target_km"], 50)
        self.assertTrue(any("Content-first" in d for d in intro["decisions"]))

    def test_gym_notes_periodize_by_phase(self):
        spec = build()
        intro = next(w for w in spec["weeks"] if w["phase"] == "intro")
        specific = next(w for w in spec["weeks"] if w["phase"] == "specific")
        self.assertIn("dużym obciążeniem", intro["days"]["mon"]["note"])
        self.assertIn("podtrzymująca", specific["days"]["mon"]["note"])

    def test_race_weeks_are_relative_to_race_day(self):
        spec = build(races=[{"date": "2027-05-01", "name": "Sat Half", "priority": "A", "km": 21.1, "intensity": "half"}])
        race_week = next(w for w in spec["weeks"] if w["phase"] == "race")
        self.assertEqual(race_week["days"]["sat"]["t"], "race")
        self.assertEqual(race_week["days"]["tue"]["title"], "PRÓG 5 KM")  # 4 days before
        self.assertEqual(race_week["days"]["fri"]["minutes"], 25)  # shakeout day before

    def test_week_after_b_race_has_one_run_fewer(self):
        spec = build()
        weeks = spec["weeks"]
        i = next(i for i, w in enumerate(weeks) if w["label"].startswith("Start B"))
        after = weeks[i + 1]
        self.assertTrue(any("one run fewer" in d for d in after["decisions"]))

    def test_quality_limit_holds_across_season(self):
        method = load_method("default", dirs=PUBLIC_METHODS)
        plan = expand(generate(season(), method))
        for week in plan["weeks"]:
            if week["phase"] == "race" or week["label"].startswith("Start"):
                continue
            self.assertLessEqual(week["metrics"]["quality"], method["constraints"]["max_quality"], week["start"])

    def test_overrides_apply_cleanly(self):
        weeks = {"2027-01-04": {"label": "Custom", "days": {"wed": {"t": "easy", "minutes": 40}}}}
        wk = build(weeks=weeks)["weeks"][0]
        self.assertEqual(wk["label"], "Custom")
        self.assertEqual(wk["days"]["wed"]["t"], "easy")
        self.assertEqual(wk["days"]["wed"]["minutes"], 40)


class MethodTest(unittest.TestCase):
    def test_default_method_loads_and_base_is_hidden(self):
        names = list_methods(PUBLIC_METHODS)
        self.assertIn("default", names)
        self.assertNotIn("_base", names)
        method = load_method("default", dirs=PUBLIC_METHODS)
        self.assertEqual(method["id"], "default")

    def test_merge_dicts_recursively_and_replace_lists(self):
        self.assertEqual(merge({"a": {"x": 1, "y": [1]}}, {"a": {"y": [2]}}), {"a": {"x": 1, "y": [2]}})

    def test_invalid_method_is_rejected(self):
        from trainplan.method import validate
        method = load_method("default", dirs=PUBLIC_METHODS)
        method["frame"]["wed"] = "nonsense"
        self.assertTrue(any("unknown slot" in e for e in validate(method)))


class ExportTest(unittest.TestCase):
    def test_polar_payload_and_summary(self):
        plan = expand(build())
        add_structure(plan)
        workout = next(w for wk in plan["weeks"] for w in wk["workouts"] if w["kind"] == "quality")
        payload = polar_payload(workout, plan)
        self.assertEqual(payload["type"], "PHASED")
        self.assertTrue(payload["exerciseTargets"][0]["phases"])
        summary = summarize(plan)
        self.assertGreater(summary["km"], 0)
        self.assertLessEqual(summary["fast_share"], 1)


if __name__ == "__main__":
    unittest.main()
