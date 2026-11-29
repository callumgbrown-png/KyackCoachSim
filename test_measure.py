"""Tests for the measurement layer: athletes.py and monitoring.py (plan item A).

python3 -m unittest -q test_measure       (python3 test_measure.py --report prints the numbers)
"""
import json
import math
import random
import re
import statistics as st
import sys
import unittest
from dataclasses import replace

import athletes as ath
import monitoring as mon
import physiology as ph
import training as tr

# ---------------------------------------------------------------- harness (test-only)
# A small workout library and weekly plans. Game assumptions, only for exercising the layer.
LIB = {k: tr.clean_workout(w) for k, w in {
    "easy": {"mode": "water", "warmup_min": 10, "sets": [{"reps": 1, "work_min": 50, "zone": 2}], "cooldown_min": 5},
    "long": {"mode": "water", "warmup_min": 10, "sets": [{"reps": 1, "work_min": 80, "zone": 1}], "cooldown_min": 5},
    "thr": {"mode": "water", "warmup_min": 15, "sets": [{"reps": 4, "work_min": 6, "rest_min": 2, "zone": 4}], "cooldown_min": 10},
    "vo2": {"mode": "water", "warmup_min": 15, "sets": [{"reps": 6, "work_min": 2, "rest_min": 2, "zone": 5}], "cooldown_min": 10},
    "sprint": {"mode": "water", "warmup_min": 15, "sets": [{"reps": 8, "work_min": 0.5, "rest_min": 3, "zone": 6}], "cooldown_min": 10},
    "gym": {"mode": "gym", "warmup_min": 10, "sets": [{"reps": 5, "work_min": 6, "rest_min": 2, "zone": 3}], "cooldown_min": 5},
}.items()}
PROGRAMMES = {   # varied weekly programmes (game assumption)
    "light": ["easy", "rest", "easy", "rest", "thr", "rest", "rest"],
    "base": ["easy", "gym", "long", "easy", "thr", "long", "rest"],
    "intense": ["easy+gym", "thr", "long", "vo2+gym", "easy", "long+sprint", "rest"],
    "big": ["easy+gym", "thr+easy", "long", "vo2+gym", "easy+easy", "long+sprint", "long"],
}
SQUAD_AGES = (14, 15, 16, 17, 18, 19, 20, 22, 25, 29)


def make_athlete(seed, i, sex, age):
    pot_rng = random.Random(f"{seed}|pot|{i}")
    potential = pot_rng.uniform(45, 90)
    a = {"id": f"A{i + 1}", "name": f"Athlete {i + 1}", "gender": sex, "age": age,
         "potential": potential, "fragility": pot_rng.uniform(0.6, 1.5), "fatigue": 18.0,
         "morale": 70.0, "ctl": 55.0, "atl": 55.0, "niggle": False, "injured": 0, "ill": False}
    a.update(ath.generate_physiology(random.Random(f"{seed}|physio|{a['id']}"), sex, age, potential))
    return a


def make_squad(seed, n=20):
    return [make_athlete(seed, i, "MW"[i % 2], SQUAD_AGES[(i // 2) % len(SQUAD_AGES)]) for i in range(n)]


def plan_for(name, load):
    plan, problems = tr.clean_plan({"week": PROGRAMMES[name], "load": load}, LIB)
    assert not problems, problems
    return plan


def toy_adapt(a, week):
    """TEST-ONLY adaptation until Phase 2 lands (game assumption): weekly capacity change grows with
    true weekly TRIMP and the athlete's hidden responsiveness k, minus a small detraining drift."""
    dose = min(week["weekly_trimp"], 1400.0) / 600.0
    for c, rate in (("cp", 0.0045), ("wprime", 0.004), ("fmax", 0.003)):
        a[c] *= 1 + rate * a["k"][c] * dose - 0.0015


def run_season(seed, weeks=12, n=20, programmes=None, loads=None, test_every=4, adapt=False):
    """Simulate a squad: returns (squad, histories, true weekly TRIMP per athlete)."""
    squad = make_squad(seed, n)
    histories = {a["id"]: [] for a in squad}
    true_load = {a["id"]: [] for a in squad}
    names = list(PROGRAMMES)
    for i, a in enumerate(squad):
        prog = programmes[i] if programmes else names[i % len(names)]
        load = loads[i] if loads else 1.0
        plan = plan_for(prog, load)
        for wk in range(1, weeks + 1):
            week = tr.simulate_week(plan, LIB, a["gender"], a["ctl"], a["atl"], a.get("hist", []))
            a["ctl"], a["atl"], a["hist"] = week["ctl"], week["atl"], week["history"]
            a["fatigue"] = tr.fatigue_index(a["ctl"], a["atl"], tr.tolerance(a["age"], 1, a["gender"]))
            true_load[a["id"]].append(week["weekly_trimp"])
            tests = []
            if test_every and wk % test_every in (0, 1) and wk > 0:
                tests = [(6, "tt1000")] if wk % test_every == 1 else [(6, "tt200"), (2, "strength")]
            rec = mon.weekly_observation(random.Random(f"{seed}|monitor|{wk}|{a['id']}"), a, wk, week,
                                         prev=histories[a["id"]][-1] if histories[a["id"]] else None,
                                         tests=tests, rate_technique=(wk % 6 == 0), library=LIB,
                                         load=plan["load"])
            histories[a["id"]].append(rec)
            if adapt:
                toy_adapt(a, week)
    return squad, histories, true_load


def tokens(obj):
    """Every key and every scalar of a JSON-like object, strings also split into words/numbers."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.append(str(k))
            if k != "name":          # workout names are the coach's own words
                out += tokens(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out += tokens(v)
    else:
        out.append(obj)
        if isinstance(obj, str):
            out += re.split(r"[\s,;:=/@()|]+", obj)
            out += re.findall(r"[A-Za-z_]+", obj) + re.findall(r"-?\d+(?:\.\d+)?", obj)
    return out


PERCENT_KEYS = ("eff", "hr_offset", "hr_offset_thr", "reticence")   # fractions a view might show as %


def _sig_digits(text):
    return len(text.lstrip("-").replace(".", "").lstrip("0"))


def renderings(v, key=""):
    """Ways a hidden number could appear: 0-3 decimals, and as a percent with 1-2 decimals for the
    fraction-type keys. Renderings with fewer than 3 significant digits (e.g. 74, 0.04) are skipped: they
    collide with heart rates, scores and minutes by chance. test_view_never_reads_hidden_fields
    covers those structurally."""
    out = {f"{v:.{d}f}" for d in ((1, 2, 3) if key in mon.NOISY_OBSERVABLE else (0, 1, 2, 3))}
    if key in PERCENT_KEYS:
        out |= {f"{100 * v:.{d}f}" for d in (1, 2)}
    return {r for r in out if _sig_digits(r) >= 3}


def hidden_values(a):
    vals = {}
    for k in mon.HIDDEN_KEYS:
        v = a.get(k)
        if isinstance(v, dict):
            vals.update({f"{k}.{kk}": vv for kk, vv in v.items()})
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            vals[k] = v
    return vals


SENTINELS = {   # distinctive hidden values for the leak test: 3+ decimals, and outside the
                # ranges of 1-decimal measurements (tt200 36-50 s, tt1000 200-300 s)
    "rest_hr": 53.917, "max_hr": 196.383, "hr_offset": 0.0417, "hr_offset_thr": -0.0263,
    "phv_age": 13.371, "cp": 241.357, "wprime": 17123.9, "fmax": 671.443, "eff": 0.9137,
    "mass_kg": 77.613, "trust": 63.773, "reticence": 0.6173, "rpe_bias": 0.3719,
    "press_ratio": 1.0437, "lever": 0.9617, "recovery": 1.0731, "potential": 77.317,
    "fragility": 1.2371, "morale": 64.137,
}


class TestAthletes(unittest.TestCase):
    def test_determinism(self):
        a = ath.generate_physiology(random.Random("s|physio|c1|A1"), "W", 17, 70)
        b = ath.generate_physiology(random.Random("s|physio|c1|A1"), "W", 17, 70)
        self.assertEqual(a, b)

    def test_keys_and_ranges(self):
        for i in range(200):
            sex = "MW"[i % 2]
            a = ath.generate_physiology(random.Random(i), sex, 14 + i % 17, 40 + i % 57)
            for k in ("rest_hr", "max_hr", "mass_kg", "height_cm", "sitting_height_cm", "hr_offset",
                      "cp", "wprime", "fmax", "eff", "trust", "reticence", "press_ratio", "lever", "k"):
                self.assertIn(k, a)
            self.assertTrue(40 <= a["rest_hr"] <= 75 and 160 < a["max_hr"] < 235)
            self.assertTrue(0.85 <= a["eff"] <= 0.975 and 0 < a["reticence"] < 1)
            self.assertLess(a["cp"], a["fmax"])
            ph.race_time([ath.capacities(a)], "K1", 1000, sex)   # valid Capacities

    def test_norms_adopted(self):
        self.assertEqual(ath.NORMS_SOURCE, "data/athlete_norms.json")
        self.assertEqual(ath.MAX_HR["M"], (209.0, 0.65, 8.5))
        self.assertAlmostEqual(ath.HR_OFFSET_SD_AEROBIC, 0.09)
        self.assertAlmostEqual(ath.HR_OFFSET_SD_THRESHOLD, 0.03)

    def test_population_matches_data(self):
        """Senior men match the lab norms; women follow the F/M ratios (from user's lab dataset)."""
        pop = {s: [ath.generate_physiology(random.Random(f"{s}{i}"), s, 25, 60) for i in range(3000)]
               for s in "MW"}
        h = {s: st.mean(a["height_cm"] for a in pop[s]) for s in "MW"}
        m = {s: st.mean(a["mass_kg"] for a in pop[s]) for s in "MW"}
        self.assertAlmostEqual(h["M"], 181, delta=0.6)
        self.assertAlmostEqual(m["M"], 75.7, delta=0.8)
        self.assertAlmostEqual(h["W"] / h["M"], 0.934, delta=0.004)
        self.assertAlmostEqual(m["W"] / m["M"], 0.84, delta=0.01)
        hr = st.mean(a["max_hr"] for a in pop["M"])
        self.assertAlmostEqual(hr, 209 - 0.65 * 25, delta=0.6)
        self.assertAlmostEqual(st.pstdev(a["max_hr"] for a in pop["M"]), 8.5, delta=0.4)
        self.assertAlmostEqual(st.pstdev(a["hr_offset"] for a in pop["M"]), 0.09, delta=0.006)
        self.assertAlmostEqual(st.pstdev(a["hr_offset_thr"] for a in pop["M"]), 0.03, delta=0.002)

    def test_club_level_times(self):
        """A senior club man of potential 60 is about 1.096 x the elite K1 1000 time (game
        assumption anchored on Wang & Zhao 2023's club vs international ratio)."""
        for sex in "MW":
            ts = sorted(ph.race_time([ath.capacities(ath.generate_physiology(
                random.Random(f"t{sex}{i}"), sex, 24, 60))], "K1", 1000, sex) for i in range(301))
            ratio = ts[150] / ph.ELITE_TIMES[("K1", 1000)][0 if sex == "M" else 1]
            self.assertAlmostEqual(ratio, 1.096, delta=0.012, msg=sex)


class TestMonitoring(unittest.TestCase):
    def test_wellness_toolkit_formula_unchanged(self):
        self.assertEqual(mon.wellness_score(5, 1, 1, 1, 5), 100)
        self.assertEqual(mon.wellness_score(3, 3, 3, 3, 3), 50)
        self.assertEqual(mon.wellness_score(4, 2, 3, 2, 4), 70)
        self.assertEqual(mon.wellness_status(40), "Coach check-in recommended")
        self.assertEqual(mon.wellness_status(60), "Review before key intensity")
        self.assertEqual(mon.wellness_status(61), "OK")

    def test_reticent_athletes_under_report(self):
        base = make_athlete(1, 0, "M", 20)
        base.update(fatigue=70, atl=110, niggle=True)
        open_a = dict(base, trust=80, reticence=0.9)
        shy = dict(base, trust=15, reticence=0.9)
        so = st.mean(mon.check_in(random.Random(i), open_a, False)["score"] for i in range(400))
        ss = st.mean(mon.check_in(random.Random(i), shy, False)["score"] for i in range(400))
        self.assertGreater(ss, so + 8)

    def test_determinism(self):
        s1, h1, _ = run_season(5, weeks=6, n=6)
        s2, h2, _ = run_season(5, weeks=6, n=6)
        self.assertEqual(json.dumps(h1, sort_keys=True), json.dumps(h2, sort_keys=True))
        v1 = [mon.observation_view(a, h1[a["id"]]) for a in s1]
        v2 = [mon.observation_view(a, h2[a["id"]]) for a in s2]
        self.assertEqual(v1, v2)

    def test_measured_trimp_unbiased_on_average_but_offset_individually(self):
        week = tr.simulate_week(plan_for("base", 1.0), LIB, "M", 55, 55, [])
        ratios, hr_err = [], []
        for i in range(600):
            a = make_athlete(77, i, "MW"[i % 2], 20)
            wk = week if a["gender"] == "M" else tr.simulate_week(plan_for("base", 1.0), LIB, "W", 55, 55, [])
            rows = mon.session_log(random.Random(i), a, wk)
            true = sum(s["trimp"] for s in wk["sessions"] if s["done"])
            ratios.append(sum(r["trimp"] for r in rows if r["done"]) / true)
            for r, s in zip(rows, wk["sessions"]):
                if r["done"]:
                    hr_err.append((r["hr"] - mon.hr_bpm(a, s["hrr"])) / (a["max_hr"] - a["rest_hr"]))
        self.assertLess(abs(st.mean(hr_err)), 0.008)          # heart rate itself is unbiased
        self.assertLess(abs(st.mean(ratios) - 1), 0.06)       # TRIMP: only the convexity of e^(bHRR)
        self.assertGreater(st.pstdev(ratios), 0.12)            # but each athlete is offset

    def test_test_noise_matches_cv(self):
        a = make_athlete(3, 0, "M", 24)
        a["fatigue"] = 0
        true = {d: ph.race_time([ath.capacities(a)], "K1", d, "M") for d in (200, 1000)}
        for kind, d in (("tt200", 200), ("tt1000", 1000)):
            xs = [mon.run_test(random.Random(f"{kind}{i}"), a, kind)["time_s"] / true[d] for i in range(4000)]
            self.assertAlmostEqual(st.mean(xs), 1.0, delta=0.002)
            self.assertAlmostEqual(st.pstdev(xs), mon.TT_CV[kind], delta=0.1 * mon.TT_CV[kind])
        pulls = [mon.run_test(random.Random(i), a, "strength")["bench_pull_kg"] for i in range(4000)]
        self.assertAlmostEqual(st.pstdev(pulls) / st.mean(pulls), mon.STRENGTH_CV, delta=0.004)
        self.assertIsNone(mon.run_test(random.Random(1), dict(a, injured=2), "tt200"))

    def test_test_costs(self):
        a = make_athlete(3, 1, "W", 18)
        for kind in mon.TESTS:
            r = mon.run_test(random.Random(1), a, kind)
            self.assertEqual((r["trimp"], r["slots"]), (mon.TEST_TRIMP[kind], 1))

    def test_measured_load_uses_measured_trimp(self):
        rows = [{"day": d, "done": True, "trimp": 100.0} for d in range(7)]
        got = mon.measured_load(rows, 50.0, 50.0)
        k = 1 - math.exp(-1 / 42)
        ctl = 50.0
        for _ in range(7):
            ctl += (100 - ctl) * k
        self.assertAlmostEqual(got["ctl"], ctl)
        self.assertAlmostEqual(got["week_trimp"], 700.0)

    def test_maturity_offset_mirwald(self):
        # Hand calculation of the published equations (Mirwald et al. 2002, via Kozieł & Malina 2018).
        boy = {"gender": "M", "age": 14.0, "height_cm": 165.0, "sitting_height_cm": 85.0, "mass_kg": 55.0}
        leg = 80.0
        want = (-9.236 + 0.0002708 * leg * 85 - 0.001663 * 14 * leg + 0.007216 * 14 * 85
                + 0.02292 * 55 / 165 * 100)
        self.assertAlmostEqual(mon.maturity_offset(boy), want)
        self.assertAlmostEqual(want, 0.0939, places=4)   # checked by hand
        girl = {"gender": "W", "age": 12.0, "height_cm": 152.0, "sitting_height_cm": 80.0, "mass_kg": 42.0}
        want = (-9.376 + 0.0001882 * 72 * 80 + 0.0022 * 12 * 72 + 0.005841 * 12 * 80
                - 0.002658 * 12 * 42 + 0.07693 * 42 / 152 * 100)
        self.assertAlmostEqual(mon.maturity_offset(girl), want)
        self.assertIsNone(mon.maturity_offset(dict(boy, age=18.0)))
        # Generated 14-year-old boys sit near their own PHV age on average.
        boys = [make_athlete(9, i, "M", 14) for i in range(400)]
        est = st.mean(mon.maturity_offset(a) for a in boys)
        true = st.mean(14 - a["phv_age"] for a in boys)
        self.assertLess(abs(est - true), 1.0)


class TestLeak(unittest.TestCase):
    def _views(self, seed=11, weeks=10, n=8, sentinel=False):
        squad, hist, _ = run_season(seed, weeks=weeks, n=n) if not sentinel else (None, None, None)
        if sentinel:
            squad = make_squad(seed, n)
            for j, a in enumerate(squad):   # distinctive hidden values, different per athlete
                for k, v in SENTINELS.items():
                    a[k] = v + 0.0011 * j if isinstance(v, float) else v
                a["k"] = {c: 1.1173 + 0.0011 * j for c in ("cp", "wprime", "fmax", "eff")}
            hist = {a["id"]: [] for a in squad}
            plan = plan_for("intense", 1.0)
            for wk in range(1, weeks + 1):
                for a in squad:
                    week = tr.simulate_week(plan, LIB, a["gender"], 55, 55, [])
                    a["fatigue"] = 58.371
                    tests = [(2, "tt200"), (4, "tt1000"), (6, "strength")] if wk % 3 == 0 else []
                    hist[a["id"]].append(mon.weekly_observation(
                        random.Random(f"leak|{wk}|{a['id']}"), a, wk, week,
                        prev=hist[a["id"]][-1] if hist[a["id"]] else None, tests=tests,
                        rate_technique=True, library=LIB))
        return squad, hist, [mon.observation_view(a, hist[a["id"]]) for a in squad]

    def _assert_no_leak(self, squad, views):
        for a, v in zip(squad, views):
            toks = tokens(v) + tokens(mon.render_view(v))
            words = {t for t in toks if isinstance(t, str)}
            for key in mon.HIDDEN_KEYS:
                self.assertNotIn(key, words, f"hidden key {key} in view of {a['id']}")
            nums = {t for t in toks if isinstance(t, str)} | {repr(t) for t in toks if isinstance(t, (int, float))}
            nums |= {f"{t:.3f}" for t in toks if isinstance(t, float)}
            for k, val in hidden_values(a).items():
                hit = renderings(val, k) & nums
                self.assertFalse(hit, f"hidden value {k}={val} appears as {hit} for {a['id']}")

    def test_no_hidden_keys_or_values_generated_squad(self):
        squad, _, views = self._views()
        for a, v in zip(squad, views):   # key check on real draws (value check below uses sentinels)
            words = {t for t in tokens(v) + tokens(mon.render_view(v)) if isinstance(t, str)}
            self.assertFalse(set(mon.HIDDEN_KEYS) & words)

    def test_no_hidden_values_sentinel_squad(self):
        squad, _, views = self._views(sentinel=True)
        self._assert_no_leak(squad, views)

    def test_view_never_reads_hidden_fields(self):
        """Scramble every hidden field after the history is recorded: the view must not change."""
        squad, hist, views = self._views(seed=13, weeks=9, n=6)
        for a, before in zip(squad, views):
            b = dict(a)
            for k in mon.HIDDEN_KEYS:
                if k in b:
                    b[k] = {"x": -1} if isinstance(b[k], dict) else "SCRAMBLED"
            self.assertEqual(mon.observation_view(b, hist[a["id"]]), before)

    def test_history_records_hold_measurements_only(self):
        squad, hist, _ = self._views(seed=17, weeks=6, n=4)
        for a in squad:
            words = {t for t in tokens(hist[a["id"]]) if isinstance(t, str)}
            self.assertFalse((set(mon.HIDDEN_KEYS) - set(mon.MEASUREMENT_NAMES)) & words, a["id"])


def squad_prompt_size(seed=21, weeks=12):
    squad, hist, _ = run_season(seed, weeks=weeks, n=20)
    text = mon.squad_prompt([mon.observation_view(a, hist[a["id"]]) for a in squad])
    return len(text), text


class TestPromptBudget(unittest.TestCase):
    def test_squad_of_20_fits_3_to_5k(self):
        for seed, weeks in ((21, 12), (22, 30), (23, 3)):
            n, text = squad_prompt_size(seed, weeks)
            self.assertLessEqual(n, 5000, f"{n} chars at {weeks} weeks")
            if weeks >= 4:
                self.assertGreaterEqual(n, 3000)


def srpe_performance_correlation(seed=31, n=60, weeks=20):
    """Squad with varied programmes and loads: season sRPE load vs 1000 m time-trial improvement."""
    rng = random.Random(f"{seed}|programmes")
    progs = [rng.choice(list(PROGRAMMES)) for _ in range(n)]
    loads = [rng.uniform(0.5, 1.3) for _ in range(n)]
    squad0 = make_squad(seed, n)
    start = {a["id"]: ph.race_time([ath.capacities(a)], "K1", 1000, a["gender"]) for a in squad0}
    squad, hist, _ = run_season(seed, weeks=weeks, n=n, programmes=progs, loads=loads,
                                test_every=0, adapt=True)
    srpe, true_gain, measured_gain = [], [], []
    for a in squad:
        srpe.append(sum(r["srpe"] for r in hist[a["id"]]))
        end = ph.race_time([ath.capacities(a)], "K1", 1000, a["gender"])
        true_gain.append(100 * (1 - end / start[a["id"]]))
        r = random.Random(f"{seed}|tt|{a['id']}")
        pre = start[a["id"]] * r.gauss(1, mon.TT_CV["tt1000"])
        post = mon.run_test(r, dict(a, fatigue=0), "tt1000")["time_s"]
        measured_gain.append(100 * (1 - post / pre))
    return st.correlation(srpe, true_gain), st.correlation(srpe, measured_gain), st.mean(true_gain)


class TestSrpeValidity(unittest.TestCase):
    def test_srpe_load_tracks_performance_change(self):
        """Borges et al. 2014: sRPE load vs on-water performance r = 0.57-0.75 (abstract)."""
        rs = [srpe_performance_correlation(seed)[1] for seed in (31, 32, 33)]
        self.assertTrue(0.5 <= st.mean(rs) <= 0.8, rs)


if __name__ == "__main__":
    if "--report" in sys.argv:
        n, text = squad_prompt_size()
        print(text[:1500], "...\n")
        print("squad prompt chars (20 athletes, 12 weeks):", n)
        for seed in (31, 32, 33):
            print("sRPE vs perf change r (true, measured), mean gain %%: %.2f %.2f %.1f"
                  % srpe_performance_correlation(seed))
    else:
        unittest.main()
