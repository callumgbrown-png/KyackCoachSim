"""Tests for physiology.py (standalone race-time model, not wired into the engine yet)."""
import unittest
from dataclasses import replace

import physiology as ph

EVENTS = [(boat, dist) for (boat, dist) in ph.ELITE_TIMES]
CLUB = ph.Capacities(cp=200.0, wprime=15000.0, fmax=650.0, eff=0.90, mass_kg=78.0)  # game assumption


class TestFit(unittest.TestCase):
    def test_module_constants_reproduce_elite_times(self):
        for boat, dist in EVENTS:
            for i, sex in enumerate(ph.SEXES):
                target = ph.ELITE_TIMES[(boat, dist)][i]
                t = ph.race_time([ph.ELITE[sex]] * ph.CREW[boat], boat, dist, sex)
                self.assertLess(abs(t / target - 1), 0.005, (boat, dist, sex, t, target))

    def test_refit_reproduces_elite_times_and_constants(self):
        fit = ph.fit_all()
        for key, r in fit["residuals"].items():
            self.assertLess(abs(r), 0.005, key)
        self.assertEqual(len(fit["residuals"]), 2 * len(EVENTS))
        for key, c in ph.DRAG.items():
            self.assertAlmostEqual(fit["drag"][key] / c, 1.0, delta=0.001, msg=key)
        for sex in ph.SEXES:
            for field in ("cp", "wprime", "fmax"):
                self.assertAlmostEqual(getattr(fit["profiles"][sex], field)
                                       / getattr(ph.ELITE[sex], field), 1.0, delta=0.001)
        for cond, m in ph.CONDITION_DRAG.items():
            self.assertAlmostEqual(fit["condition_drag"][cond] / m, 1.0, delta=0.001)

    def test_one_k1_hull_for_both_sexes(self):
        self.assertAlmostEqual(ph.DRAG[("K1", "M")], ph.DRAG[("K1", "W")], places=4)

    def test_conditions_reproduce_engine_factors(self):
        for sex in ph.SEXES:
            for dist in ph.DISTANCES:
                calm = ph.race_time([ph.ELITE[sex]], "K1", dist, sex)
                for cond, factor in ph.CONDITION_FACTORS.items():
                    t = ph.race_time([ph.ELITE[sex]], "K1", dist, sex, condition=cond)
                    self.assertAlmostEqual(t / calm, factor, delta=0.003, msg=(sex, dist, cond))


class TestSolver(unittest.TestCase):
    def test_bisection_converges(self):
        for cap, sex in ((ph.ELITE["M"], "M"), (ph.ELITE["W"], "W"), (CLUB, "M")):
            for dist in ph.DISTANCES:
                t = ph.race_time([cap], "K1", dist, sex)
                v = ph.boat_speed(ph.crew_power([cap], t), ph.DRAG[("K1", sex)],
                                  ph.mass_factor([cap]))
                self.assertAlmostEqual(t * v, dist, delta=1e-5)

    def test_deterministic(self):
        crew = [ph.ELITE["W"], CLUB, ph.ELITE["W"], CLUB]
        a = [ph.race_time(crew, "K4", 500, "W", cohesion=55) for _ in range(5)]
        self.assertEqual(len(set(a)), 1)

    def test_extreme_athletes_stay_bracketed(self):
        weak = ph.Capacities(cp=60.0, wprime=4000.0, fmax=150.0, eff=0.85, mass_kg=55.0)
        strong = ph.Capacities(cp=500.0, wprime=40000.0, fmax=2000.0, eff=1.0, mass_kg=110.0)
        for cap in (weak, strong):
            for dist in ph.DISTANCES:
                t = ph.race_time([cap], "K1", dist, "M")
                self.assertTrue(10 < t < 1000, (cap, dist, t))

    def test_crew_size_checked(self):
        with self.assertRaises(ValueError):
            ph.race_time([ph.ELITE["M"]], "K2", 500, "M")

    def test_event_time_wrapper(self):
        self.assertEqual(ph.event_time([ph.ELITE["M"]], "K1_500", "M"),
                         ph.race_time([ph.ELITE["M"]], "K1", 500, "M"))


class TestMonotonic(unittest.TestCase):
    def test_time_falls_as_each_capacity_rises(self):
        for base, sex in ((ph.ELITE["M"], "M"), (ph.ELITE["W"], "W"), (CLUB, "M")):
            for field, step in (("cp", 1.03), ("wprime", 1.05), ("fmax", 1.03), ("eff", 1.01)):
                for dist in ph.DISTANCES:
                    times = []
                    for k in range(5):
                        value = getattr(base, field) * step ** k
                        if field == "eff":
                            value = min(1.0, value)
                        times.append(ph.race_time([replace(base, **{field: value})], "K1", dist, sex))
                    if field == "eff":
                        times = times[:3]    # eff is capped at 1.0
                    for a, b in zip(times, times[1:]):
                        self.assertLess(b, a, (sex, field, dist))

    def test_heavier_is_slower_at_equal_power(self):
        light = ph.race_time([ph.ELITE["M"]], "K1", 500, "M")
        heavy = ph.race_time([replace(ph.ELITE["M"], mass_kg=95.0)], "K1", 500, "M")
        self.assertGreater(heavy, light)

    def test_cohesion_monotonic(self):
        for boat in ("K2", "K4"):
            for sex in ph.SEXES:
                crew = [ph.ELITE[sex]] * ph.CREW[boat]
                times = [ph.race_time(crew, boat, 500, sex, cohesion=c) for c in (0, 25, 50, 75, 100)]
                for a, b in zip(times, times[1:]):
                    self.assertLess(b, a, (boat, sex))

    def test_wind_order(self):
        for boat, dist in EVENTS:
            for sex in ph.SEXES:
                crew = [ph.ELITE[sex]] * ph.CREW[boat]
                head, calm, tail = (ph.race_time(crew, boat, dist, sex, condition=c)
                                    for c in ("headwind", "flat calm", "tailwind"))
                self.assertGreater(head, calm)
                self.assertGreater(calm, tail)


class TestEnergyAndStrength(unittest.TestCase):
    def test_anaerobic_share_order_and_band(self):
        for sex in ph.SEXES:
            s200, s500, s1000 = (ph.anaerobic_share([ph.ELITE[sex]], "K1", d, sex)
                                 for d in ph.DISTANCES)
            self.assertGreater(s200, s500)
            self.assertGreater(s500, s1000)
            self.assertTrue(0.40 <= s200 <= 0.75, (sex, s200))

    def test_strength_elasticity_band(self):
        # Pickett et al. 2018: +1.4% bench press ~ the smallest important change (0.3%) at 200 m.
        for sex in ph.SEXES:
            e = ph.elasticity_200(ph.ELITE[sex], sex)
            self.assertTrue(-0.45 <= e <= -0.15, (sex, e))

    def test_hard_cap_misses_band(self):
        # Documents the spec change: a hard min(P_cp, fmax) makes the 200 m fmax-limited.
        cap, c = ph.fit_elite_profile("M", 0.98, 85.0, p30=ph.ELITE_P30_MEN, cap_exponent=None)
        e = ph.elasticity_200(cap, "M", drag={("K1", "M"): c}, cap_exponent=None)
        self.assertLess(e, -0.45)


if __name__ == "__main__":
    unittest.main()
