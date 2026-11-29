import json
import math
import random
import tempfile
import unittest
from pathlib import Path

import bots
import coaches
import run
import training as tr
import viewer
from engine import EVENTS, FACILITIES, SKILLS, SQUAD_AGES, TURNS_PER_SEASON


def play(seed, seasons=2):
    world = run.new_world(seed, seasons)
    record = {"seed": seed, "seasons": seasons, "demo": True, "notebooks": {}, "log": []}
    while not world.finished:
        record["log"].append(run.play_turn(world, record, True, {}))
    return world, record


def workout(mode="water", warm=0, cool=0, *sets):
    """sets are (reps, work_min, rest_min, zone) tuples."""
    return {"mode": mode, "warmup_min": warm, "cooldown_min": cool,
            "sets": [{"reps": r, "work_min": w, "rest_min": rest, "zone": z} for r, w, rest, z in sets]}


def banister(minutes, hrr, gender):
    """The published formula, written out independently of training.py."""
    a, b = {"M": (0.64, 1.92), "W": (0.86, 1.67)}[gender]
    return minutes * hrr * a * math.exp(b * hrr)


LONG = workout("water", 10, 5, (1, 90, 0, 3))
HEAVY_PLAN = {"week": [["long"]] * 6 + [[]], "load": [1, 1, 1, 1]}
REST_PLAN = {"week": [[]] * 7, "load": [1, 1, 1, 1]}
REST_WEEK = {"week": ["rest"] * 7, "load": [1, 1, 1, 1]}


def block(plan, ctl=50.0, atl=50.0, history=(), gender="M", library=None):
    return tr.simulate_block(plan, library or {"long": tr.clean_workout(LONG)}, gender, ctl, atl, list(history))


class SimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.record = play(11, 3)

    def test_equal_start(self):
        world = run.new_world(5, 1)
        keys = ("gender", "age", "sprint", "endurance", "technique", "strength", "potential", "fragility")
        squads = [[tuple(a[k] for k in keys) for a in c["athletes"]] for c in world.clubs.values()]
        self.assertTrue(all(s == squads[0] for s in squads))

    def test_hidden_information(self):
        world = run.new_world(5, 1)
        text = json.dumps(world.observation("claude"))
        for secret in ('"potential":', "fragility", "seed"):
            self.assertNotIn(secret, text)

    def test_replay_is_exact(self):
        again = run.replay(json.loads(json.dumps(self.record)))
        self.assertEqual(self.world.history, again.history)
        self.assertEqual(self.world.results, again.results)
        self.assertEqual(self.world.clubs, again.clubs)
        self.assertEqual(self.world.national_teams, again.national_teams)
        self.assertEqual(self.world.champions, again.champions)

    def test_illegal_entries_are_refused(self):
        world = run.new_world(3, 1)
        club = world.clubs["claude"]
        men = [a["id"] for a in club["athletes"] if a["gender"] == "M"]
        woman = next(a["id"] for a in club["athletes"] if a["gender"] == "W")
        theirs = world.clubs["codex"]["athletes"][0]["id"]

        def valid(entries):
            return world._entries(club, world._sanitise({"entries": entries}))

        self.assertEqual(valid({"M_K1_200": [[theirs]]}), {})
        self.assertEqual(valid({"M_K1_200": [[woman]]}), {})
        self.assertEqual(valid({"M_K1_200": [[men[0]], [men[0]]]}), {"M_K1_200": [[men[0]]]})
        four = valid({e: [[men[0]]] for e in ("M_K1_200", "M_K1_500", "M_K1_1000")}
                     | {"M_K2_500": [men[:2]]})
        self.assertEqual(sum(men[0] in b for boats in four.values() for b in boats), 3)

    def test_no_transfers(self):
        world = run.new_world(8, 1)
        before = [a["id"] for a in world.clubs["claude"]["athletes"]]
        self.assertNotIn("free_agents", world.observation("claude"))
        world.step({"claude": {"release": before, "bids": [{"athlete_id": "A99", "fee": 1}]}})
        self.assertEqual([a["id"] for a in world.clubs["claude"]["athletes"]], before)

    def test_squads_stay_full(self):
        world, _ = play(21, 8)
        per_gender = len(SQUAD_AGES)
        for club in world.clubs.values():
            self.assertEqual(sorted(a["gender"] for a in club["athletes"]), ["M"] * per_gender + ["W"] * per_gender)
            self.assertEqual(len({a["id"] for a in club["athletes"]}), 2 * per_gender)

    def test_trials_give_two_national_places_per_race(self):
        self.assertEqual(len(self.world.national_teams), 3)
        for team in self.world.national_teams:
            self.assertEqual(set(team["events"]), set(EVENTS))
            self.assertTrue(all(len(p) == 2 for p in team["events"].values()))
        for meet in (r for r in self.world.results if r["type"] == "trials"):
            for lanes in meet["events"].values():
                self.assertEqual([bool(x["points"]) for x in lanes], [True, True] + [False] * (len(lanes) - 2))

    def test_race_format(self):
        for meet in self.world.results:
            for event, lanes in meet["events"].items():
                self.assertLessEqual(sum(x["reached"] == "final" for x in lanes), 9, event)
                self.assertEqual([x["place"] for x in lanes], list(range(1, len(lanes) + 1)))
                athletes = [i for x in lanes for i in x["crew_ids"]]
                self.assertEqual(len(athletes), len(set(athletes)))

    def test_times_are_plausible(self):
        limits = {"M_K1_200": (34, 52), "M_K1_1000": (205, 300), "W_K1_500": (108, 160)}
        for meet in self.world.results:
            for event, (low, high) in limits.items():
                winner = meet["events"][event][0]
                self.assertTrue(low < winner["time"] < high, (event, winner["time"]))


class CoachTests(unittest.TestCase):
    def test_reply_parsing(self):
        reply = 'Sure {not json} ```json\n{"plans": {}, "reasoning": "ok"}\n``` done'
        self.assertEqual(coaches.extract_json(reply)["reasoning"], "ok")
        self.assertEqual(coaches.extract_json('x {"workouts": {}} y'), {"workouts": {}})
        with self.assertRaises(ValueError):
            coaches.extract_json("no idea")

    def test_obsolete_training_reply_is_not_a_decision(self):
        with self.assertRaises(ValueError):
            coaches.extract_json('{"training": {}}')

    def test_prompt_does_not_ask_for_obsolete_training_key(self):
        # The engine ignores "training", so the reply format must not ask coaches to send it.
        self.assertNotIn('"training":', coaches.RULES)

    def test_codex_tool_use_is_rejected(self):
        coaches.audit_codex('{"type":"item.completed","item":{"type":"agent_message"}}\nnoise')
        with self.assertRaises(RuntimeError):
            coaches.audit_codex('{"type":"item.completed","item":{"type":"command_execution"}}')


class TrimpTests(unittest.TestCase):
    def check(self, w, parts):
        """parts: (minutes, HRR) pairs worked out by hand."""
        clean = tr.clean_workout(w)
        self.assertIsNotNone(clean)
        for gender in ("M", "W"):
            expected = sum(banister(m, h, gender) for m, h in parts)
            self.assertAlmostEqual(tr.trimp(clean, gender), expected, places=6, msg=gender)

    def test_steady_hour_known_numbers(self):
        # Men:   60 x .65 x .64 x e^(1.92 x .65) = 86.945
        # Women: 60 x .65 x .86 x e^(1.67 x .65) = 99.309
        w = tr.clean_workout(workout("water", 0, 0, (1, 60, 0, 2)))
        self.assertAlmostEqual(tr.trimp(w, "M"), 86.945, delta=0.01)
        self.assertAlmostEqual(tr.trimp(w, "W"), 99.309, delta=0.01)

    def test_intervals_with_rests_warmup_and_cooldown(self):
        # 4 reps have 3 rests; warm-up and cool-down are zone 1 (0.55).
        self.check(workout("water", 10, 5, (4, 5, 2, 4)), [(15, 0.55), (20, 0.85), (6, 0.50)])

    def test_single_rep_has_no_rest(self):
        self.check(workout("water", 0, 0, (1, 20, 10, 3)), [(20, 0.75)])

    def test_several_sets(self):
        self.check(workout("water", 20, 10, (10, 0.25, 2.5, 6), (6, 3, 2, 5)),
                   [(30, 0.55), (2.5, 0.95), (22.5, 0.50), (18, 0.95), (10, 0.50)])

    def test_each_zone(self):
        for zone, hrr in {1: 0.55, 2: 0.65, 3: 0.75, 4: 0.85, 5: 0.95, 6: 0.95}.items():
            with self.subTest(zone=zone):
                self.check(workout("water", 0, 0, (1, 1, 0, zone)), [(1, hrr)])

    def test_classic_function_by_sex(self):
        self.assertAlmostEqual(tr.banister_classic_trimp(30, 0.8, "male"), banister(30, 0.8, "M"))
        self.assertAlmostEqual(tr.banister_classic_trimp(30, 0.8, "female"), banister(30, 0.8, "W"))

    def test_duration(self):
        self.assertAlmostEqual(tr.duration(tr.clean_workout(workout("water", 10, 5, (4, 5, 2, 4)))), 41)

    def test_block_weekly_trimp_scales_with_load_factors(self):
        w = tr.clean_workout(LONG)
        plan = {"week": [["long", "long"], [], ["long"], [], [], [], []], "load": [1.0, 0.5, 1.2, 0.3]}
        for gender in ("M", "W"):
            result = block(plan, gender=gender)
            for got, factor in zip(result["weekly_trimp"], plan["load"]):
                self.assertAlmostEqual(got, 3 * factor * tr.trimp(w, gender))


class CleanWorkoutTests(unittest.TestCase):
    HOSTILE = [None, True, False, 0, -1, 7, 2.5, -1e308, 1e308, float("nan"), float("inf"), float("-inf"),
               "", "5", "water", [], [1], {}, {"a": 1}, [[]], (1,), b"x"]

    def assert_safe(self, w):
        if w is None:
            return
        self.assertIn(w["mode"], tr.MODES)
        self.assertTrue(1 <= len(w["sets"]) <= 8)
        numbers = [w["warmup_min"], w["cooldown_min"]]
        for s in w["sets"]:
            numbers += list(s.values())
            self.assertIsInstance(s["reps"], int)
            self.assertIn(s["zone"], tr.ZONES)
            self.assertGreaterEqual(s["reps"], 1)
            self.assertGreater(s["work_min"], 0)
            self.assertLessEqual(s["work_min"], tr.MAX_REP_MIN[s["zone"]])
            self.assertGreaterEqual(s["rest_min"], 0)
        self.assertTrue(all(math.isfinite(n) and n >= 0 for n in numbers))
        self.assertLessEqual(tr.duration(w), tr.MAX_SESSION_MIN)
        for gender in ("M", "W"):
            self.assertTrue(math.isfinite(tr.trimp(w, gender)))
        json.dumps(w, allow_nan=False)

    def test_not_a_workout(self):
        for bad in self.HOSTILE:
            with self.subTest(bad=bad):
                self.assertIsNone(tr.clean_workout(bad))

    def test_bad_and_unhashable_mode(self):
        for mode in self.HOSTILE + ["swim", "WATER"]:
            if mode == "water":
                continue
            with self.subTest(mode=mode):
                self.assertIsNone(tr.clean_workout({"mode": mode, "sets": [{"work_min": 10}]}))

    def test_missing_or_bad_sets(self):
        for sets in self.HOSTILE + [[None, 3, "x", []]]:
            if sets == [{}]:
                continue
            with self.subTest(sets=sets):
                self.assertIsNone(tr.clean_workout({"mode": "water", "sets": sets}))

    def test_hostile_values_in_every_field(self):
        for value in self.HOSTILE:
            for field in ("reps", "work_min", "rest_min", "zone", "warmup_min", "cooldown_min"):
                with self.subTest(field=field, value=value):
                    w = workout("water", 5, 5, (3, 4, 1, 3))
                    (w if field.endswith(("warmup_min", "cooldown_min")) else w["sets"][0])[field] = value
                    out = tr.clean_workout(w)
                    # A huge rep count or length is clamped to its maximum, which may make the session too long.
                    if not (value == 1e308 and field in ("reps", "work_min")):
                        self.assertIsNotNone(out)
                    self.assert_safe(out)

    def test_nan_in_all_fields(self):
        nan = float("nan")
        self.assert_safe(tr.clean_workout(workout("water", nan, nan, (nan, nan, nan, nan))))

    def test_integer_too_large_for_float(self):
        # json.loads turns a long run of digits into an int that cannot be converted to float.
        for field in ("reps", "work_min", "rest_min", "zone", "warmup_min", "cooldown_min"):
            with self.subTest(field=field):
                w = workout("water", 5, 5, (3, 4, 1, 3))
                (w if field in ("warmup_min", "cooldown_min") else w["sets"][0])[field] = json.loads("1" + "0" * 400)
                self.assert_safe(tr.clean_workout(w))

    def test_over_long_session_is_rejected(self):
        self.assertIsNone(tr.clean_workout(workout("water", 0, 0, (40, 150, 15, 1))))
        self.assertIsNone(tr.clean_workout(workout("water", 0, 0, *[(1, tr.MAX_REP_MIN[1], 0, 1)] * 8)))

    def test_session_length_boundary(self):
        reps, remainder = divmod(tr.MAX_SESSION_MIN, 30)
        self.assertEqual(remainder, 0)
        self.assertIsNotNone(tr.clean_workout(workout("water", 0, 0, (reps, 30, 0, 2))))
        self.assertIsNone(tr.clean_workout(workout("water", 1, 0, (reps, 30, 0, 2))))

    def test_extra_sets_dropped_and_zones_limited_by_mode(self):
        self.assertEqual(len(tr.clean_workout(workout("water", 0, 0, *[(1, 1, 0, 2)] * 500))["sets"]), 8)
        self.assertEqual(tr.clean_workout(workout("gym", 0, 0, (1, 1, 0, 6)))["sets"][0]["zone"], 4)
        self.assertEqual(tr.clean_workout(workout("drills", 0, 0, (1, 1, 0, 6)))["sets"][0]["zone"], 3)

    def test_returns_a_copy_without_extra_keys(self):
        raw = workout("water", 5, 5, (3, 4, 1, 3))
        raw["evil"] = raw["sets"][0]["evil"] = "x"
        out = tr.clean_workout(raw)
        self.assertNotIn("evil", json.dumps(out))
        raw["sets"][0]["reps"] = 40
        self.assertEqual(out["sets"][0]["reps"], 3)

    def test_random_hostile_structures(self):
        rng = random.Random(1234)
        for _ in range(3000):
            def value():
                return rng.choice(self.HOSTILE + [rng.uniform(-500, 500), rng.randint(-50, 500)])

            sets = [{k: value() for k in ("reps", "work_min", "rest_min", "zone") if rng.random() < 0.8}
                    if rng.random() < 0.9 else value() for _ in range(rng.randint(0, 12))]
            self.assert_safe(tr.clean_workout({"mode": rng.choice(list(tr.MODES) * 5 + self.HOSTILE),
                                               "sets": sets, "warmup_min": value(), "cooldown_min": value()}))


class CleanPlanTests(unittest.TestCase):
    LIB = {"a": 1, "b": 2, "c": 3}

    def test_not_a_plan(self):
        for bad in CleanWorkoutTests.HOSTILE + [{"week": "aaaaaaa"}, {"week": ["a"] * 6},
                                                {"week": ["a"] * 8}, {"week": {}}, {"load": [1] * 4}]:
            with self.subTest(bad=bad):
                plan, problems = tr.clean_plan(bad, self.LIB)
                self.assertIsNone(plan)
                self.assertTrue(problems)

    def test_hostile_days_become_rest(self):
        week = [None, 5, float("nan"), ["a"], {"a": 1}, True, "rest"]
        plan, problems = tr.clean_plan({"week": week}, self.LIB)
        self.assertEqual(plan, {"week": [[]] * 7, "load": [1.0] * 4})
        self.assertEqual(problems, [])

    def test_sessions_per_day_and_unknown_names(self):
        long_name = "z" * 10000
        plan, problems = tr.clean_plan({"week": ["a+b+c", " a + rest ", "nope+a", long_name, "", "+++", "rest+rest"]},
                                       self.LIB)
        self.assertEqual(plan["week"], [["a", "b"][:tr.SESSIONS_PER_DAY], ["a"], ["a"], [], [], [], []])
        self.assertEqual(len(problems), 2)
        self.assertTrue(all(len(p) < 100 for p in problems))

    def test_hostile_load_factors(self):
        low, high = tr.WEEK_FACTOR_RANGE
        for raw in CleanWorkoutTests.HOSTILE + [[float("nan")] * 4, [[], {}, None, "2"], [True] * 4,
                                                [1e308, -1e308, 999, -999], [1] * 100, [0.5]]:
            with self.subTest(raw=raw):
                plan, _ = tr.clean_plan({"week": ["a"] * 7, "load": raw}, self.LIB)
                self.assertEqual(len(plan["load"]), 4)
                self.assertTrue(all(math.isfinite(f) and low <= f <= high for f in plan["load"]), plan)

    def test_load_factors_clamped_and_padded(self):
        low, high = tr.WEEK_FACTOR_RANGE
        plan, _ = tr.clean_plan({"week": ["a"] * 7, "load": [1e308, -5]}, self.LIB)
        self.assertEqual(plan["load"], [high, low, 1.0, 1.0])

    def test_integer_load_too_large_for_float(self):
        plan, _ = tr.clean_plan({"week": ["a"] * 7, "load": [10 ** 400, 1, 1, 1]}, self.LIB)
        self.assertEqual(len(plan["load"]), 4)


class LibraryAndPlanTests(unittest.TestCase):
    def setUp(self):
        self.world = run.new_world(17, 2)
        self.club = self.world.clubs["claude"]

    def step(self, decision=None):
        for a in self.club["athletes"]:
            a["injured"] = 0
        self.world.step({"claude": decision or {}})

    def expected_weeks(self, athlete, names_by_day, factors):
        weekly = sum(tr.trimp(self.club["library"][n], athlete["gender"]) for day in names_by_day for n in day)
        return [round(weekly * f) for f in factors]

    def test_workouts_persist_and_plans_repeat_with_their_load(self):
        man = next(a for a in self.club["athletes"] if a["gender"] == "M")
        woman = next(a for a in self.club["athletes"] if a["gender"] == "W")
        plan = {"week": ["mine", "rest", "mine+mine", "rest", "mine", "rest", "rest"], "load": [1.1, 0.9, 0.7, 0.4]}
        days = [["mine"], ["mine", "mine"], ["mine"]]
        self.step({"workouts": {"mine": LONG}, "plans": {man["id"]: plan, woman["id"]: plan}})
        for turn in range(4):
            with self.subTest(turn=turn):
                self.assertEqual(self.club["library"]["mine"], tr.clean_workout(LONG))
                view = self.world.observation("claude")["your_club"]
                self.assertIn("mine", view["workout_library"])
                for a in (man, woman):
                    self.assertEqual(view["current_plans"][a["id"]], plan)
                    self.assertEqual(a["load_log"]["weekly_trimp"], self.expected_weeks(a, days, plan["load"]))
                self.step()

    def test_redefining_a_workout_changes_repeated_plans(self):
        a = self.club["athletes"][0]
        self.step({"workouts": {"mine": LONG}, "plans": {a["id"]: {"week": ["mine"] + ["rest"] * 6}}})
        first = a["load_log"]["weekly_trimp"]
        self.step({"workouts": {"mine": workout("water", 0, 0, (1, 20, 0, 1))}})
        self.assertLess(a["load_log"]["weekly_trimp"][0], first[0])

    def test_invalid_updates_keep_the_old_workout_and_plan(self):
        a = self.club["athletes"][0]
        plan = {"week": ["mine"] + ["rest"] * 6, "load": [1, 1, 1, 1]}
        self.step({"workouts": {"mine": LONG}, "plans": {a["id"]: plan}})
        self.step({"workouts": {"mine": {"mode": []}, "rest": LONG, "x+y": LONG, "  ": LONG},
                   "plans": {a["id"]: {"week": ["mine"]}}})
        self.assertEqual(self.club["library"]["mine"], tr.clean_workout(LONG))
        self.assertFalse({"rest", "x+y", ""} & set(self.club["library"]))
        self.assertEqual(self.club["plans"][a["id"]]["week"][0], ["mine"])
        self.assertTrue(any("rejected" in n for n in self.club["news"]))

    def test_one_clubs_library_is_private(self):
        self.step({"workouts": {"secret_session": LONG}})
        self.assertNotIn("secret_session", self.world.clubs["codex"]["library"])
        self.assertNotIn("secret_session", json.dumps(self.world.observation("codex")))

    def test_too_many_workouts(self):
        self.step({"workouts": {f"w{i:04}": LONG for i in range(500)}})
        self.assertLessEqual(len(self.club["library"]), tr.MAX_WORKOUTS)

    def test_new_workout_does_not_push_out_one_in_use(self):
        a = self.club["athletes"][0]
        self.step({"workouts": {"keep": LONG}, "plans": {a["id"]: {"week": ["keep"] * 7}}})
        for i in range(tr.MAX_WORKOUTS * 2):
            self.step({"workouts": {f"spare{i}": LONG}})
            if self.world.finished:
                break
            self.assertIn("keep", self.club["library"])
            self.assertLessEqual(len(self.club["library"]), tr.MAX_WORKOUTS)

    def test_full_replacement_library_does_not_orphan_saved_plans(self):
        # Fill the library with workouts in use, then send a full set of new ones without new plans.
        a = self.club["athletes"][0]
        old = [f"old{i}" for i in range(tr.MAX_WORKOUTS)]
        week = ["+".join(old[i:i + 2]) or "rest" for i in range(0, 14, 2)]
        self.step({"workouts": {n: LONG for n in old}, "plans": {a["id"]: {"week": week}}})
        self.step({"workouts": {f"new{i}": LONG for i in range(tr.MAX_WORKOUTS)}})
        self.step()
        used = {n for day in self.club["plans"][a["id"]]["week"] for n in day}
        self.assertLessEqual(used, set(self.club["library"]))

    def test_full_replacement_library_keeps_default_programme_training(self):
        # Athletes with no plan of their own must not silently stop training.
        self.step({"workouts": {f"new{i}": LONG for i in range(tr.MAX_WORKOUTS)}})
        self.assertTrue(all(sum(a["load_log"]["weekly_trimp"]) > 0 for a in self.club["athletes"]))


class LoadModelTests(unittest.TestCase):
    def test_atl_reacts_faster_than_ctl_to_more_load(self):
        out = block(HEAVY_PLAN, 40, 40)
        self.assertGreater(out["ctl"], 40)
        self.assertGreater(out["atl"] - 40, out["ctl"] - 40)

    def test_atl_reacts_faster_than_ctl_to_rest(self):
        out = block(REST_PLAN, 60, 60)
        self.assertLess(out["ctl"], 60)
        self.assertGreater(60 - out["atl"], 60 - out["ctl"])

    def test_taper_gives_positive_form(self):
        ctl = atl = 40.0
        history = []
        for _ in range(3):
            out = block(HEAVY_PLAN, ctl, atl, history)
            ctl, atl, history = out["ctl"], out["atl"], out["history"]
        taper = block({"week": HEAVY_PLAN["week"], "load": [0.8, 0.6, 0.4, 0.3]}, ctl, atl, history)
        self.assertGreater(taper["ctl"] - taper["atl"], 0)
        self.assertGreater(taper["ctl"] - taper["atl"], ctl - atl)
        tol = 100
        self.assertLess(tr.fatigue_index(taper["ctl"], taper["atl"], tol), tr.fatigue_index(ctl, atl, tol))

    def test_rest_gives_no_load_or_stimulus(self):
        out = block(REST_PLAN)
        self.assertEqual(out["weekly_trimp"], [0, 0, 0, 0])
        self.assertTrue(all(v == 0 for v in out["stimulus"].values()))
        self.assertEqual(out["monotony"], 0)

    def test_rest_weeks_cause_detraining(self):
        world = run.new_world(23, 1)
        club = world.clubs["claude"]
        before = {a["id"]: dict(a) for a in club["athletes"]}
        world.step({"claude": {"plans": {a["id"]: REST_WEEK for a in club["athletes"]}}})
        for a in club["athletes"]:
            old = before[a["id"]]
            self.assertLess(a["ctl"], old["ctl"])
            self.assertLess(a["atl"], a["ctl"])
            for skill in SKILLS:
                self.assertLess(a[skill], old[skill], (a["id"], skill))

    def test_load_spike_shows_in_peak_ratio(self):
        steady = block(HEAVY_PLAN)
        history = steady["history"]
        steady = block(HEAVY_PLAN, history=history)
        spike = block(HEAVY_PLAN, history=[w * 0.3 for w in history])
        self.assertGreater(spike["peak_ratio"], steady["peak_ratio"])

    def test_load_spikes_raise_injury_risk(self):
        base = {"peak_ratio": 1.0, "mean_daily": 50, "sprint_minutes": 0, "gym_minutes": 0}
        risks = [tr.injury_risk({**base, "peak_ratio": r}, 100, 1.0, 1) for r in (1.0, 2.0, 2.5)]
        self.assertLess(risks[0], risks[1])
        self.assertLess(risks[1], risks[2])

    def test_other_injury_risk_factors_and_bounds(self):
        base = {"peak_ratio": 1.0, "mean_daily": 50, "sprint_minutes": 0, "gym_minutes": 0}
        normal = tr.injury_risk(base, 100, 1.0, 1)
        for key, value in (("mean_daily", 200), ("sprint_minutes", 1000), ("gym_minutes", 3000)):
            self.assertGreater(tr.injury_risk({**base, key: value}, 100, 1.0, 1), normal, key)
        self.assertGreater(tr.injury_risk(base, 100, 1.5, 1), normal)
        self.assertLess(tr.injury_risk(base, 100, 1.0, 5), normal)
        extreme = {"peak_ratio": 1e9, "mean_daily": 1e9, "sprint_minutes": 1e9, "gym_minutes": 1e9}
        self.assertTrue(0 <= tr.injury_risk(extreme, 1, 1.5, 1) <= 1)

    def test_fatigue_index_is_bounded_and_juniors_tolerate_less(self):
        self.assertEqual(tr.fatigue_index(0, 1e9, 100), 100)
        self.assertEqual(tr.fatigue_index(1e9, 0, 100), 0)
        self.assertLess(tr.tolerance(16, 1), tr.tolerance(23, 1))


class ObservationTests(unittest.TestCase):
    def walk(self, node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k, v
                yield from self.walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from self.walk(v)

    def test_no_hidden_values_leak_during_a_game(self):
        seed = 918273645
        world = run.new_world(seed, 2)
        record = {"seed": seed, "seasons": 2, "demo": True, "notebooks": {}, "log": []}
        while not world.finished:
            for cid in world.clubs:
                obs = world.observation(cid)
                text = json.dumps(obs, allow_nan=False)
                for secret in ("potential\":", "fragility", "seed", str(seed)):
                    self.assertNotIn(secret, text)
                self.assertFalse({"potential", "fragility", "seed"} & {k for k, _ in self.walk(obs)})
                for a in world.clubs[cid]["athletes"]:
                    for key in ("fragility", "potential"):
                        # Only long decimals: a value clamped to a round number would match unrelated digits.
                        if len(repr(a[key])) > 10:
                            self.assertNotIn(repr(a[key]), text)
            run.play_turn(world, record, True, {})

    def test_prompt_does_not_leak_hidden_values(self):
        world = run.new_world(918273645, 1)
        prompt = coaches.build_prompt(world.observation("claude"), "")
        self.assertNotIn("fragility", prompt)
        self.assertNotIn("918273645", prompt)


class CustomDecisionReplayTests(unittest.TestCase):
    def test_replay_with_coach_written_programmes_is_exact(self):
        world = run.new_world(31, 2)
        record = {"seed": 31, "seasons": 2, "log": []}
        rng = random.Random(5)
        while not world.finished:
            decisions = {cid: bots.decide(world.observation(cid), cid) for cid in bots.PERSONALITIES}
            ai = {}
            for cid in run.AI_CLUBS:
                base = bots.decide(world.observation(cid), "balanced")
                name = f"own{rng.randint(1, 3)}"
                base["workouts"] = {**base["workouts"], name: workout("water", 10, 5, (rng.randint(1, 6), 5, 1, 3))}
                # Only some athletes get a new plan, so the others repeat their last one.
                base["plans"] = {a["id"]: {"week": [name, "rest"] * 3 + ["rest"],
                                           "load": [rng.uniform(0.3, 1.4) for _ in range(4)]}
                                 for a in world.clubs[cid]["athletes"] if rng.random() < 0.3}
                ai[cid] = base
            record["log"].append(json.loads(json.dumps({"decisions": ai})))
            decisions.update(json.loads(json.dumps(ai)))
            world.step(decisions)
        again = run.replay(json.loads(json.dumps(record)))
        for attr in ("history", "results", "clubs", "national_teams", "champions"):
            self.assertEqual(getattr(world, attr), getattr(again, attr), attr)


class GarbageGameTests(unittest.TestCase):
    # A small name pool keeps this independent of the library-overflow case, which has its own tests.
    NAMES = ["a", "b", "c", " a ", "steady", "gym", "drills", "rest", "x+y", "", "q" * 80]
    JUNK = [None, True, 0, -3, 10 ** 9, 1.5, -1e308, 1e308, float("nan"), float("inf"), float("-inf"),
            "", "x", "rest", "a+b", [], [None], [[]], [{}], {}, {"a": {}}, {"": []}]

    def test_fixed_garbage(self):
        world = run.new_world(3, 1)
        junk = [None, [], "x", 7, {"workouts": [1], "plans": "no", "entries": "no", "upgrades": [None, "rocket"]},
                {"workouts": {"a": {"mode": [], "sets": {}}}, "plans": {"A1": {"week": [{}] * 7, "load": {}}},
                 "entries": {"M_K1_200": [[["A1"]], 5, "A1"], "W_K4_500": {}}, "upgrades": [[], {}]}]
        i = 0
        while not world.finished:
            world.step({cid: junk[i % len(junk)] for cid in world.clubs})
            i += 1

    def test_random_garbage_over_several_seasons(self):
        rng = random.Random(99)
        world = run.new_world(4, 4)
        accepted_plans = 0

        def junk():
            return rng.choice(self.JUNK)

        def maybe(good):
            return good if rng.random() < 0.75 else junk()

        def a_workout():
            return maybe({"mode": maybe(rng.choice(tr.MODES)), "warmup_min": maybe(rng.uniform(0, 50)),
                          "cooldown_min": maybe(5),
                          "sets": maybe([maybe({k: maybe(rng.randint(0, 12))
                                                for k in ("reps", "work_min", "rest_min", "zone")})
                                         for _ in range(rng.randint(0, 10))])})

        def a_plan():
            return maybe({"week": maybe([maybe("+".join(rng.choices(self.NAMES, k=rng.randint(1, 3))))
                                         for _ in range(rng.choice([7] * 9 + [6, 8]))]),
                          "load": maybe([maybe(rng.uniform(-1, 3)) for _ in range(rng.randint(0, 6))])})

        def decision(club):
            ids = [a["id"] for a in club["athletes"]] + ["A0", "nobody"]
            return maybe({
                "workouts": maybe({rng.choice(self.NAMES): a_workout() for _ in range(rng.randint(0, 8))}),
                "plans": maybe({i: a_plan() for i in rng.sample(ids, rng.randint(0, len(ids)))}),
                "entries": maybe({e: maybe([maybe([maybe(rng.choice(ids)) for _ in range(rng.randint(1, 4))])
                                            for _ in range(rng.randint(0, 4))]) for e in EVENTS}),
                "upgrades": maybe([maybe(rng.choice(list(FACILITIES))) for _ in range(rng.randint(0, 4))]),
                "extra": junk(),
            })

        turns = 0
        while not world.finished:
            for cid in world.clubs:
                json.dumps(world.observation(cid), allow_nan=False)
            world.step({cid: decision(c) for cid, c in world.clubs.items()})
            turns += 1
            for club in world.clubs.values():
                accepted_plans += len(club["plans"])
                self.assertLessEqual(len(club["library"]), tr.MAX_WORKOUTS)
                for a in club["athletes"]:
                    for key in SKILLS + ("fatigue", "morale", "ctl", "atl"):
                        self.assertTrue(math.isfinite(a[key]), key)
                    for key in SKILLS + ("fatigue", "morale"):
                        self.assertTrue(0 <= a[key] <= 100, (key, a[key]))
                    self.assertTrue(a["ctl"] >= 0 and a["atl"] >= 0)
        self.assertEqual(turns, 4 * TURNS_PER_SEASON)
        self.assertGreater(accepted_plans, 0)


class ReportTests(unittest.TestCase):
    def test_report_data_stays_readable_by_a_browser_after_nan_reply(self):
        # Python's JSON parser accepts NaN from a coach, but the report page uses the browser's JSON.parse.
        world = run.new_world(2, 1)
        decision = json.loads('{"plans": {"A1": {"load": [NaN, Infinity, 1, 1]}}}')
        record = {"seed": 2, "demo": True,
                  "log": [{"season": 1, "turn": 1, "decisions": {"claude": decision}, "errors": {}, "news": {}}]}
        with tempfile.TemporaryDirectory() as box:
            path = Path(box) / "report.html"
            viewer.write_report(world, record, run.AI_CLUBS, path)
            page = path.read_text(encoding="utf-8")
        data = page.split('<script id="data" type="application/json">')[1].split("</script>")[0]

        def reject(token):
            raise AssertionError(f"report data contains {token}, which JSON.parse cannot read")

        json.loads(data, parse_constant=reject)


if __name__ == "__main__":
    unittest.main()
