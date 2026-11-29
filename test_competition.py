"""Tests for competition.py (British competition structure). Run: python3 -m unittest test_competition"""
import datetime as dt
import random
import unittest

import competition as c


def timed_race(seed):
    """A race_fn: random times, occasional non-finisher; records every call."""
    rng = random.Random(seed)
    calls = []

    def race_fn(name, boats, rest):
        calls.append((name, list(boats), list(rest)))
        res = []
        for b in boats:
            t = None if rng.random() < 0.03 else round(100 + rng.gauss(0, 2), 2)
            res.append((b, t))
        res.sort(key=lambda x: (x[1] is None, x[1] or 0))
        return res
    return race_fn, calls


class ProgressionTest(unittest.TestCase):
    def check(self, n, seed):
        boats = [{"id": i} for i in range(n)]
        race_fn, calls = timed_race(seed)
        out = c.run_progression(boats, race_fn, random.Random(seed))
        ranks = out["ranking"]
        # every boat exactly once, ranks 1..n
        self.assertEqual(sorted(r["boat"]["id"] for r in ranks), list(range(n)))
        self.assertEqual([r["rank"] for r in ranks], list(range(1, n + 1)))
        # lane caps
        for name, crews, _ in calls:
            self.assertLessEqual(len(crews), c.LANES, f"n={n} {name}")
            self.assertEqual(len({id(b) for b in crews}), len(crews))
        plan = out["plan"]
        stages = [r["stage"] for r in out["rounds"]]
        if n <= 9:
            self.assertEqual(plan["system"], "straight final")
            self.assertEqual([r["name"] for r in out["rounds"]], ["final A"])
        else:
            self.assertEqual(stages.count("heat"), len(plan["heats"]))
            self.assertEqual(sum(plan["heats"]), n)
            self.assertLessEqual(max(plan["heats"]) - min(plan["heats"]), 1)
            # B final only above 18 boats (ICF 5.1.4)
            self.assertEqual("B" in plan["finals"], n > 18)
            self.assertEqual("C" in plan["finals"], n > 36)
            # every heat racer appears in exactly one heat
            heat_ids = [b["id"] for name, crews, _ in calls if name.startswith("heat") for b in crews]
            self.assertEqual(sorted(heat_ids), list(range(n)))
        # rank blocks are in order: final A, final B, final C, semi, heat
        order = {"final A": 0, "final B": 1, "final C": 2, "semi-final": 3, "heat": 4}
        reached = [order[r["reached"]] for r in ranks]
        self.assertEqual(reached, sorted(reached))
        # a boat's rest is at least the ICF minimum when it has raced before
        for _, _, rest in calls:
            for m in rest:
                self.assertTrue(m is None or m >= c.MIN_GAP_MIN)

    def test_every_n_1_to_30(self):
        for n in range(1, 31):
            for seed in range(5):
                self.check(n, seed)

    def test_up_to_72(self):
        for n in range(31, 73):
            self.check(n, n)

    def test_too_many(self):
        with self.assertRaises(ValueError):
            c.progression(73)

    def test_system_a_rules(self):
        # 18 boats, no DNFs: 3+3 straight to the final, 9 in the semi, its top 3 to the final, 6 out of semi
        boats = list(range(100, 118))

        def race_fn(name, crews):
            return [(b, float(b)) for b in sorted(crews)]
        out = c.run_progression(boats, race_fn, random.Random(1))
        names = [r["name"] for r in out["rounds"]]
        self.assertEqual(names, ["heat 1", "heat 2", "semi-final", "final A"])
        semi = next(r for r in out["rounds"] if r["stage"] == "semi")
        final = next(r for r in out["rounds"] if r["stage"] == "final")
        self.assertEqual(len(semi["boats"]), 9)
        self.assertEqual(len(final["boats"]), 9)
        self.assertEqual(sum(1 for r in out["ranking"] if r["reached"] == "heat"), 3)  # two 9ths, slower 8th
        # direct qualifiers rest longer before the final than semi-finalists
        semi_ids = {id(b) for b in semi["boats"]}
        direct = [m for b, m in zip(final["boats"], final["rest_min"]) if id(b) not in semi_ids]
        via_semi = [m for b, m in zip(final["boats"], final["rest_min"]) if id(b) in semi_ids]
        self.assertEqual((len(direct), len(via_semi)), (6, 3))
        self.assertGreater(min(direct), max(via_semi))

    def test_system_b_finals(self):
        boats = [{"id": i} for i in range(27)]
        out = c.run_progression(boats, lambda n, cr: [(b, float(b["id"])) for b in sorted(cr, key=lambda b: b["id"])],
                                random.Random(2))
        fa = next(r for r in out["rounds"] if r["name"] == "final A")
        fb = next(r for r in out["rounds"] if r["name"] == "final B")
        self.assertEqual((len(fa["boats"]), len(fb["boats"])), (9, 9))
        self.assertEqual(out["rounds"][-1]["name"], "final A")     # A final raced last

    def test_short_gap_rejected(self):
        with self.assertRaises(ValueError):
            c.run_progression([1] * 12, lambda n, b: b, schedule={"heat": 0, "semi": 20, "final": 90})

    def test_tuple_boats_and_plain_results(self):
        boats = [("club", i) for i in range(12)]
        out = c.run_progression(boats, lambda n, cr: list(cr), random.Random(3))
        self.assertEqual(len(out["ranking"]), 12)


class CalendarTest(unittest.TestCase):
    def test_weeks_and_months(self):
        for year in range(2024, 2031):
            cal = c.build_calendar(year)
            self.assertEqual(len(cal), 52)
            self.assertEqual([w["week"] for w in cal], list(range(1, 53)))
            self.assertEqual(cal[0]["month"], "October")
            self.assertEqual(cal[-1]["month"], "September")
            for w in cal:
                self.assertEqual(w["phase"], c.PHASE_BY_MONTH[w["month"]])
            meets = [(w["month"], e) for w in cal for e in w["events"]]
            self.assertTrue(6 <= len(meets) <= 10)
            by_type = {}
            for month, e in meets:
                by_type.setdefault(e["type"], []).append((month, e))
                self.assertIn(e["days"], (1, 2))
                self.assertEqual(len(e["dates"]), e["days"])
                self.assertTrue(set(e["events"]) <= set(c.GAME_EVENTS))
            self.assertEqual([m for m, _ in by_type["trials"]], ["April"])
            self.assertEqual([m for m, _ in by_type["national_championships"]], ["July"])
            self.assertTrue(all(m in ("November", "December", "January", "February", "March")
                                for m, _ in by_type["time_trial"]))
            trials_week = by_type["trials"][0][1]["week"]
            champs_week = by_type["national_championships"][0][1]["week"]
            self.assertLess(trials_week, champs_week)
            self.assertEqual(by_type["trials"][0][1]["rounds"], 2)

    def test_real_2025_dates(self):
        # The 2024-25 season reproduces the verified 2025 Holme Pierrepont dates.
        dates = {e["name"]: e["dates"] for w in c.build_calendar(2024) for e in w["events"]}
        self.assertEqual(dates["Paddle UK Selection Regatta"], ["2025-04-12", "2025-04-13"])
        self.assertEqual(dates["British National Sprint Regatta"], ["2025-05-31", "2025-06-01"])
        self.assertEqual(dates["British National Championships"], ["2025-07-12", "2025-07-13"])
        self.assertEqual(dates["Inter-Club MacGregor Paddle Challenge"], ["2025-09-06", "2025-09-07"])
        d26 = {e["name"]: e["dates"] for w in c.build_calendar(2025) for e in w["events"]}
        self.assertEqual(d26["Paddle UK Selection Regatta"], ["2026-04-11", "2026-04-12"])
        self.assertEqual(d26["British National Sprint Regatta"], ["2026-05-30", "2026-05-31"])
        self.assertEqual(d26["Winter Time Trial 2"], ["2026-01-31"])


class CategoryTest(unittest.TestCase):
    def test_racing_age_boundaries(self):
        cases = {11: "U12", 12: "U14", 14: "U14", 15: "U16", 16: "U16", 17: "U18", 18: "U18",
                 19: "U23", 23: "U23", 24: "Senior", 40: "Senior"}
        for age, group in cases.items():
            self.assertEqual(c.category_for(age, "M").age_group, group, age)
        self.assertEqual(c.category_for(18, "M").selection, "Junior")
        self.assertEqual(c.category_for(18, "M").eligible, ("Junior", "U23", "Senior"))
        self.assertEqual(c.category_for(19, "W").selection, "U23")
        self.assertEqual(c.category_for(24, "W").selection, "Senior")
        self.assertIsNone(c.category_for(14, "W").selection)
        self.assertEqual(c.category_for(17, "W").code, "GU18")
        self.assertEqual(c.category_for(20, "W").code, "WU23")
        self.assertEqual(c.category_for(30, "M").code, "MOK")
        self.assertEqual(c.category_for(34, "M").masters, None)
        self.assertEqual(c.category_for(35, "M").masters, "O34")
        self.assertEqual(c.category_for(65, "W").masters, "O64")

    def test_birth_date_uses_31_december(self):
        race = dt.date(2025, 4, 12)
        # Year Book 2025: U18 = born 2007-2008, U16 = 2009-2010, Senior = 2001 or earlier
        self.assertEqual(c.category_for(dt.date(2007, 12, 31), "M", race).age_group, "U18")
        self.assertEqual(c.category_for(dt.date(2007, 1, 1), "M", race).age_group, "U18")
        self.assertEqual(c.category_for(dt.date(2009, 1, 1), "M", race).age_group, "U16")
        self.assertEqual(c.category_for(dt.date(2006, 12, 31), "M", race).age_group, "U23")
        self.assertEqual(c.category_for(dt.date(2001, 12, 31), "M", race).age_group, "Senior")
        self.assertEqual(c.category_for(dt.date(2002, 1, 1), "M", race).age_group, "U23")
        self.assertEqual(c.category_for(dt.date(1990, 6, 1), "W", race).masters, "O34")
        # Mini Sprint: under 12 on 1 January
        self.assertEqual(c.category_for(dt.date(2013, 1, 2), "W", race).age_group, "U12")
        self.assertEqual(c.category_for(dt.date(2013, 1, 1), "W", race).age_group, "U14")


class SelectionTest(unittest.TestCase):
    def test_picks_right_number(self):
        results = {}
        for cat in ("Junior", "U23", "Senior"):
            for ev in c.GAME_EVENTS:
                crews = [f"{cat}-{ev}-{i}" for i in range(7)]
                r2 = crews[:]
                r2[0], r2[2] = r2[2], r2[0]
                results[(cat, ev)] = [crews, r2]
        team = c.select_team(results)
        self.assertEqual(len(team), 15)
        for (cat, ev), sel in team.items():
            self.assertEqual(len(sel["selected"]), 2)
            # low points: crew 0 = 1+3, crew 1 = 2+2, crew 2 = 3+1 -> tie on 4, broken by round 2 place
            self.assertEqual(sel["selected"], [f"{cat}-{ev}-2", f"{cat}-{ev}-1"])
        one = c.select_team(results, {"places": 1, "reserves": 2})
        self.assertTrue(all(len(v["selected"]) == 1 and len(v["reserves"]) == 2 for v in one.values()))
        fptp = c.select_team(results, c.REAL_SENIOR_WORLDS_2025)
        self.assertEqual(fptp[("Senior", "K1_200")]["selected"], ["Senior-K1_200-2"])

    def test_small_field_and_missing_round(self):
        results = {("Senior", "K1_500"): [["a", "b", "c"], ["b", "a"]]}
        sel = c.select_team(results)[("Senior", "K1_500")]
        self.assertEqual(len(sel["selected"]), 2)
        self.assertNotIn("c", sel["selected"])        # must race both rounds by default
        sel = c.select_team(results, {"places": 5})[("Senior", "K1_500")]
        self.assertEqual(len(sel["selected"]), 2)

    def test_dnf_and_standard(self):
        results = {("U23", "K1_1000"): [[("a", 230.0), ("b", 232.0), ("c", None)],
                                        [("c", 229.0), ("a", 231.0), ("b", 240.0)]]}
        sel = c.select_team(results)[("U23", "K1_1000")]
        # a = 1+2 = 3; c's DNF scores 4, so c = 4+1 = 5 ties b = 2+3, broken by round 2 (c won it)
        self.assertEqual(sel["selected"], ["a", "c"])
        self.assertEqual(dict((k, p) for k, p, _ in sel["table"]), {"a": 3, "b": 5, "c": 5})
        sel = c.select_team(results, {"standard_s": {"K1_1000": 229.5}})[("U23", "K1_1000")]
        self.assertEqual(sel["selected"], ["c"])


class PointsTest(unittest.TestCase):
    def test_game_points(self):
        self.assertEqual(c.game_points(1), 12)
        self.assertEqual(c.game_points(9), 1)
        self.assertEqual(c.game_points(10), 0)
        self.assertEqual(c.game_points(1, 2), 24)

    def test_macgregor(self):
        self.assertEqual(c.macgregor_points(1, 9), 20)
        self.assertEqual(c.macgregor_points(3, 9), 18)
        self.assertEqual(c.macgregor_points(1, 2), 0)        # needs at least 3 crews
        finals = [(1, ["x", "y", None])] * 13 + [(4, ["y", "x", "z"])]
        s = c.macgregor_club_scores(finals, promotions={"z": 2}, penalties={"x": 3})
        self.assertEqual(s["x"], 12 * 20 + 19 - 3)          # only 12 K1 results count
        self.assertEqual(s["y"], 12 * 19 + 20)
        self.assertEqual(s["z"], 18 + 10)

    def test_rules_text_compact(self):
        self.assertLessEqual(len(c.RULES_TEXT), 1000)


if __name__ == "__main__":
    unittest.main()
