"""Tests for health.py (item D of docs/realism-plan.md; not wired into the engine yet).

The calibration class simulates 1000 reference athlete-seasons per sex with the full weekly health
model (about 20 s); the re-derivation test re-runs calibrate() (about 35 s).
"""
import math
import random
import unittest

import health as h
import training as tr

LIB = h.REFERENCE_LIBRARY


def week_of(plan, gender="M", history=(), done=None):
    return tr.simulate_week(plan, LIB, gender, 0.0, 0.0, list(history), done)


class TestCalibration(unittest.TestCase):
    """Reference squad (about 12 h/week, Matzka-shaped programme, engine fragility spread)."""

    @classmethod
    def setUpClass(cls):
        cls.raw = {g: h.squad_seasons(g, 1000, seed=7) for g in ("M", "W")}
        cls.rows = {g: h.summarise(r, g) for g, r in cls.raw.items()}
        cls.all = h.summarise(cls.raw["M"] + cls.raw["W"])

    def test_rate_per_1000h_matches_gao(self):
        self.assertLess(abs(self.all["rate_per_1000h"] / h.RATE_ALL - 1), 0.20, self.all["rate_per_1000h"])
        for g in ("M", "W"):
            rate = self.rows[g]["rate_per_1000h"]
            self.assertLess(abs(rate / h.RATE_PER_1000H[g] - 1), 0.20, (g, rate))

    def test_reference_volume_is_about_12_hours(self):
        planned = sum(week_of(h.reference_plan(w))["minutes"] for w in range(1, 53)) / 52 / 60
        self.assertAlmostEqual(planned, 12.0, delta=0.6)
        self.assertGreater(self.all["hours_per_week"], 9.5)      # done, after injuries and illness

    def test_injured_share(self):
        """Gao's 53.9% (kayak) comes from athletes training about 28-39 h/week. At the reference
        squad's exposure, the share consistent with the published per-hour rate is
        1 - exp(-rate x hours); the simulation must match that within +-20%. The raw 53.9% is
        documented as not reachable at 12 h/week (docs/health-and-life.md)."""
        hours_year = self.all["hours_per_week"] * 52
        consistent = 1 - math.exp(-h.RATE_ALL / 1000 * hours_year)
        share = self.all["injured_share"]
        self.assertLess(abs(share / consistent - 1), 0.20, (share, consistent))
        self.assertLess(share, h.INJURED_SHARE_KAYAK)

    def test_site_shares_within_5_points(self):
        for g in ("M", "W"):
            shares = self.rows[g]["site_shares"]
            expected = dict(tr.INJURY_SITES[g], other=100 - sum(tr.INJURY_SITES[g].values()))
            for site, pct in expected.items():
                self.assertLess(abs(shares.get(site, 0.0) - pct), 5.0, (g, site, shares))

    def test_most_injuries_follow_a_niggle(self):
        self.assertGreater(self.all["after_niggle"], 0.5)
        self.assertLess(abs(self.all["after_niggle"] - h.NIGGLE_SHARE), 0.10)

    def test_illness_rate_is_plausible(self):
        self.assertTrue(0.2 < self.all["illness_per_season"] < 1.5, self.all["illness_per_season"])

    def test_exploit_max_load(self):
        mx = h.summarise(h.squad_seasons("M", 300, 7, "max") + h.squad_seasons("W", 300, 7, "max"))
        per_athlete_ref = self.all["injuries"] / self.all["athletes"]
        self.assertGreater(mx["injuries"] / mx["athletes"], 4 * per_athlete_ref)
        self.assertGreater(mx["rate_per_1000h"], 3 * self.all["rate_per_1000h"])

    def test_exploit_rest(self):
        rest = h.summarise(h.squad_seasons("M", 300, 7, "rest") + h.squad_seasons("W", 300, 7, "rest"))
        self.assertEqual(rest["injuries"], 0)
        self.assertEqual(rest["hours_per_week"], 0.0)


class TestCalibrationConstants(unittest.TestCase):
    def test_rederive_normalisers(self):
        fit = h.calibrate()          # same defaults as the stored constants
        self.assertAlmostEqual(fit["niggle_gain"], h.NIGGLE_GAIN, delta=0.01 * h.NIGGLE_GAIN)
        for g in ("M", "W"):
            self.assertAlmostEqual(fit["injury"][g], h.INJURY_NORMALISER[g], delta=0.01 * h.INJURY_NORMALISER[g])
            self.assertAlmostEqual(fit["niggle"][g], h.NIGGLE_NORMALISER[g], delta=0.01 * h.NIGGLE_NORMALISER[g])
            self.assertEqual(fit["strain"][g], h.STRAIN_REF[g])

    def test_other_seed_agrees(self):
        fit = h.calibrate(seasons=300, seed=3, iterations=3)
        for g in ("M", "W"):
            self.assertLess(abs(fit["injury"][g] / h.INJURY_NORMALISER[g] - 1), 0.12, fit)


class TestHazard(unittest.TestCase):
    def setUp(self):
        self.plan = h.reference_plan(1)
        self.week = week_of(self.plan, history=[1500] * 3)
        self.state = h.new_state("M", 1.0)
        self.tol = tr.tolerance(17, 1, "M")

    def test_multipliers_match_training_injury_risk(self):
        for niggle in (False, True):
            base = tr.INJURY_PER_1000H["M"] / 1000 * self.week["minutes"] / 60
            mine = base * h.load_multiplier(self.week, self.tol) * h.individual_factor(0.8, 2) * (3 if niggle else 1)
            theirs = tr.injury_risk(self.week, self.tol, 0.8, 2, "M", niggle)
            if theirs < 0.25:
                self.assertAlmostEqual(mine, theirs, places=12)

    def test_renormalised_hazard(self):
        raw = h._raw(self.week, self.state, self.tol, 1)
        lam = 0.74 / 1000 * raw / h.INJURY_NORMALISER["M"]
        self.assertAlmostEqual(h.weekly_injury_hazard(self.week, self.state, self.tol), 1 - math.exp(-lam))

    def test_niggle_multiplies_by_three_at_full_load(self):
        s = dict(self.state, niggle={"site": "shoulder", "weeks": 1})
        full = h.weekly_injury_hazard(self.week, s, self.tol, volume_factor=1.0)
        cut = h.weekly_injury_hazard(self.week, s, self.tol, volume_factor=0.6)
        none = h.weekly_injury_hazard(self.week, self.state, self.tol)
        lam = lambda p: -math.log(1 - p)
        self.assertAlmostEqual(lam(full) / lam(cut), 3.0, places=6)
        self.assertAlmostEqual(lam(cut) / lam(none), h.NIGGLE_GAIN, places=6)

    def test_no_hazard_without_training_or_when_out(self):
        rest = week_of(h.REST_PLAN, history=[1500] * 3)
        self.assertEqual(h.weekly_injury_hazard(rest, self.state, self.tol), 0.0)
        out = dict(self.state, injury={"site": "knee", "length": 2, "weeks_left": 2})
        self.assertEqual(h.weekly_injury_hazard(self.week, out, self.tol), 0.0)
        self.assertEqual(h.weekly_niggle_hazard(self.week, out, self.tol), 0.0)

    def test_return_ramp_removes_floor_spike(self):
        """review-findings item 3: zero weeks then a normal week read as a spike from the 150 floor."""
        usual = self.week["weekly_trimp"]
        back = week_of(h._with_load(self.plan, 0.5), history=[0.0, 0.0, 0.0])
        self.assertGreater(back["ratio"], 2.0)                          # the old reading
        s = dict(self.state, usual=usual, guard=[0.5, 0.75, 1.0, 1.0, 1.0, 1.0], ramp=[0.5, 0.75])
        self.assertAlmostEqual(h.effective_ratio(back, s), 1.0, places=6)
        jump = week_of(self.plan, history=[0.0, 0.0, 0.0])              # ignoring the ramp still spikes
        self.assertAlmostEqual(h.effective_ratio(jump, s), 2.0, places=6)

    def test_return_plan(self):
        self.assertEqual(h.return_plan({"length": 1}), [0.75])
        self.assertEqual(h.return_plan({"length": 3}), [0.5, 0.75])
        self.assertEqual(h.return_plan({"length": 8}), [0.5, 0.5, 0.75, 0.75])
        for weeks in tr.INJURY_WEEKS:
            plan = h.return_plan({"length": weeks})
            self.assertEqual(plan, sorted(plan))
            self.assertTrue(all(0 < f < 1 for f in plan))


class TestRestrictions(unittest.TestCase):
    def test_every_site_covered(self):
        sites = set(tr.OTHER_SITES) | {"other"}
        for g in tr.INJURY_SITES.values():
            sites |= set(g)
        self.assertTrue(sites <= set(h.RESTRICTIONS), sites - set(h.RESTRICTIONS))
        self.assertEqual(h.allowed_modes({"site": "unknown thing"}), h.allowed_modes("other"))

    def test_named_rules(self):
        self.assertEqual(h.allowed_modes({"site": "shoulder"}), {"gym"})
        self.assertEqual(h.restriction("shoulder")["gym"], "lower")
        self.assertNotIn("gym", h.allowed_modes("lower back"))
        self.assertEqual(h.allowed_modes("wrist"), {"drills"})
        self.assertEqual(h.allowed_modes(None), h.ALL_MODES)

    def test_restricted_done(self):
        plan = h.reference_plan(1)
        done = h.restricted_done(plan, LIB, {"site": "wrist"})
        for d, names in enumerate(plan["week"]):
            for i in range(tr.SESSIONS_PER_DAY):
                expect = i < len(names) and LIB[names[i]]["mode"] == "drills"
                self.assertEqual(done[d][i], expect)
        week = week_of(plan, done=done)
        self.assertEqual(week["gym_minutes"], 0.0)
        self.assertFalse(h.session_allowed(LIB["vo2"], "lower back"))     # zone 5 above the cap
        self.assertTrue(h.session_allowed(LIB["tempo"], "lower back"))


class TestIllness(unittest.TestCase):
    def test_foster_strain(self):
        week = week_of(h.reference_plan(1))
        days = week["days"]
        mean = sum(days) / 7
        sd = math.sqrt(sum((d - mean) ** 2 for d in days) / 7)
        self.assertAlmostEqual(week["monotony"], mean / sd)
        self.assertAlmostEqual(h.strain(week), sum(days) * mean / sd)

    def test_formula(self):
        week = week_of(h.reference_plan(1))
        s = h.strain(week)
        p = h.illness_chance(week, "M", winter=1.0, exam=True)
        self.assertAlmostEqual(p, 0.004 * (1 + s / h.STRAIN_REF["M"]) * 2 * 2)
        rest = week_of(h.REST_PLAN)
        self.assertAlmostEqual(h.illness_chance(rest, "W"), 0.004)

    def test_length(self):
        rng = random.Random(1)
        lengths = [h.illness_length(rng) for _ in range(4000)]
        self.assertEqual(set(lengths), {1, 2})
        self.assertAlmostEqual(lengths.count(2) / 4000, h.ILLNESS_TWO_WEEKS, delta=0.03)


class TestWeek(unittest.TestCase):
    def setUp(self):
        self.week = week_of(h.reference_plan(1), history=[1500] * 3)
        self.tol = tr.tolerance(17, 1, "W")

    def test_pure_and_deterministic(self):
        s = h.new_state("W", 1.2)
        before = repr(s)
        a = h.health_week(random.Random(5), s, self.week, self.tol)
        b = h.health_week(random.Random(5), s, self.week, self.tol)
        self.assertEqual(a, b)
        self.assertEqual(repr(s), before)

    def test_injury_after_niggle_keeps_site_and_starts_ramp_later(self):
        s = h.new_state("W", 1.0)
        s["niggle"] = {"site": "wrist", "weeks": 2}
        s["recent"] = [1500.0] * 3
        rng = random.Random(0)
        while True:   # force an injury by retrying with a fresh seed
            new, events = h.health_week(rng, s, self.week, self.tol, volume_factor=1.0)
            if new["injury"]:
                break
        self.assertEqual(new["injury"]["site"], "wrist")
        self.assertTrue(new["injury"]["after_niggle"])
        self.assertIsNone(new["niggle"])
        self.assertAlmostEqual(new["usual"], (3000.0 + self.week["weekly_trimp"]) / 3)   # incl. the injury week
        for _ in range(new["injury"]["length"]):
            new, _ = h.health_week(rng, new, self.week, self.tol)
        self.assertIsNone(new["injury"])
        self.assertEqual(new["ramp"], h.return_plan({"length": events[0]["length"]}))

    def test_niggle_resolves_faster_with_less_load(self):
        self.assertGreater(h.niggle_resolve_chance(0.6), h.niggle_resolve_chance(1.0))
        self.assertGreater(h.niggle_resolve_chance(0.0), h.niggle_resolve_chance(0.6))

    def test_coach_signals(self):
        s = h.new_state("M", 1.0)
        self.assertEqual(h.coach_signals(s), {"niggle": False, "injured": False, "ill": False})
        s["niggle"] = {"site": "knee", "weeks": 1}
        self.assertTrue(h.coach_signals(s)["niggle"])


if __name__ == "__main__":
    unittest.main()
