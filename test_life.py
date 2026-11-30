"""Tests for life.py (item E of docs/realism-plan.md; not wired into the engine yet)."""
import datetime as dt
import random
import unittest

import life as lf
import training as tr

LIB = {"a": {"mode": "water", "warmup_min": 10, "cooldown_min": 5,
             "sets": [{"reps": 1, "work_min": 40, "rest_min": 0, "zone": 2}]}}
PLAN = {"week": [["a", "a"], ["a"], [], ["a", "a"], ["a"], ["a", "a"], ["a"]], "load": 1.0}
OPEN = {"role": "work", "slots": [[True, True] for _ in range(7)], "exam_weeks": set()}


class TestCalendar(unittest.TestCase):
    def test_week_one_holds_first_of_october(self):
        for year in (2025, 2026, 2027):
            start = lf.season_start(year)
            self.assertEqual(start.weekday(), 0)
            self.assertEqual(lf.week_of(dt.date(year, 10, 1), start), 1)
        self.assertEqual(lf.season_start(2026), dt.date(2026, 9, 28))
        self.assertEqual(lf.season_start(), lf.season_start(lf.DEFAULT_SEASON_YEAR))

    def test_mapping_round_trip_and_months(self):
        start = lf.season_start(2026)
        for w in range(1, 53):
            self.assertEqual(lf.week_of(lf.week_monday(w, start), start), w)
        self.assertEqual(lf.week_month(1, 2026), 10)
        self.assertEqual(lf.week_month(52, 2026), 9)
        self.assertEqual(lf.week_month(1, start), lf.week_month(1, 2026))   # date or year

    def test_winter(self):
        self.assertEqual(lf.winter_factor(1, 2026), 0.0)                    # October
        self.assertEqual(lf.winter_factor(lf.week_of(dt.date(2027, 1, 14), 2026), 2026), 1.0)
        self.assertEqual(lf.winter_factor(lf.week_of(dt.date(2026, 11, 12), 2026), 2026), 0.5)


class TestExams(unittest.TestCase):
    def test_school_exams_follow_official_dates_by_season_year(self):
        for season, (first, last) in ((2025, (dt.date(2026, 5, 7), dt.date(2026, 6, 24))),
                                      (2026, (dt.date(2027, 5, 10), dt.date(2027, 6, 23)))):
            weeks = lf.exam_weeks(random.Random(0), "school", season)
            self.assertIn(lf.week_of(first, season), weeks)
            self.assertIn(lf.week_of(last, season), weeks)
            self.assertNotIn(lf.week_of(first, season) - 1, weeks)
            self.assertNotIn(lf.week_of(last, season) + 1, weeks)
            for w in weeks:
                self.assertIn(lf.week_month(w, season), (5, 6))
        fallback = lf.exam_weeks(random.Random(0), "school", 2030)   # no published timetable: 2027 dates
        self.assertIn(lf.week_of(dt.date(2031, 5, 10), 2030), fallback)
        self.assertIn(lf.week_of(dt.date(2031, 6, 23), 2030), fallback)

    def test_scotland(self):
        weeks = lf.exam_weeks(random.Random(0), "school", 2026, region="scotland")
        self.assertIn(lf.week_of(dt.date(2027, 4, 26), 2026), weeks)
        self.assertNotIn(lf.week_of(dt.date(2027, 6, 21), 2026), weeks)

    def test_uni_and_work(self):
        for seed in range(20):
            weeks = lf.exam_weeks(random.Random(seed), "uni", 2026)
            months = [lf.week_month(w, 2026) for w in weeks]
            self.assertEqual(months.count(1), lf.UNI_JANUARY_WEEKS)
            self.assertEqual(sum(m in (5, 6) for m in months), lf.UNI_SUMMER_WEEKS)
        self.assertEqual(lf.exam_weeks(random.Random(0), "work", 2026), set())


class TestLife(unittest.TestCase):
    def test_roles_by_age(self):
        rng = random.Random(3)
        self.assertEqual({lf.role_for_age(rng, a) for a in (16, 17) for _ in range(50)}, {"school"})
        self.assertEqual({lf.role_for_age(rng, 23) for _ in range(50)}, {"work"})
        roles = [lf.role_for_age(rng, 20) for _ in range(2000)]
        self.assertGreater(roles.count("uni"), 0.65 * 2000)
        self.assertIn("work", roles)
        at18 = {lf.role_for_age(rng, 18) for _ in range(200)}
        self.assertTrue({"school", "uni"} <= at18)

    def test_shape_and_timetable(self):
        for seed in range(30):
            life = lf.make_life(random.Random(seed), 17, 2026)
            self.assertEqual(life["role"], "school")
            self.assertEqual(len(life["slots"]), 7)
            self.assertTrue(all(len(s) == 2 for s in life["slots"]))
            self.assertTrue(all(not life["slots"][d][lf.AM] for d in range(5)))   # school mornings
            self.assertGreaterEqual(sum(life["slots"][d][lf.PM] for d in range(5)), 3)
            self.assertIsInstance(life["exam_weeks"], set)

    def test_deterministic(self):
        a = lf.make_life(random.Random(9), 20, 2026)
        b = lf.make_life(random.Random(9), 20, 2026)
        self.assertEqual(a, b)

    def test_coach_view_has_no_trust(self):
        life = lf.make_life(random.Random(1), 17, 2026)
        view = lf.coach_view(life)
        self.assertEqual(set(view), {"role", "slots", "exam_weeks"})
        self.assertEqual(view["exam_weeks"], sorted(life["exam_weeks"]))


class TestCompliance(unittest.TestCase):
    def test_slot_moves(self):
        life = {"role": "school", "slots": [[False, True], [False, False], [True, False]] + [[True, True]] * 4,
                "exam_weeks": set()}
        self.assertEqual(lf.place_sessions(life, 0, 1), [1])       # morning closed -> evening
        self.assertEqual(lf.place_sessions(life, 0, 2), [None, 1])  # evening already planned -> missed
        self.assertEqual(lf.place_sessions(life, 1, 1), [None])     # both closed
        self.assertEqual(lf.place_sessions(life, 2, 2), [0, None])
        self.assertEqual(lf.place_sessions(life, 3, 2), [0, 1])
        self.assertEqual(lf.place_sessions(life, 3, 0), [])

    def test_done_matrix_feeds_simulate_week(self):
        done = lf.done_matrix(random.Random(2), OPEN, 5, PLAN, trust=60, fatigue=20)
        self.assertEqual(len(done), 7)
        self.assertTrue(all(len(r) == tr.SESSIONS_PER_DAY for r in done))
        self.assertEqual(done[2], (False, False))                    # no session planned
        self.assertEqual(done[1][1], False)
        week = tr.simulate_week(PLAN, LIB, "M", 50, 50, [800] * 3, done)
        self.assertEqual(sum(s["done"] for s in week["sessions"]), sum(map(sum, done)))
        self.assertEqual(lf.done_matrix(random.Random(2), OPEN, 5, PLAN["week"], 60, 20), done)

    def rate(self, life=OPEN, week=5, trust=60, fatigue=20, n=600):
        rng = random.Random(11)
        planned = sum(len(d) for d in PLAN["week"])
        done = sum(sum(map(sum, lf.done_matrix(rng, life, week, PLAN, trust, fatigue))) for _ in range(n))
        return done / (n * planned)

    def test_baseline_about_90_percent(self):
        self.assertAlmostEqual(self.rate(), lf.BASE_COMPLIANCE, delta=0.02)

    def test_trust_fatigue_exams(self):
        self.assertGreater(self.rate(trust=95), self.rate(trust=60))
        self.assertGreater(self.rate(trust=60), self.rate(trust=15))
        self.assertGreater(self.rate(fatigue=20), self.rate(fatigue=90))
        exam = dict(OPEN, exam_weeks={5})
        self.assertAlmostEqual(self.rate(life=exam), lf.BASE_COMPLIANCE * lf.EXAM_COMPLIANCE, delta=0.02)
        self.assertAlmostEqual(self.rate(life=exam, week=6), lf.BASE_COMPLIANCE, delta=0.02)

    def test_closed_timetable_misses_sessions(self):
        school = lf.make_life(random.Random(4), 16, 2026)
        rate = self.rate(life=school, trust=100, fatigue=0)
        self.assertLess(rate, self.rate(trust=100, fatigue=0))


if __name__ == "__main__":
    unittest.main()
