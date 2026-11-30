"""Tests for adaptation.py: calibration targets with pass bands, determinism, monotonicity, bounds,
age rules and the responder spread. Run: python3 -m unittest -q test_adaptation"""
import math
import random
import unittest
from dataclasses import replace

import adaptation as ad
import physiology as ph
import training as tr


def within(test, value, band, label):
    test.assertTrue(band[0] <= value <= band[1], f"{label}: {value:.3f} not in {band}")


class Calibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.detrain = ad.detraining_protocol()
        cls.strength = ad.strength_protocol()
        cls.taper = ad.taper_protocol()
        cls.season = ad.season_protocol()

    def test_detraining_rest(self):
        # Garcia-Pallares 2009: 5 weeks of rest, power at VO2max -7.9% (mapped to cp); +-2 points.
        within(self, self.detrain["rest_cp"], ad.PASS["detrain_rest_cp"], "rest cp")

    def test_detraining_reduced(self):
        # 5 weeks at about 20% volume: -3.9%; +-2 points. Reduced training must lose less than rest.
        within(self, self.detrain["reduced_cp"], ad.PASS["detrain_reduced_cp"], "reduced cp")
        for c in ("cp", "fmax"):
            self.assertLess(abs(self.detrain[f"reduced_{c}"]), abs(self.detrain[f"rest_{c}"]))

    def test_strength_kept_longer_than_aerobic_power(self):
        # game assumption (tau fmax = 1.5 tau cp): strength fades more slowly than aerobic power.
        self.assertLess(abs(self.detrain["rest_fmax"]), abs(self.detrain["rest_cp"]))

    def test_strength_block(self):
        # Kristiansen 2023: 6 weeks, 1RM +7.6% (pass +5 to +10%).
        within(self, self.strength["train_fmax"], ad.PASS["strength_1rm"], "1RM")

    def test_strength_elasticity_200m(self):
        # 200 m time change per 1.4% strength gain within 0.15-0.45% (Pickett 2018 centre 0.3%).
        within(self, self.strength["elasticity_200"], ad.PASS["elasticity_200"], "elasticity")
        self.assertLess(self.strength["train_200m"], 0.0)
        self.assertGreater(self.strength["train_200m"], -2.5)   # strength alone gives about 1%, not more

    def test_maintenance_roughly_holds_strength(self):
        # Kristiansen 2023 MAIN group (2 sessions/wk): +1.4%, not significant. Must roughly hold.
        self.assertGreater(self.strength["main_fmax"], -1.0)
        self.assertLess(self.strength["main_fmax"], 2.5)
        self.assertLess(self.strength["main_fmax"], self.strength["train_fmax"])

    def test_taper(self):
        # Bosquet 2007 design, Mujika & Padilla 2003 size: 2-week taper +1 to +4%.
        within(self, self.taper["taper"], ad.PASS["taper"], "taper")
        # Two weeks of full rest is worse than the taper (fatigue unmasks, but capacities fade).
        self.assertLess(self.taper["rest2"], self.taper["taper"])

    def test_season_time_trial(self):
        # Matzka 2022: paired season change about -4% (pass -2 to -7%).
        within(self, self.season["season_tt"], ad.PASS["season_tt"], "season 1500 m")

    def test_season_women_also_in_band(self):
        within(self, ad.season_protocol(sex="W")["season_tt"], ad.PASS["season_tt"], "season women")

    def test_reference_week_matches_matzka(self):
        z = ad.zone_split()
        for got, want in zip(z["split"], (85, 10, 5)):
            self.assertLessEqual(abs(got - want), 5.0, z)
        self.assertLessEqual(abs(z["hours"] - 12.3), 1.8)          # 12.3 +- 1.8 h incl. 0.6 h "other"
        self.assertTrue(5.6 <= z["water_sessions"] <= 8.7)
        week = ad.reference_programme_week()
        self.assertEqual(set(week["stimulus"]), set(tr.DOSE))
        d = ad.dose_from_week(week)
        for c in ad.CAPS:
            self.assertAlmostEqual(d[c], 1.0, places=9)             # dose 1.0 = reference week

    def test_elite_profile_is_reference_equilibrium(self):
        t = ad.median_traits("M")
        caps = ad.initial_capacities(t, 25.0, 1.0)
        for c in ad.CAPS:
            self.assertAlmostEqual(getattr(caps, c), getattr(ph.ELITE["M"], c), delta=1e-6 * getattr(caps, c))


class Responders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spread = ad.responder_spread(200)

    def test_heritage_cv(self):
        # Bouchard & Rankinen 2001: HERITAGE VO2max gain 384 +- 202 mL, CV 0.53. Simulated CV of the cp
        # gain in the HERITAGE-like protocol must be about 0.5.
        within(self, self.spread["heritage_cp_cv"], ad.PASS["aerobic_cv"], "HERITAGE-like cp CV")
        self.assertGreater(self.spread["heritage_cp_min"], 0.0)   # floored near zero, no losses

    def test_season_spread_visible(self):
        s = self.spread
        print(f"\n  season 1500 m CV over 200 seeds: {s['season_tt_cv']:.3f} "
              f"(mean {s['season_tt_mean']:+.2f}%, range {s['season_tt_fastest']:+.2f} to "
              f"{s['season_tt_slowest']:+.2f}%); HERITAGE-like cp CV {s['heritage_cp_cv']:.3f}")
        self.assertTrue(0.05 <= s["season_tt_cv"] <= 0.6, s)
        self.assertLess(s["season_tt_fastest"], s["season_tt_slowest"] - 1.0)
        within(self, s["season_tt_mean"], ad.PASS["season_tt"], "season mean over seeds")


class Properties(unittest.TestCase):
    def test_determinism(self):
        start = ad.initial_capacities(ad.median_traits("W"), 17, 0.5)
        a = ad.new_traits(random.Random(7), start, 17, "W", 80)
        b = ad.new_traits(random.Random(7), start, 17, "W", 80)
        self.assertEqual(a, b)
        self.assertEqual(ad.season_protocol(traits=a, sex="W"), ad.season_protocol(traits=b, sex="W"))
        self.assertNotEqual(a, ad.new_traits(random.Random(8), start, 17, "W", 80))

    def test_more_dose_more_gain_with_diminishing_return(self):
        t = ad.median_traits("M")
        caps = ad.initial_capacities(t, 22.0, 0.3)
        for c in ad.CAPS:
            gains = []
            for d in [0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0]:
                new = ad.adapt_week(caps, t, {c: d}, 1.0, 22.0)
                gains.append(getattr(new, c) - getattr(caps, c))
            for lo, hi in zip(gains, gains[1:]):
                self.assertGreaterEqual(hi, lo - 1e-12, (c, gains))
            steps = [hi - lo for lo, hi in zip(gains[1:5], gains[2:5])]   # equal 0.25 steps
            for s1, s2 in zip(steps, steps[1:]):
                self.assertLess(s2, s1 + 1e-12, (c, steps))

    def test_partial_dose_partial_fade(self):
        t = ad.median_traits("M")
        caps = ad.initial_capacities(t, 25.0, 1.0)
        rest = ad.adapt_week(caps, t, {c: 0.0 for c in ad.CAPS}, 1.0, 25.0)
        part = ad.adapt_week(caps, t, {c: 0.3 for c in ad.CAPS}, 1.0, 25.0)
        for c in ad.CAPS:
            self.assertLess(getattr(rest, c), getattr(part, c))
            self.assertLessEqual(getattr(part, c), getattr(caps, c))

    def test_freshness_scales_gain(self):
        t = ad.median_traits("M")
        caps = ad.initial_capacities(t, 22.0, 0.3)
        tired = ad.adapt_week(caps, t, {"cp": 1.0}, 0.5, 22.0)
        fresh = ad.adapt_week(caps, t, {"cp": 1.0}, 1.0, 22.0)
        self.assertLess(tired.cp, fresh.cp)
        self.assertGreater(ad.freshness_from_load(100, 60, 120), ad.freshness_from_load(100, 160, 120))

    def test_bounds_never_crossed(self):
        rng = random.Random(3)
        for i in range(40):
            sex = rng.choice("MW")
            start = ad.initial_capacities(ad.median_traits(sex), 16, rng.uniform(0, 1.5))
            t = ad.new_traits(rng, start, 16, sex, rng.uniform(30, 100))
            age = rng.uniform(15, 30)
            caps = ad.initial_capacities(t, age, rng.uniform(0, 2))
            for w in range(150):
                dose = {c: rng.choice([0.0, rng.uniform(0, 5)]) for c in ad.CAPS}
                caps = ad.adapt_week(caps, t, dose, rng.uniform(0, 1.2), age)
                age += 1 / 52 * 4      # age fast to cross maturation and ageing boundaries
                for c in ad.CAPS:
                    v = getattr(caps, c)
                    self.assertLessEqual(v, ad.ceiling_at(t, c, age - 4 / 52) + 1e-9)
                    self.assertGreaterEqual(v, ad.floor_at(t, c, age - 4 / 52) - 1e-9)
                self.assertTrue(ad.EFF_FLOOR <= caps.eff <= ad.EFF_MAX)

    def test_juniors_adapt_faster_towards_a_rising_ceiling(self):
        self.assertGreater(ad.youth_factor(16), ad.youth_factor(21))
        self.assertGreater(ad.youth_factor(21), ad.youth_factor(30))
        t = ad.median_traits("M")
        for c in ("cp", "wprime", "fmax"):
            self.assertLess(ad.ceiling_at(t, c, 16), ad.ceiling_at(t, c, 18))
            self.assertLess(ad.ceiling_at(t, c, 18), ad.ceiling_at(t, c, 21) + 1e-9)
        # Same relative gap: the 17-year-old closes more of it in a week than the 26-year-old.
        g = {}
        for age in (17, 26):
            caps = ad.initial_capacities(t, age, 0.2)
            new = ad.adapt_week(caps, t, {"cp": 1.0}, 1.0, age)
            gap = ad.target_level(t, "cp", 1.0, age) - caps.cp
            g[age] = (new.cp - caps.cp) / gap
        self.assertGreater(g[17], g[26])

    def test_ageing_hits_wprime_and_fmax_first(self):
        t = ad.median_traits("M")
        loss = {c: 1 - ad.ceiling_at(t, c, 36) / ad.ceiling_at(t, c, 30) for c in ad.POWER_CAPS}
        self.assertGreater(loss["wprime"], loss["fmax"])
        self.assertGreater(loss["fmax"], loss["cp"])
        self.assertGreater(loss["cp"], 0.0)

    def test_performance_multiplier(self):
        self.assertAlmostEqual(ad.performance_multiplier(100, 100), 1 - ad.PARAMS["mask"])
        self.assertEqual(ad.performance_multiplier(100, 50), 1.0)
        self.assertLess(ad.performance_multiplier(100, 140), ad.performance_multiplier(100, 100))
        self.assertTrue(math.isfinite(ad.performance_multiplier(0.0, 50)))
        caps = ph.ELITE["M"]
        fast = ad.race_day_capacities(caps, 1.05)
        self.assertEqual(fast.eff, caps.eff)
        self.assertAlmostEqual(fast.cp, caps.cp * 1.05)

    def test_capacities_stay_usable_by_physiology(self):
        start = ad.initial_capacities(ad.median_traits("M"), 17, 0.5)
        t = ad.new_traits(random.Random(11), start, 17, "M", 60)
        caps = ad.initial_capacities(t, 17, 0.5)
        tt = ph.race_time([caps], "K1", 1500, "M")
        self.assertTrue(300 < tt < 600, tt)


class AthleteTraits(unittest.TestCase):
    """adaptation.py owns k, tau and ceilings; athletes.generate_physiology calls new_traits."""

    def test_ceiling_at_least_starting_capacity_and_scales_with_potential(self):
        import athletes as ath
        for i in range(300):
            sex, age, pot = "MW"[i % 2], 14 + i % 20, 30 + (i * 7) % 70
            a = ath.generate_physiology(random.Random(f"t{i}"), sex, age, pot)
            t = ad.traits_from_athlete(dict(a, gender=sex))
            caps = ath.capacities(a)
            for c in ad.CAPS:
                self.assertGreaterEqual(ad.ceiling_at(t, c, age), getattr(caps, c) - 1e-9, (i, c))
                self.assertLessEqual(ad.floor_at(t, c, age), getattr(caps, c) + 1e-9, (i, c))
            self.assertEqual(t.k, a["k"])
        lo = [ad.new_traits(random.Random(s), ph.ELITE["M"], 25, "M", 40).ceiling["cp"] for s in range(50)]
        hi = [ad.new_traits(random.Random(s), ph.ELITE["M"], 25, "M", 95).ceiling["cp"] for s in range(50)]
        self.assertGreater(sum(hi), sum(lo))
        self.assertTrue(all(c >= ph.ELITE["M"].cp * 1.03 - 1e-9 for c in lo))

    def test_generated_athlete_adapts(self):
        import athletes as ath
        a = ath.generate_physiology(random.Random("adapt-athlete"), "W", 17, 70)
        t = ad.traits_from_athlete(dict(a, gender="W"))
        caps = ath.capacities(a)
        for _ in range(10):
            caps = ad.adapt_week(caps, t, {c: 1.0 for c in ad.CAPS}, 0.9, 17)
        self.assertGreaterEqual(caps.cp, ath.capacities(a).cp)


class Refit(unittest.TestCase):
    def test_refit_reproduces_stored_constants(self):
        """fit_constants() must reproduce PARAMS (rerunnable, deterministic). Skips the 200-seed sigma
        fit for speed; that one is checked by Responders.test_heritage_cv."""
        p, _ = ad.fit_constants(passes=2, fit_sigma=False)
        for group in ("tau", "d0", "rate"):
            for c in ad.CAPS:
                self.assertAlmostEqual(p[group][c], ad.PARAMS[group][c],
                                       delta=2e-3 * abs(ad.PARAMS[group][c]), msg=(group, c))
        self.assertAlmostEqual(p["mask"], ad.PARAMS["mask"], delta=2e-3 * ad.PARAMS["mask"])


if __name__ == "__main__":
    unittest.main()
