import unittest
from datetime import date

from helpers import SEASON  # noqa: F401  (sets sys.path)
from trainplan.layout import layout, monday

BEFORE = [["taper", 1], ["specific", 2], ["build2", 4], ["build1", 4], ["base", 3]]
AFTER = [["recovery", 2], ["block", 6]]
RACES = [{"date": "2027-05-02", "priority": "A"}]


def phases(start, end, races=RACES, before=BEFORE, after=AFTER):
    return [(s.start.isoformat(), s.phase, s.index, s.length)
            for s in layout(date.fromisoformat(start), date.fromisoformat(end), races, before, after, "return")]


class LayoutTest(unittest.TestCase):
    def test_counts_back_from_the_a_race(self):
        out = phases("2026-12-07", "2027-05-30")
        by_week = {w: (p, i) for w, p, i, _ in out}
        self.assertEqual(by_week["2027-04-26"], ("race", 0))
        self.assertEqual(by_week["2027-04-19"], ("taper", 0))
        self.assertEqual(by_week["2027-04-05"], ("specific", 0))
        self.assertEqual(by_week["2027-03-08"], ("build2", 0))
        self.assertEqual(by_week["2027-02-08"], ("build1", 0))
        self.assertEqual(by_week["2027-01-18"], ("base", 0))
        self.assertEqual(by_week["2026-12-07"], ("return", 0))
        self.assertEqual(by_week["2027-05-03"], ("recovery", 0))
        self.assertEqual(by_week["2027-05-17"], ("block", 0))

    def test_every_week_assigned_once_and_in_order(self):
        out = phases("2026-12-07", "2027-05-30")
        weeks = [w for w, *_ in out]
        self.assertEqual(weeks, sorted(set(weeks)))

    def test_short_season_trims_the_earliest_phase_and_restarts_its_index(self):
        out = phases("2027-01-25", "2027-05-02")
        self.assertEqual(out[0][1:], ("base", 0, 2))
        self.assertNotIn("return", {p for _, p, _, _ in out})

    def test_last_after_phase_extends_to_the_end(self):
        out = phases("2027-01-04", "2027-08-29")
        self.assertEqual(out[-1][1], "block")
        self.assertGreater(out[-1][2], 5)

    def test_requires_an_a_race(self):
        with self.assertRaises(ValueError):
            phases("2027-01-04", "2027-05-30", races=[{"date": "2027-03-01", "priority": "B"}])

    def test_monday(self):
        self.assertEqual(monday(date(2027, 5, 2)), date(2027, 4, 26))


if __name__ == "__main__":
    unittest.main()
