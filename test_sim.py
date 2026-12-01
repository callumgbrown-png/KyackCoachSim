import copy
import json
import math
import random
import re
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import adaptation as ad
import athletes as ath
import bots
import coaches
import dilemmas
import engine
import health
import monitoring as mon
import physiology as ph
import reports
import run
import training as tr
import viewer
from engine import (BOATS, CONDITIONS, EVENTS, FACILITIES, FORECAST_ACCURACY, JUNIOR_MAX_AGE, MAX_LEVEL, MAX_NEWS,
                    MEETS, NATIONAL_POINTS, POINTS, SQUAD_AGES, STANDARD, TURNS_PER_SEASON, upgrade_cost,
                    week_info)

CAPACITIES = ad.CAPS                       # cp, wprime, fmax, eff: the hidden capacities that replaced skills
# The only keys a coach sees for an athlete (World._view_athlete).
VIEW_KEYS = {"personality", "id", "name", "gender", "age", "height_cm", "potential_range", "unavailable_weeks", "injury",
             "return_volume", "national_team", "life", "load_tolerance_per_day", "measured_load",
             "maturity_offset", "log", "older", "latest"}


def play(seed, seasons=1):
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
HEAVY_PLAN = {"week": [["long"]] * 6 + [[]], "load": 1.0}
REST_PLAN = {"week": [[]] * 7, "load": 1.0}
REST_WEEK = {"week": ["rest"] * 7, "load": 1.0}


def week(plan, ctl=50.0, atl=50.0, history=(), gender="M", done=None, library=None, atl_days=tr.ATL_DAYS):
    library = library or {"long": tr.clean_workout(LONG)}
    done = done or [[True] * len(day) for day in plan["week"]]
    return tr.simulate_week(plan, library, gender, ctl, atl, list(history), done, atl_days=atl_days)


def clear_injuries(world):
    for club in world.clubs.values():
        for a in club["athletes"]:
            a["injured"] = 0
            a["injury"] = None
            a["out"] = False
            a["hurt"] = None
            a["health"]["injury"] = None
            a["health"]["ill"] = 0
            a["health"]["ramp"] = []


def set_out(a, weeks, site):
    """Put an athlete out for `weeks` more weeks, as World._health_news would after an injury or illness
    (site "illness" for an illness)."""
    if site == "illness":
        a["health"]["ill"] = weeks
    else:
        a["health"]["injury"] = {"site": site, "length": weeks, "weeks_left": weeks, "after_niggle": False}
    a["injured"], a["injury"] = weeks, site


def raced_ids(meet):
    return {i for lanes in meet["events"].values() for x in lanes for i in x["crew_ids"]}


class SimTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world, cls.record = play(11, 2)

    def test_equal_start(self):
        world = run.new_world(5, 1)
        # Every hidden value (physiology, capacities, traits), the timetable and the health state are
        # identical in every club; only ids and names differ.
        keys = ("gender", "age", "height_cm", "potential", "fragility", "life", "health", "ctl", "atl",
                "fatigue", "morale") + ath.HIDDEN_KEYS
        squads = [[json.dumps([a[k] for k in keys], sort_keys=True) for a in c["athletes"]]
                  for c in world.clubs.values()]
        self.assertTrue(all(s == squads[0] for s in squads))
        a = world.clubs["claude"]["athletes"][0]
        self.assertFalse({"sprint", "endurance", "technique", "strength"} & set(a))      # old skills are gone
        for c in CAPACITIES:
            self.assertTrue(math.isfinite(a[c]) and a[c] > 0, c)

    def test_hidden_information(self):
        world = run.new_world(5, 1)
        obs = world.observation("claude")
        text = json.dumps(obs)
        for secret in ('"potential":', "fragility", "seed"):
            self.assertNotIn(secret, text)
        for view in obs["your_club"]["athletes"]:
            self.assertEqual(set(view), VIEW_KEYS)

    def test_replay_is_exact(self):
        again = run.replay(json.loads(json.dumps(self.record)))
        self.assertEqual(self.world.history, again.history)
        self.assertEqual(self.world.results, again.results)
        self.assertEqual(self.world.clubs, again.clubs)
        self.assertEqual(self.world.national_teams, again.national_teams)
        self.assertEqual(self.world.champions, again.champions)

    def test_season_is_52_weeks(self):
        self.assertEqual(TURNS_PER_SEASON, 52)
        self.assertEqual(len(self.world.history), 2 * 52)
        self.assertEqual([(h["season"], h["turn"]) for h in self.world.history],
                         [(s, t) for s in (1, 2) for t in range(1, 53)])
        self.assertEqual(len(self.world.results), 2 * len(MEETS))
        self.assertEqual(len(self.world.champions), 2)

    def test_illegal_entries_are_refused(self):
        world = run.new_world(3, 1)
        world.step({})
        clear_injuries(world)
        club = world.clubs["claude"]
        men = [a["id"] for a in club["athletes"] if a["gender"] == "M"]
        woman = next(a["id"] for a in club["athletes"] if a["gender"] == "W")
        theirs = world.clubs["codex"]["athletes"][0]["id"]

        def valid(entries):
            return world._entries(club, world._sanitise({"entries": entries}))

        self.assertEqual(valid({"M_K1_200": [[theirs]]}), {})
        self.assertEqual(valid({"M_K1_200": [[woman]]}), {})
        self.assertEqual(valid({"M_K1_200": [[men[0]], [men[0]]]}), {"M_K1_200": [[men[0]]]})
        self.assertEqual(valid({"M_K2_500": [[men[0], men[0]]]}), {})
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
        world = run.new_world(21, 5)
        first_ids = {a["id"] for c in world.clubs.values() for a in c["athletes"]}
        while not world.finished:
            world.step({})
        per_gender = len(SQUAD_AGES)
        for club in world.clubs.values():
            self.assertEqual(sorted(a["gender"] for a in club["athletes"]), ["M"] * per_gender + ["W"] * per_gender)
            self.assertEqual(len({a["id"] for a in club["athletes"]}), 2 * per_gender)
        now = {a["id"] for c in world.clubs.values() for a in c["athletes"]}
        self.assertTrue(now - first_ids, "nobody retired in 5 seasons")

    def test_national_teams(self):
        selecting = {f"{g}_{b}" for _, kind, boats in MEETS.values() for b in boats for g in "MW"}
        self.assertEqual(len(selecting), 10)
        self.assertEqual(len(self.world.national_teams), 2)
        for team in self.world.national_teams:
            self.assertEqual(set(team["events"]), selecting)
            for places in team["events"].values():
                self.assertEqual(set(places), {"senior", "junior"})
                self.assertTrue(all(len(p) <= 2 for p in places.values()))
                for p in places["senior"] + places["junior"]:
                    self.assertNotEqual(p["time"], None)
        for meet in self.world.results:
            selection = MEETS[meet["turn"]][2]
            for event, lanes in meet["events"].items():
                if event[2:] in selection:
                    # A selection event scores only national places.
                    for x in lanes:
                        self.assertIn(x["points"], (0, NATIONAL_POINTS["senior"], NATIONAL_POINTS["junior"]))
                        if x["points"]:
                            self.assertEqual(x["reached"], "final")

    def test_only_finals_score(self):
        for meet in self.world.results:
            selection = MEETS[meet["turn"]][2]
            weight = 2 if meet["type"] == "championships" else 1
            for event, lanes in meet["events"].items():
                if event[2:] in selection:
                    continue
                finished_finals = [x for x in lanes if x["reached"] == "final" and x["status"] is None]
                for x in lanes:
                    if x["reached"] != "final" or x["status"] is not None:
                        self.assertEqual(x["points"], 0, (event, x))
                for x in finished_finals:
                    expected = POINTS[x["place"] - 1] * weight if x["place"] <= len(POINTS) else 0
                    self.assertEqual(x["points"], expected, (event, x))

    def test_race_format(self):
        for meet in self.world.results:
            for event, lanes in meet["events"].items():
                if event.rsplit("_", 1)[1].isdigit():      # marathon and wild water are one race for all boats
                    self.assertLessEqual(sum(x["reached"] == "final" for x in lanes), 9, event)
                self.assertEqual([x["place"] for x in lanes], list(range(1, len(lanes) + 1)))
                athletes = [i for x in lanes for i in x["crew_ids"]]
                self.assertEqual(len(athletes), len(set(athletes)))
                # Final lanes come first.
                stages = [x["reached"] == "final" for x in lanes]
                self.assertEqual(stages, sorted(stages, reverse=True))

    def test_times_are_plausible(self):
        limits = {"M_K1_200": (34, 52), "M_K1_1000": (205, 300), "W_K1_500": (108, 160)}
        for meet in self.world.results:
            if meet["type"] in ("marathon", "wildwater"):
                continue
            for event, (low, high) in limits.items():
                winner = meet["events"][event][0]
                self.assertIsNotNone(winner["time"])
                self.assertTrue(low < winner["time"] < high, (event, winner["time"]))

    def test_observation_after_the_match(self):
        self.assertTrue(self.world.finished)
        obs = self.world.observation("claude")
        json.dumps(obs, allow_nan=False)
        self.assertEqual(obs["week"], TURNS_PER_SEASON)
        self.assertEqual(obs["season"], 2)
        self.assertIsNone(obs["meet_this_week"])

    def test_observation_does_not_name_the_ai_seats(self):
        # Neutral club names only help if the internal seat ids never reach a coach either.
        for cid in self.world.clubs:
            text = json.dumps(self.world.observation(cid)).lower()
            for seat in run.AI_CLUBS:
                self.assertNotIn(f'"{seat}"', text, f"club id '{seat}' visible to {cid}")

    def test_observation_is_a_copy(self):
        before = copy.deepcopy((self.world.clubs, self.world.national_teams, self.world.results))
        obs = self.world.observation("claude")
        club = obs["your_club"]
        club["athletes"][0]["latest"]["tt200"] = [1, 1]
        club["athletes"][0]["log"].append("injected")
        club["athletes"][0]["potential_range"][0] = -1
        club["facilities"]["gym"] = 99
        club["workout_library"][next(iter(club["workout_library"]))]["sets"][0]["reps"] = 999
        club["news"].append("injected")
        club["crew_cohesion"]["x"] = 1
        obs["league_table"][0]["total_points"] = 10 ** 6
        if obs["national_team"]:
            obs["national_team"]["events"].clear()
        if obs["last_meet"]:
            obs["last_meet"]["finals"].clear()
        self.assertEqual(before, (self.world.clubs, self.world.national_teams, self.world.results))
        self.assertNotEqual(self.world.observation("claude"), obs)


class CalendarTests(unittest.TestCase):
    def test_week_info_dates(self):
        monday, race, phase = week_info(1, 1)
        self.assertEqual(monday, date(2026, 10, 5))
        self.assertEqual(race, date(2026, 10, 10))
        self.assertEqual(phase, "winter")
        self.assertEqual(week_info(2, 1)[0], date(2026, 10, 5) + timedelta(days=364))
        for season in (1, 2, 3):
            for w in range(1, TURNS_PER_SEASON + 1):
                monday, race, _ = week_info(season, w)
                self.assertEqual(monday.weekday(), 0)
                self.assertEqual(race.weekday(), 5)
                self.assertEqual((race - monday).days, 5)
        self.assertEqual(week_info(1, 52)[0] + timedelta(days=7), week_info(2, 1)[0])

    def test_phases_follow_the_months(self):
        for w in range(1, TURNS_PER_SEASON + 1):
            monday, _, phase = week_info(1, w)
            if monday.month in (10, 11, 12, 1, 2):
                self.assertEqual(phase, "winter", w)
            elif monday.month in (3, 4):
                self.assertEqual(phase, "spring", w)
            else:
                self.assertEqual(phase, "off-season" if w > max(MEETS) else "summer", w)

    def test_meets(self):
        self.assertEqual(MEETS[27][1], "selection")
        self.assertEqual(set(MEETS[27][2]), {"K1_200", "K1_500", "K1_1000"})
        self.assertEqual(MEETS[34][1], "selection")
        self.assertEqual(set(MEETS[34][2]), {"K2_500", "K4_500"})
        self.assertEqual(week_info(1, 27)[1].month, 4)          # K1 selection in April
        self.assertEqual(week_info(1, 34)[1].month, 5)          # crew selection at the end of May
        self.assertGreaterEqual(week_info(1, 34)[1].day, 25)
        self.assertEqual([k for k, (_, t, _) in MEETS.items() if t == "championships"], [48])
        self.assertTrue(all(1 <= w <= TURNS_PER_SEASON for w in MEETS))


class NationalSelectionTests(unittest.TestCase):
    def setUp(self):
        self.world = run.new_world(3, 1)
        self.world.turn = 27

    def lane(self, cid, age, time, reached="final", status=None):
        a = next(x for x in self.world.clubs[cid]["athletes"] if x["gender"] == "M")
        return {"place": 0, "club": self.world.clubs[cid]["name"], "club_id": cid, "crew": [a["name"]],
                "crew_ids": [a["id"]], "ages": [age], "time": time, "status": status, "reached": reached,
                "points": 0}

    def select(self, lanes, event="M_K1_500"):
        report = {"events": {event: lanes}}
        self.world._select_national_team(report, ("K1_200", "K1_500", "K1_1000"), "flat calm")
        return self.world.national_teams[-1]["events"][event]

    def test_senior_and_junior_places(self):
        self.assertEqual(STANDARD, {"senior": 0.10, "junior": 0.18})
        elite = EVENTS["M_K1_500"][1][0]
        senior, junior = elite * (1 + STANDARD["senior"]), elite * (1 + STANDARD["junior"])
        self.assertLess(senior, junior)
        lanes = [self.lane("claude", 24, senior - 10), self.lane("codex", 17, senior - 8),
                 self.lane("grinder", 17, senior - 5), self.lane("racer", JUNIOR_MAX_AGE + 1, senior - 4),
                 self.lane("academy", JUNIOR_MAX_AGE, junior - 1), self.lane("cautious", 16, junior - 0.5),
                 self.lane("gemini", 16, senior - 20, reached="heat 1"),
                 self.lane("balanced", 16, senior - 30, status="capsized")]
        points = {cid: c["points"] for cid, c in self.world.clubs.items()}
        places = self.select(lanes)
        self.assertEqual([p["club_id"] for p in places["senior"]], ["claude", "codex"])
        self.assertEqual([p["club_id"] for p in places["junior"]], ["grinder", "academy"])
        gained = {cid: c["points"] - points[cid] for cid, c in self.world.clubs.items()}
        self.assertEqual(gained, {"claude": 8, "codex": 8, "grinder": 5, "academy": 5, "racer": 0,
                                  "cautious": 0, "gemini": 0, "balanced": 0})
        self.assertEqual([x["points"] for x in lanes], [8, 8, 5, 0, 5, 0, 0, 0])
        squad = {a["id"]: a for c in self.world.clubs.values() for a in c["athletes"]}
        self.assertEqual(squad[lanes[0]["crew_ids"][0]]["national"], "senior")
        self.assertEqual(squad[lanes[2]["crew_ids"][0]]["national"], "junior")
        self.assertIsNone(squad[lanes[3]["crew_ids"][0]]["national"])

    def test_standard_can_leave_places_empty(self):
        elite = EVENTS["M_K1_500"][1][0]
        junior = elite * (1 + STANDARD["junior"])
        lanes = [self.lane("claude", 25, junior - 1), self.lane("codex", 17, junior - 0.5),
                 self.lane("grinder", 16, junior + 1)]
        places = self.select(lanes)
        self.assertEqual(places["senior"], [])
        self.assertEqual([p["club_id"] for p in places["junior"]], ["codex"])

    def test_one_club_can_take_both_places(self):
        elite = EVENTS["M_K1_500"][1][0]
        lanes = [self.lane("claude", 25, elite), self.lane("claude", 25, elite + 1),
                 self.lane("codex", 25, elite + 2)]
        lanes[1]["crew_ids"] = ["other"]
        places = self.select(lanes)
        self.assertEqual([p["club_id"] for p in places["senior"]], ["claude", "claude"])


class FairnessTests(unittest.TestCase):
    def test_equal_times_are_broken_by_a_seeded_draw(self):
        world = run.new_world(13, 1)
        winners = []
        with mock.patch.object(engine, "round", lambda x, n=None: 100.0, create=True):
            for turn in range(1, 30):
                world.turn = turn
                for event in ("M_K1_500", "W_K1_200"):
                    field = []
                    for cid, club in world.clubs.items():
                        a = next(x for x in club["athletes"] if x["gender"] == event[0])
                        field.append({"cid": cid, "number": 0, "crew": [a], "cohesion": 0})
                    ranking = world._round(event, "flat calm", "final", field)
                    finished = [b for b in ranking if b["status"] is None]
                    self.assertEqual([b["tie"] for b in finished], sorted(b["tie"] for b in finished))
                    winners.append(finished[0]["cid"])
        self.assertGreater(len(set(winners)), 3, winners)
        self.assertLess(winners.count(next(iter(world.clubs))), len(winners) / 2)

    def test_tied_season_champion_is_drawn(self):
        champions = []
        for seed in range(1, 31):
            world = run.new_world(seed, 1)
            world.turn = TURNS_PER_SEASON          # no meets raced: every club is level
            world.step({})
            self.assertTrue(world.finished)
            champions.append(world.champions[0]["club"])
        self.assertGreater(len(set(champions)), 2, champions)
        again = run.new_world(1, 1)
        again.turn = TURNS_PER_SEASON
        again.step({})
        self.assertEqual(again.champions[0]["club"], champions[0])

    def test_scouting_levels_are_independent_readings(self):
        world = run.new_world(5, 1)
        fractions = {}
        for cid, club in world.clubs.items():
            for level in range(1, 6):
                club["facilities"]["scouting"] = level
                width = 30 - 5 * level
                for a in club["athletes"]:
                    lo, hi = world.scouted_potential(club, a)
                    self.assertEqual([lo, hi], world.scouted_potential(club, a))
                    self.assertLessEqual(lo, a["potential"] + 0.5)
                    self.assertGreaterEqual(hi, a["potential"] - 0.5)
                    self.assertLessEqual(hi - lo, width + 1)
                    if 20 < lo and hi < 99:
                        fractions.setdefault((cid, a["id"]), {})[level] = (a["potential"] - lo) / width

        def correlation(l1, l2):
            pairs = [(f[l1], f[l2]) for f in fractions.values() if l1 in f and l2 in f]
            n = len(pairs)
            mx, my = sum(p[0] for p in pairs) / n, sum(p[1] for p in pairs) / n
            cov = sum((x - mx) * (y - my) for x, y in pairs)
            sx = math.sqrt(sum((x - mx) ** 2 for x, _ in pairs))
            sy = math.sqrt(sum((y - my) ** 2 for _, y in pairs))
            return cov / (sx * sy), n

        for l1, l2 in ((1, 2), (1, 5), (3, 4)):
            r, n = correlation(l1, l2)
            self.assertGreater(n, 60)
            self.assertLess(abs(r), 0.5, (l1, l2, r))

    def test_forecast_accuracy(self):
        right = total = 0
        for seed in range(1, 31):
            world = run.new_world(seed, 1)
            for turn in range(1, TURNS_PER_SEASON + 1):
                world.turn = turn
                forecast = world.forecast()
                self.assertIn(forecast, CONDITIONS)
                self.assertEqual(forecast, world.forecast())      # stable within a week
                right += forecast == world.conditions()
                total += 1
        self.assertAlmostEqual(right / total, FORECAST_ACCURACY, delta=0.05)

    def test_forecast_in_observation_matches(self):
        world = run.new_world(9, 1)
        for turn in MEETS:
            world.turn = turn
            self.assertEqual(world.observation("claude")["meet_this_week"]["weather_forecast"], world.forecast())


class AvailabilityTests(unittest.TestCase):
    def setUp(self):
        self.world = run.new_world(41, 1)
        self.club = self.world.clubs["claude"]
        self.men = [a for a in self.club["athletes"] if a["gender"] == "M"]

    def plan_for(self, athletes):
        return {a["id"]: {"week": ["steady", "steady+gym", "rest", "drills", "steady", "gym", "rest"], "load": 1.0}
                for a in athletes}

    def view(self, a):
        return next(x for x in self.world.observation("claude")["your_club"]["athletes"] if x["id"] == a["id"])

    def test_unavailable_athlete_neither_trains_nor_races(self):
        # An illness already known at the start of the week: no sessions, no racing; the health state
        # counts the weeks down and a 75% return week follows.
        out, fit = self.men[0], self.men[1]
        set_out(out, 2, "illness")
        self.world.turn = 31
        view = self.view(out)
        self.assertEqual((view["unavailable_weeks"], view["injury"], view["return_volume"]), (2, "illness", None))
        self.world.step({"claude": {"plans": self.plan_for([out, fit]),
                                    "entries": {"M_K1_200": [[out["id"]]], "M_K1_500": [[fit["id"]]]}}})
        self.assertEqual(out["load_log"]["weekly_trimp"], 0)
        self.assertEqual(out["load_log"]["sessions_missed"], 6)
        self.assertNotIn(out["id"], raced_ids(self.world.results[-1]))
        self.assertTrue(any("already unavailable" in n for n in self.club["news"]))
        if fit["hurt"] is None:
            self.assertIn(fit["id"], raced_ids(self.world.results[-1]))
        self.assertEqual((out["injured"], out["health"]["ill"]), (1, 1))     # health_week counted down
        self.assertEqual(self.view(out)["unavailable_weeks"], 1)
        self.world.step({})
        self.assertEqual(out["load_log"]["weekly_trimp"], 0)
        self.assertEqual((out["injured"], out["injury"]), (0, None))
        self.assertEqual(out["health"]["ramp"], list(health.ILLNESS_RETURN))
        self.assertEqual(self.view(out)["return_volume"], health.ILLNESS_RETURN[0])
        self.world.step({})
        if out["hurt"] != "ill":
            self.assertGreater(out["load_log"]["weekly_trimp"], 0)

    def test_injured_athlete_does_only_allowed_sessions(self):
        # A wrist injury allows light drills only, at health.INJURED_LOAD; then a 50% -> 75% return ramp.
        a = self.men[0]
        set_out(a, 2, "wrist")
        plan = {a["id"]: {"week": ["steady", "steady+gym", "rest", "drills", "steady", "gym", "rest"], "load": 1.0}}
        self.world.step({"claude": {"plans": plan}})
        drills = tr.simulate_week({"week": [[], [], [], ["drills"], [], [], []], "load": health.INJURED_LOAD},
                                  self.club["library"], "M", 50, 50, [])
        self.assertEqual(a["load_log"]["sessions_missed"], 5)
        self.assertEqual(a["load_log"]["weekly_trimp"], round(drills["weekly_trimp"]))
        self.assertEqual(a["injured"], 1)
        self.assertEqual(self.view(a)["injury"], "wrist")
        self.world.step({})
        self.assertEqual((a["injured"], a["injury"]), (0, None))
        self.assertEqual(a["health"]["ramp"], health.return_plan({"length": 2}))
        self.assertEqual(self.view(a)["return_volume"], health.RETURN_STEPS[0])
        self.assertEqual(self.view(a)["unavailable_weeks"], 0)

    def test_injured_this_week_cannot_race(self):
        a = self.men[1]
        self.world.turn = 31
        with mock.patch.object(health, "weekly_injury_hazard", lambda *args, **kw: 1.0):
            self.world.step({"claude": {"plans": self.plan_for([a]), "entries": {"M_K1_500": [[a["id"]]]}}})
        self.assertEqual(self.world.results[-1]["events"]["M_K1_500"], [])
        self.assertEqual(a["hurt"], "injured")
        self.assertGreater(a["load_log"]["weekly_trimp"], 0)    # trained this week before getting hurt
        self.assertTrue(any("fell ill or was injured this week" in n for n in self.club["news"]))
        length = a["injured"]
        self.assertIn(length, tr.INJURY_WEEKS)
        self.assertEqual(a["health"]["injury"]["weeks_left"], length)
        self.assertTrue(any(f"out for {length} week(s)" in n for n in self.club["news"]))
        view = self.view(a)
        self.assertEqual(view["unavailable_weeks"], length)
        self.assertEqual(view["injury"], a["injury"])
        self.assertEqual(view["injury"], a["health"]["injury"]["site"])
        # Out for the next `length` weeks: the count drops by one each week, then the return ramp starts.
        for left in range(length - 1, -1, -1):
            self.world.step({})
            self.assertTrue(a["out"])
            self.assertIsNone(a["hurt"])
            self.assertEqual(a["injured"], left)
            self.assertEqual(self.view(a)["unavailable_weeks"], left)
        self.assertTrue(health.available(a["health"]))
        self.assertEqual(a["health"]["ramp"], health.return_plan({"length": length}))

    def test_illness_event_from_health_week(self):
        # The old in-week illness roll is gone: health.health_week draws illness, which starts next week.
        a = self.men[2]
        self.world.turn = 31
        with mock.patch.object(health, "weekly_injury_hazard", lambda *args, **kw: 0.0), \
                mock.patch.object(health, "illness_chance", lambda *args, **kw: 1.0):
            self.world.step({"claude": {"plans": self.plan_for([a]), "entries": {"M_K1_500": [[a["id"]]]}}})
        self.assertEqual(a["hurt"], "ill")
        self.assertGreater(a["load_log"]["weekly_trimp"], 0)
        self.assertNotIn(a["id"], raced_ids(self.world.results[-1]))
        self.assertIn(a["injured"], (1, 2))
        self.assertEqual((a["injury"], a["ill"], a["health"]["ill"]), ("illness", a["injured"], a["injured"]))
        self.assertTrue(any(f"{a['name']} is ill and will miss {a['injured']} week(s)" in n for n in self.club["news"]))
        self.assertEqual(self.view(a)["injury"], "illness")
        self.world.step({})
        self.assertEqual(a["load_log"]["weekly_trimp"], 0)

    def test_illness_rate_follows_health_model(self):
        # Without mocks, illness happens at a modest rate over a season and every event is announced.
        world = run.new_world(41, 1)
        ill = 0
        while not world.finished:
            world.step({})
            for c in world.clubs.values():
                for a in c["athletes"]:
                    if a["hurt"] == "ill":
                        ill += 1
                        self.assertTrue(any(n.startswith(f"{a['name']} is ill") for n in c["news"]))
        athlete_weeks = TURNS_PER_SEASON * sum(len(c["athletes"]) for c in world.clubs.values())
        self.assertGreater(ill, 0)
        self.assertLess(ill / athlete_weeks, 0.1)

    def test_ill_this_week_cannot_race(self):
        self.world.step({})
        clear_injuries(self.world)
        a = self.men[2]
        a["hurt"] = "ill"
        valid = self.world._entries(self.club, self.world._sanitise({"entries": {"M_K1_200": [[a["id"]]]}}))
        self.assertEqual(valid, {})
        self.assertTrue(any("fell ill or was injured this week" in n for n in self.club["news"]))


class RaceModelTests(unittest.TestCase):
    """Races are timed by physiology.race_time from race-day capacities (World.race_caps)."""

    def race(self, prepare=lambda world, a: None, event="M_K1_500", weather="flat calm"):
        world = run.new_world(13, 1)
        world.turn = 27
        a = next(x for x in world.clubs["claude"]["athletes"] if x["gender"] == event[0] and x["age"] >= 20)
        prepare(world, a)
        boat = {"cid": "claude", "number": 0, "crew": [a], "cohesion": 0}
        world._round(event, weather, "final", [boat])
        return boat["time"]

    def test_time_comes_from_the_race_model(self):
        world = run.new_world(13, 1)
        world.turn = 27
        a = next(x for x in world.clubs["claude"]["athletes"] if x["gender"] == "M" and x["age"] >= 20)
        model = ph.race_time([world.race_caps(a)], "K1", 500, "M", cohesion=0, condition="flat calm")
        got = self.race()
        self.assertAlmostEqual(got / model, 1.0, delta=4 * engine.BOAT_TIME_SD)

    def test_stronger_athlete_is_faster(self):
        def stronger(world, a):
            for c in ("cp", "wprime", "fmax"):
                a[c] *= 1.1
        self.assertLess(self.race(stronger), self.race())

    def test_taper_helps_and_fatigue_hurts(self):
        def taper(world, a):
            a["ctl"], a["atl"] = 100.0, 60.0
        def steady(world, a):
            a["ctl"], a["atl"] = 100.0, 100.0
        def tired(world, a):
            a["ctl"], a["atl"] = 100.0, 160.0
        self.assertLess(self.race(taper), self.race(steady))
        self.assertLess(self.race(steady), self.race(tired))
        self.assertGreater(ad.performance_multiplier(100, 60), ad.performance_multiplier(100, 100))

    def test_headwind_is_slower_than_flat_calm(self):
        self.assertLess(self.race(), self.race(weather="headwind"))

    def test_boats_facility_is_capped_at_half_a_percent(self):
        self.assertLessEqual(engine.BOATS_FACILITY * (MAX_LEVEL - 1), 0.005 + 1e-12)

        def level(n):
            def f(world, a):
                world.clubs["claude"]["facilities"]["boats"] = n
            return f
        base = self.race(level(1))
        best = self.race(level(MAX_LEVEL))
        self.assertLess(best, base)
        self.assertAlmostEqual(base / best, 1 + engine.BOATS_FACILITY * (MAX_LEVEL - 1), delta=0.0002)
        self.assertGreaterEqual(best / base, 1 / 1.005 - 0.0002)

    def test_racing_adds_load(self):
        world = run.new_world(13, 1)
        a = world.clubs["claude"]["athletes"][5]
        ctl, atl = a["ctl"], a["atl"]
        world._round(f"{a['gender']}_K1_200", "flat calm", "final", [{"cid": "claude", "number": 0, "crew": [a],
                                                                       "cohesion": 0}])
        self.assertGreater(a["atl"] - atl, a["ctl"] - ctl)
        self.assertGreater(a["ctl"], ctl)
        self.assertEqual(a["race_trimp"], engine.RACE_TRIMP["K1_200"])

    def test_boats_table(self):
        for b, (size, (men, women)) in BOATS.items():
            self.assertEqual(size, int(b[1]))
            self.assertLess(men, women)
            self.assertEqual(EVENTS[f"M_{b}"], (size, (men, women)))
        self.assertEqual(set(CONDITIONS), set(ph.CONDITION_DRAG))


class AdaptationInEngineTests(unittest.TestCase):
    """Capacities move weekly with the training dose (World._adapt -> adaptation.adapt_week)."""

    def test_more_dose_more_gain(self):
        world = run.new_world(23, 1)
        club = world.clubs["claude"]
        lib = {"aer": tr.clean_workout(workout("water", 10, 5, (1, 60, 0, 2))),
               "spr": tr.clean_workout(workout("water", 15, 10, (10, 0.25, 2, 6))),
               "gym": tr.clean_workout(workout("gym", 10, 5, (5, 6, 3, 3))),
               "dr": tr.clean_workout(workout("drills", 10, 5, (6, 5, 1, 1)))}
        hard = {"week": [["aer", "gym"], ["aer", "dr"], ["aer", "spr"], ["dr", "gym"], ["aer"], ["aer", "spr"],
                         ["aer", "dr"]], "load": 1.0}
        for a in club["athletes"][:6]:
            after = {}
            for name, load in (("none", 0.0), ("light", 0.3), ("full", 1.0)):
                b = copy.deepcopy(a)
                wk = tr.simulate_week({**hard, "load": load} if load else REST_PLAN, lib, b["gender"],
                                      b["ctl"], b["ctl"], b["weeks"])
                world._adapt(b, wk, club["facilities"], tr.tolerance(b["age"], 1, b["gender"]))
                after[name] = b
            for c in CAPACITIES:
                with self.subTest(athlete=a["id"], capacity=c):
                    self.assertLess(after["none"][c], a[c])                  # no work: it fades
                    self.assertLessEqual(after["none"][c], after["light"][c])
                    self.assertLessEqual(after["light"][c], after["full"][c])
                    self.assertLess(after["none"][c], after["full"][c])

    def test_gym_facility_and_national_camp_raise_the_dose(self):
        world = run.new_world(23, 1)
        club = world.clubs["claude"]
        a = club["athletes"][3]
        wk = tr.simulate_week({"week": [["gym"]] * 4 + [[]] * 3, "load": 1.0}, club["library"], a["gender"],
                              a["ctl"], a["ctl"], a["weeks"])
        tol = tr.tolerance(a["age"], 1, a["gender"])
        got = {}
        for label, gym, national in (("base", 1, None), ("gym5", 5, None), ("camp", 1, "senior")):
            b = copy.deepcopy(a)
            b["national"] = national
            world._adapt(b, wk, {**club["facilities"], "gym": gym}, tol)
            got[label] = b
        self.assertGreater(got["gym5"]["fmax"], got["base"]["fmax"])
        self.assertGreater(got["camp"]["fmax"], got["base"]["fmax"])
        self.assertEqual(got["gym5"]["cp"], got["base"]["cp"])        # the gym does not help aerobic power

    def test_technique_scale(self):
        a = {"eff": engine.TECH_RANGE[0]}
        self.assertEqual(engine.World.technique(a), 0)
        a["eff"] = engine.TECH_RANGE[0] + engine.TECH_RANGE[1]
        self.assertAlmostEqual(engine.World.technique(a), 100)
        a["eff"] = 2.0
        self.assertEqual(engine.World.technique(a), 100)
        world = run.new_world(5, 1)
        for a in world.clubs["claude"]["athletes"]:
            self.assertTrue(0 <= world.technique(a) <= 100)


class MeasurementTests(unittest.TestCase):
    def test_weekly_records_and_ordered_tests(self):
        world = run.new_world(19, 1)
        club = world.clubs["claude"]
        clear_injuries(world)
        a, b = club["athletes"][4], club["athletes"][14]
        world.step({"claude": {"tests": {a["id"]: "tt1000", b["id"]: "strength"}}})
        for x, kind in ((a, "tt1000"), (b, "strength")):
            self.assertEqual(len(x["measured"]), 1)
            self.assertEqual([t["test"] for t in x["measured"][0]["tests"]], [kind])
        latest = {v["id"]: v["latest"] for v in world.observation("claude")["your_club"]["athletes"]}
        self.assertEqual(latest[a["id"]]["tt1000"][1], 1)
        self.assertEqual(latest[b["id"]]["bench_pull_kg"][1], 1)
        for _ in range(engine.MEASURE_KEEP + 3):
            world.step({})
        for x in club["athletes"]:
            self.assertEqual(len(x["measured"]), engine.MEASURE_KEEP)
            self.assertEqual([r["wk"] for r in x["measured"]], list(range(5, 5 + engine.MEASURE_KEEP)))
        for view in world.observation("claude")["your_club"]["athletes"]:
            self.assertEqual(len(view["log"]), engine.LOG_WEEKS)
            self.assertTrue(all(isinstance(r, str) for r in view["log"]))
            self.assertIsInstance(view["older"], str)
            self.assertIsInstance(view["measured_load"], str)

    def test_tests_are_sanitised(self):
        clean = engine.World._sanitise({"tests": {"A1": "tt1000", "A2": "marathon", "A3": 5, 7: "tt200",
                                                  "A4": ["tt200"], "A5": None}})
        self.assertEqual(clean["tests"], {"A1": "tt1000", "7": "tt200"})
        for junk in (None, [], "tt200", 5, {"tests": 1}):
            self.assertEqual(engine.World._sanitise({"tests": junk})["tests"], {})
        many = engine.World._sanitise({"tests": {f"A{i}": "tt200" for i in range(10_000)}})["tests"]
        self.assertLessEqual(len(many), 200)

    def test_unavailable_athlete_is_not_tested(self):
        world = run.new_world(19, 1)
        a = world.clubs["claude"]["athletes"][2]
        set_out(a, 2, "illness")
        world.step({"claude": {"tests": {a["id"]: "tt200", "nobody": "tt200"}}})
        self.assertEqual(a["measured"][-1]["tests"], [])


class ClubLimitTests(unittest.TestCase):
    def test_one_upgrade_per_week(self):
        world = run.new_world(3, 1)
        club = world.clubs["claude"]
        club["money"] = 10 ** 6
        world.step({"claude": {"upgrades": ["gym", "boats", "physio", "rocket"]}})
        self.assertEqual(club["facilities"], {f: 2 if f == "gym" else 1 for f in FACILITIES})
        self.assertEqual(sum("refused" in n for n in club["news"]), 2)
        self.assertTrue(any("Unknown facility" in n for n in club["news"]))
        world.step({"claude": {"upgrades": ["boats"]}})
        self.assertEqual(club["facilities"]["boats"], 2)
        club["facilities"]["gym"] = 5
        world.step({"claude": {"upgrades": ["gym"]}})
        self.assertEqual(club["facilities"]["gym"], 5)

    def test_upgrade_needs_money(self):
        world = run.new_world(3, 1)
        club = world.clubs["claude"]
        club["money"] = upgrade_cost(1) - 1
        world.step({"claude": {"upgrades": ["gym"]}})
        self.assertEqual(club["facilities"]["gym"], 1)

    def test_news_is_capped(self):
        world = run.new_world(3, 1)
        world.turn = 31
        club = world.clubs["claude"]
        decision = {"workouts": {f"bad{i}": {"mode": "x"} for i in range(40)},
                    "plans": {a["id"]: {"week": ["nope"] * 7} for a in club["athletes"]},
                    "entries": {e: [["nobody"], ["nobody"]] for e in EVENTS},
                    "upgrades": [f"rocket{i}" for i in range(10)]}
        world.step({"claude": decision})
        self.assertEqual(len(club["news"]), MAX_NEWS)
        self.assertLessEqual(len(world.observation("claude")["your_club"]["news"]), MAX_NEWS)


class CoachTests(unittest.TestCase):
    def test_reply_parsing(self):
        reply = 'Sure {not json} ```json\n{"plans": {}, "reasoning": "ok"}\n``` done'
        self.assertEqual(coaches.extract_json(reply)["reasoning"], "ok")
        self.assertEqual(coaches.extract_json('x {"workouts": {}} y'), {"workouts": {}})
        with self.assertRaises(ValueError):
            coaches.extract_json("no idea")

    def test_reply_with_only_one_key(self):
        self.assertEqual(coaches.extract_json('{"entries": {"M_K1_200": [["A1"]]}}'),
                         {"entries": {"M_K1_200": [["A1"]]}})
        self.assertEqual(coaches.extract_json('{"upgrades": ["gym"]}'), {"upgrades": ["gym"]})
        self.assertEqual(coaches.extract_json('{"reasoning": "rest week"}'), {"reasoning": "rest week"})

    def test_non_finite_numbers_become_null(self):
        got = coaches.extract_json('{"plans": {"A1": {"load": NaN, "x": Infinity, "y": 1e999}}}')
        self.assertEqual(got["plans"]["A1"], {"load": None, "x": None, "y": None})

    def test_reply_length_cap(self):
        late = " " * coaches.MAX_REPLY + '{"reasoning": "too late"}'
        with self.assertRaises(ValueError):
            coaches.extract_json(late)
        early = '{"reasoning": "fine"}' + "x" * (coaches.MAX_REPLY * 3)
        self.assertEqual(coaches.extract_json(early), {"reasoning": "fine"})

    def test_obsolete_training_reply_is_not_a_decision(self):
        with self.assertRaises(ValueError):
            coaches.extract_json('{"training": {}}')

    def test_prompt_does_not_ask_for_obsolete_training_key(self):
        self.assertNotIn('"training":', coaches.RULES)

    def test_rules_text(self):
        self.assertIn("MORALE", coaches.RULES)
        self.assertIn(f"{int(FORECAST_ACCURACY * 100)}%", coaches.RULES)
        self.assertIn("WEEK", coaches.RULES)
        self.assertIn(str(TURNS_PER_SEASON), coaches.RULES)
        self.assertIn(f"{tr.LOAD_RANGE[0]}-{tr.LOAD_RANGE[1]}", coaches.RULES)

    @staticmethod
    def longest_prompt(seed):
        """(characters, week, club) of the longest prompt over a demo season with a full notebook."""
        world = run.new_world(seed, 1)
        record = {"seed": seed, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        longest = (0, 0, "")
        while not world.finished:
            for cid in run.AI_CLUBS:
                size = len(coaches.build_prompt(world.observation(cid), "n" * coaches.NOTEBOOK_LIMIT))
                longest = max(longest, (size, world.turn, cid))
            run.play_turn(world, record, True, {})
        return longest

    def test_prompt_stays_short(self):
        self.assertEqual(coaches.NOTEBOOK_LIMIT, 1000)
        size, week_, cid = self.longest_prompt(11)
        self.assertLess(size, coaches.PROMPT_BUDGET, f"seed 11: prompt of {size} characters in week {week_} ({cid})")

    def test_prompt_stays_short_on_other_seeds(self):
        sizes = {seed: self.longest_prompt(seed) for seed in (1, 5, 7)}
        worst = max(sizes, key=lambda s: sizes[s])
        self.assertLess(sizes[worst][0], coaches.PROMPT_BUDGET,
                        "; ".join(f"seed {s}: {n} characters in week {w} ({c})" for s, (n, w, c) in sizes.items()))

    def test_compact_prompt_format(self):
        world = run.new_world(11, 1)
        world.turn = 27
        world.step({})
        obs = world.observation("claude")
        compacted = coaches.compact(json.loads(json.dumps(obs)))
        table = compacted["your_club"]["athletes"]
        self.assertNotIn("height_cm", table["columns"])
        for row in table["rows"]:
            self.assertTrue(any(v is not None for v in row))
        for col in table["columns"]:
            values = [r[table["columns"].index(col)] for r in table["rows"]]
            self.assertTrue(any(v is not None for v in values), col)      # all-null columns are dropped
        plans = compacted["your_club"]["current_plans"]
        self.assertIsInstance(plans, dict)
        listed = [i for group in plans.values() for i in group]
        self.assertEqual(sorted(listed), sorted(a["id"] for a in obs["your_club"]["athletes"]))
        log = table["columns"].index("log")
        self.assertTrue(all(isinstance(r[log], str) for r in table["rows"]))
        last = compacted["last_meet"]
        ids = {a["id"] for a in obs["your_club"]["athletes"]}
        for lanes in last["finals_top_3"].values():
            self.assertTrue(all(re.fullmatch(r"\S+ (\d+(\.\d+)?|capsized|disqualified .+)", x) for x in lanes), lanes)
        for boat in last["your_boats"]:
            self.assertLessEqual(set(boat[3]), ids)
        self.assertEqual(coaches.LAST_MEET_WEEKS, 1)
        world.step({})
        later = coaches.compact(world.observation("claude"))["last_meet"]
        self.assertNotIn("finals_top_3", later)
        self.assertIn("note", later)

    def test_calendar_stays_aligned_over_many_seasons(self):
        for season in range(1, 12):
            monday = engine.week_info(season, 1)[0]
            self.assertEqual((monday.month, monday.weekday()), (10, 0))
            self.assertLessEqual(monday.day, 7)
            self.assertEqual(engine.week_info(season, 27)[2], "spring")
            self.assertEqual(engine.week_info(season, 31)[2], "summer")

    def test_codex_tool_use_is_rejected(self):
        coaches.audit_codex('{"type":"item.completed","item":{"type":"agent_message"}}\nnoise')
        with self.assertRaises(RuntimeError):
            coaches.audit_codex('{"type":"item.completed","item":{"type":"command_execution"}}')


class RunTests(unittest.TestCase):
    def setUp(self):
        self.world = run.new_world(7, 1)
        self.record = {"seed": 7, "seasons": 1, "demo": False, "notebooks": {"claude": "", "codex": ""},
                       "log": []}
        self.models = {"claude": None, "codex": None}
        self.calls = []
        self.lock = threading.Lock()

    def fake(self, answers):
        def ai_decide(kind, obs, notebook, model=None):
            with self.lock:
                self.calls.append(kind)
            return answers.get(kind, ({"reasoning": kind}, None))
        return mock.patch.object(coaches, "ai_decide", ai_decide)

    def test_failed_seat_is_asked_again_and_the_other_answer_kept(self):
        first = {"reasoning": "claude first", "notebook": "claude note"}
        with self.fake({"claude": (first, None), "codex": (None, "RuntimeError: boom")}):
            entry = run.play_turn(self.world, self.record, False, self.models)
        self.assertEqual(sorted(self.calls), sorted(run.AI_CLUBS))
        self.assertEqual(set(entry["errors"]), {"codex"})
        self.assertNotIn("decisions", entry)
        self.assertEqual((self.world.season, self.world.turn), (1, 1))
        self.assertEqual(self.world.history, [])
        self.assertEqual(self.record["pending"], {"season": 1, "turn": 1,
                                                  "decisions": {"claude": first, "gemini": {"reasoning": "gemini"}}})
        self.assertEqual(self.record["notebooks"]["claude"], "")
        # Saved and resumed: only the failed seat is asked, and the kept answer is used.
        self.record = json.loads(json.dumps(self.record))
        self.calls.clear()
        with self.fake({"claude": ({"reasoning": "a second try"}, None),
                        "codex": ({"reasoning": "codex"}, None)}):
            entry = run.play_turn(self.world, self.record, False, self.models)
        self.assertEqual(self.calls, ["codex"])
        self.assertEqual(entry["errors"], {})
        self.assertEqual(entry["decisions"]["claude"], first)
        self.assertEqual(entry["decisions"]["codex"], {"reasoning": "codex"})
        self.assertEqual(self.world.turn, 2)
        self.assertFalse(self.record.get("pending"))
        self.assertEqual(self.record["notebooks"]["claude"], "claude note")

    def test_both_seats_failing_keeps_nothing(self):
        with self.fake({"claude": (None, "x"), "codex": (None, "y"), "gemini": (None, "z")}):
            entry = run.play_turn(self.world, self.record, False, self.models)
        self.assertEqual(set(entry["errors"]), set(run.AI_CLUBS))
        self.assertEqual(self.record["pending"]["decisions"], {})
        self.assertEqual(self.world.turn, 1)

    def test_stale_pending_answer_is_dropped(self):
        self.record["pending"] = {"season": 1, "turn": 5, "decisions": {"claude": {"reasoning": "old"}}}
        with self.fake({"claude": ({"reasoning": "new"}, None), "codex": ({"reasoning": "c"}, None)}):
            entry = run.play_turn(self.world, self.record, False, self.models)
        self.assertEqual(sorted(self.calls), sorted(run.AI_CLUBS))
        self.assertEqual(entry["decisions"]["claude"], {"reasoning": "new"})

    def test_neutral_ai_club_names(self):
        names = list(run.AI_CLUBS.values())
        bot_names = [p["name"] for p in run.RIVALS.values()]
        self.assertEqual(len(set(names + bot_names)), len(names + bot_names))
        for name in names:
            self.assertIsNone(re.search(r"claude|codex|gemini|google|anthropic|openai|gpt|\bai\b|robot|bot\b", name, re.I), name)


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

    def test_gym_zone_strength_stimulus(self):
        got = []
        for zone in (1, 2, 3, 4):
            w = tr.clean_workout(workout("gym", 10, 5, (5, 6, 3, zone)))
            s = tr.stimulus(w)
            self.assertAlmostEqual(s["strength"], 30 * tr.GYM_ZONE[zone])
            self.assertEqual((s["endurance"], s["technique"], s["sprint"]), (0, 0, 0))
            got.append(s["strength"])
        self.assertEqual(got, sorted(got))
        self.assertEqual(tr.clean_workout(workout("gym", 0, 0, (1, 5, 0, 5)))["sets"][0]["zone"], 4)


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
                    if not (value == 1e308 and field in ("reps", "work_min")):
                        self.assertIsNotNone(out)
                    self.assert_safe(out)

    def test_nan_in_all_fields(self):
        nan = float("nan")
        self.assert_safe(tr.clean_workout(workout("water", nan, nan, (nan, nan, nan, nan))))

    def test_integer_too_large_for_float(self):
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
                                                {"week": ["a"] * 8}, {"week": {}}, {"load": 1.0}]:
            with self.subTest(bad=bad):
                plan, problems = tr.clean_plan(bad, self.LIB)
                self.assertIsNone(plan)
                self.assertTrue(problems)

    def test_hostile_days_become_rest(self):
        week_ = [None, 5, float("nan"), ["a"], {"a": 1}, True, "rest"]
        plan, problems = tr.clean_plan({"week": week_}, self.LIB)
        self.assertEqual(plan, {"week": [[]] * 7, "load": 1.0})
        self.assertEqual(problems, [])

    def test_sessions_per_day_and_unknown_names(self):
        long_name = "z" * 10000
        plan, problems = tr.clean_plan({"week": ["a+b+c", " a + rest ", "nope+a", long_name, "", "+++", "rest+rest"]},
                                       self.LIB)
        self.assertEqual(plan["week"], [["a", "b"][:tr.SESSIONS_PER_DAY], ["a"], ["a"], [], [], [], []])
        self.assertEqual(len(problems), 2)
        self.assertTrue(all(len(p) < 100 for p in problems))

    def test_hostile_load(self):
        low, high = tr.LOAD_RANGE
        for raw in CleanWorkoutTests.HOSTILE + [[float("nan")] * 4, [[], {}, None, "2"], [True] * 4,
                                                [1e308, -1e308], [1] * 100, [0.5], 10 ** 400, [10 ** 400]]:
            with self.subTest(raw=raw):
                plan, _ = tr.clean_plan({"week": ["a"] * 7, "load": raw}, self.LIB)
                self.assertTrue(isinstance(plan["load"], (int, float)) and not isinstance(plan["load"], bool))
                self.assertTrue(math.isfinite(plan["load"]) and low <= plan["load"] <= high, plan)
                json.dumps(plan, allow_nan=False)

    def test_load_is_one_clamped_number(self):
        low, high = tr.LOAD_RANGE
        self.assertEqual(tr.LOAD_RANGE, (0.3, 1.4))
        cases = {0.8: 0.8, 1e308: high, -5: low, 0.333: 0.33, "1.2": 1.0, None: 1.0, float("nan"): 1.0}
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(tr.clean_plan({"week": ["a"] * 7, "load": raw}, self.LIB)[0]["load"], expected)
        self.assertEqual(tr.clean_plan({"week": ["a"] * 7}, self.LIB)[0]["load"], 1.0)

    def test_load_list_uses_first_value(self):
        for raw, expected in (([0.6, 1.4, 1.4, 1.4], 0.6), ([9], 1.4), ([], 1.0), (["x", 0.5], 1.0)):
            with self.subTest(raw=raw):
                self.assertEqual(tr.clean_plan({"week": ["a"] * 7, "load": raw}, self.LIB)[0]["load"], expected)


class LibraryAndPlanTests(unittest.TestCase):
    def setUp(self):
        self.world = run.new_world(17, 1)
        self.club = self.world.clubs["claude"]

    def step(self, decision=None):
        for a in self.club["athletes"]:
            a["injured"] = 0
        self.world.step({"claude": decision or {}})

    def expected_week(self, athlete, names_by_day, load):
        return round(sum(tr.trimp(self.club["library"][n], athlete["gender"]) for day in names_by_day
                         for n in day) * load)

    def test_workouts_persist_and_plans_repeat_with_their_load(self):
        man = next(a for a in self.club["athletes"] if a["gender"] == "M")
        woman = next(a for a in self.club["athletes"] if a["gender"] == "W")
        plan = {"week": ["mine", "rest", "mine+mine", "rest", "mine", "rest", "rest"], "load": 0.7}
        days = [["mine"], ["mine", "mine"], ["mine"]]
        self.step({"workouts": {"mine": LONG}, "plans": {man["id"]: plan, woman["id"]: plan}})
        for turn in range(4):
            with self.subTest(turn=turn):
                self.assertEqual(self.club["library"]["mine"], tr.clean_workout(LONG))
                view = self.world.observation("claude")["your_club"]
                self.assertIn("mine", view["workout_library"])
                for a in (man, woman):
                    self.assertEqual(view["current_plans"][a["id"]], plan)
                    if a["load_log"]["sessions_missed"] == 0:
                        self.assertEqual(a["load_log"]["weekly_trimp"], self.expected_week(a, days, 0.7))
                        self.assertEqual(a["load_log"]["minutes"], round(4 * tr.duration(self.club["library"]["mine"]) * 0.7))
                self.step()

    def test_redefining_a_workout_changes_repeated_plans(self):
        a = self.club["athletes"][0]
        self.step({"workouts": {"mine": LONG}, "plans": {a["id"]: {"week": ["mine"] + ["rest"] * 6}}})
        first = a["load_log"]["weekly_trimp"]
        self.step({"workouts": {"mine": workout("water", 0, 0, (1, 20, 0, 1))}})
        self.assertLess(a["load_log"]["weekly_trimp"], first)

    def test_invalid_updates_keep_the_old_workout_and_plan(self):
        a = self.club["athletes"][0]
        plan = {"week": ["mine"] + ["rest"] * 6, "load": 1.0}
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
            self.assertIn("keep", self.club["library"])
            self.assertLessEqual(len(self.club["library"]), tr.MAX_WORKOUTS)

    def test_full_replacement_library_does_not_orphan_saved_plans(self):
        a = self.club["athletes"][0]
        old = [f"old{i}" for i in range(tr.MAX_WORKOUTS)]
        week_ = ["+".join(old[i:i + 2]) or "rest" for i in range(0, 14, 2)]
        self.step({"workouts": {n: LONG for n in old}, "plans": {a["id"]: {"week": week_}}})
        self.step({"workouts": {f"new{i}": LONG for i in range(tr.MAX_WORKOUTS)}})
        self.step()
        used = {n for day in self.club["plans"][a["id"]]["week"] for n in day}
        self.assertLessEqual(used, set(self.club["library"]))

    def test_full_replacement_library_keeps_default_programme_training(self):
        self.step({"workouts": {f"new{i}": LONG for i in range(tr.MAX_WORKOUTS)}})
        for a in self.club["athletes"]:
            if a["load_log"]["sessions_missed"] == 0:
                self.assertGreater(a["load_log"]["weekly_trimp"], 0, a["id"])
        self.assertGreater(sum(a["load_log"]["weekly_trimp"] > 0 for a in self.club["athletes"]), 15)


class LoadModelTests(unittest.TestCase):
    def test_weekly_trimp_scales_with_load(self):
        w = tr.clean_workout(LONG)
        for load in (0.3, 0.75, 1.0, 1.4):
            plan = {"week": [["long", "long"], [], ["long"], [], [], [], []], "load": load}
            for gender in ("M", "W"):
                out = week(plan, gender=gender)
                self.assertAlmostEqual(out["weekly_trimp"], 3 * load * tr.trimp(w, gender))
                self.assertAlmostEqual(out["minutes"], 3 * load * tr.duration(w))
                self.assertAlmostEqual(out["mean_daily"], out["weekly_trimp"] / 7)
                self.assertEqual(len(out["days"]), 7)

    def test_ctl_and_atl_follow_daily_load(self):
        w = tr.clean_workout(LONG)
        out = week(HEAVY_PLAN, 40, 60, atl_days=5.5)
        ctl, atl = 40.0, 60.0
        for d in range(7):
            load = tr.trimp(w, "M") if d < 6 else 0.0
            ctl += (load - ctl) * (1 - math.exp(-1 / tr.CTL_DAYS))
            atl += (load - atl) * (1 - math.exp(-1 / 5.5))
        self.assertAlmostEqual(out["ctl"], ctl)
        self.assertAlmostEqual(out["atl"], atl)

    def test_shorter_fatigue_average_recovers_faster(self):
        slow = week(REST_PLAN, 80, 80)
        fast = week(REST_PLAN, 80, 80, atl_days=tr.ATL_DAYS - 1)
        self.assertLess(fast["atl"], slow["atl"])
        self.assertAlmostEqual(fast["ctl"], slow["ctl"])

    def test_missed_sessions_add_no_load(self):
        w = tr.clean_workout(LONG)
        plan = {"week": [["long", "long"], [], ["long"], [], [], [], []], "load": 1.0}
        done = [[True, False], [], [False], [], [], [], []]
        out = week(plan, done=done)
        self.assertAlmostEqual(out["weekly_trimp"], tr.trimp(w, "M"))
        self.assertAlmostEqual(out["minutes"], tr.duration(w))
        self.assertEqual([s["done"] for s in out["sessions"]], [True, False, False])
        nothing = week(plan, done=[[False] * len(d) for d in plan["week"]])
        self.assertEqual(nothing["weekly_trimp"], 0)
        self.assertTrue(all(v == 0 for v in nothing["stimulus"].values()))
        self.assertEqual(nothing["minutes"], 0)

    def test_atl_reacts_faster_than_ctl_to_more_load(self):
        out = week(HEAVY_PLAN, 40, 40)
        self.assertGreater(out["ctl"], 40)
        self.assertGreater(out["atl"] - 40, out["ctl"] - 40)

    def test_atl_reacts_faster_than_ctl_to_rest(self):
        out = week(REST_PLAN, 60, 60)
        self.assertLess(out["ctl"], 60)
        self.assertGreater(60 - out["atl"], 60 - out["ctl"])

    def test_taper_gives_positive_form(self):
        ctl = atl = 40.0
        history = []
        for _ in range(8):
            out = week(HEAVY_PLAN, ctl, atl, history)
            ctl, atl, history = out["ctl"], out["atl"], out["history"]
        taper = week({"week": HEAVY_PLAN["week"], "load": 0.3}, ctl, atl, history)
        self.assertGreater(taper["ctl"] - taper["atl"], 0)
        self.assertGreater(taper["ctl"] - taper["atl"], ctl - atl)
        tol = 100
        self.assertLess(tr.fatigue_index(taper["ctl"], taper["atl"], tol), tr.fatigue_index(ctl, atl, tol))

    def test_rest_gives_no_load_or_stimulus(self):
        out = week(REST_PLAN)
        self.assertEqual(out["weekly_trimp"], 0)
        self.assertTrue(all(v == 0 for v in out["stimulus"].values()))
        self.assertEqual(out["monotony"], 0)

    def test_monotony(self):
        same = {"week": [["long"]] * 7, "load": 1.0}
        self.assertEqual(week(same)["monotony"], 6.0)
        varied = week(HEAVY_PLAN)["monotony"]
        self.assertTrue(0 < varied < 6.0)

    def test_ratio_uses_previous_three_weeks(self):
        out = week(HEAVY_PLAN, history=[5000, 400, 400, 1000])
        self.assertAlmostEqual(out["ratio"], out["weekly_trimp"] / 600)
        self.assertEqual(out["history"], [400, 1000, out["weekly_trimp"]])

    def test_ratio_baseline_floor(self):
        out = week(HEAVY_PLAN, history=[10, 10, 10])
        self.assertAlmostEqual(out["ratio"], out["weekly_trimp"] / tr.BASELINE_FLOOR)
        rest = week(REST_PLAN, history=[0, 0, 0])
        self.assertEqual(rest["ratio"], 0)
        first = week(HEAVY_PLAN, history=[])
        self.assertAlmostEqual(first["ratio"], 1.0)
        small = week({"week": [["long"]] + [[]] * 6, "load": 0.3}, history=[])
        self.assertAlmostEqual(small["ratio"], small["weekly_trimp"] / tr.BASELINE_FLOOR)

    def test_load_spike_shows_in_ratio(self):
        history = week(HEAVY_PLAN)["history"] * 3
        steady = week(HEAVY_PLAN, history=history)
        spike = week(HEAVY_PLAN, history=[w * 0.3 for w in history])
        self.assertAlmostEqual(steady["ratio"], 1.0)
        self.assertGreater(spike["ratio"], steady["ratio"])

    def test_counts_sprint_and_gym_minutes(self):
        library = {"spr": tr.clean_workout(workout("water", 10, 5, (10, 0.5, 2, 6), (2, 4, 1, 4))),
                   "gym": tr.clean_workout(workout("gym", 10, 5, (5, 6, 3, 3)))}
        plan = {"week": [["spr", "gym"], ["spr"]] + [[]] * 5, "load": 0.5}
        out = week(plan, library=library)
        self.assertAlmostEqual(out["sprint_minutes"], 2 * 5 * 0.5)
        self.assertAlmostEqual(out["gym_minutes"], 30 * 0.5)

    def test_rest_weeks_cause_detraining(self):
        world = run.new_world(23, 1)
        club = world.clubs["claude"]
        before = {a["id"]: dict(a) for a in club["athletes"]}
        with mock.patch("engine.dr.weekly"):                # no surprise breakthrough this week
            world.step({"claude": {"plans": {a["id"]: REST_WEEK for a in club["athletes"]}}})
        for a in club["athletes"]:
            old = before[a["id"]]
            self.assertLess(a["ctl"], old["ctl"])
            self.assertLess(a["atl"], a["ctl"])
            for c in CAPACITIES:
                self.assertLess(a[c], old[c], (a["id"], c))
            # Aerobic power fades faster than technique (adaptation.py time constants).
            self.assertGreater(1 - a["cp"] / old["cp"], 1 - a["eff"] / old["eff"], a["id"])

    def test_tolerance(self):
        self.assertLess(tr.tolerance(16, 1), tr.tolerance(23, 1))
        self.assertLess(tr.tolerance(23, 1), tr.tolerance(23, 5))
        self.assertLess(tr.tolerance(35, 1), tr.tolerance(30, 1))
        self.assertEqual(tr.SEX_LOAD["M"], 1.0)
        self.assertAlmostEqual(tr.SEX_LOAD["W"], banister(1, 0.65, "W") / banister(1, 0.65, "M"))
        self.assertAlmostEqual(tr.SEX_LOAD["W"], 1.142, delta=0.01)
        for age in (16, 20, 28, 33):
            self.assertAlmostEqual(tr.tolerance(age, 2, "W"), tr.tolerance(age, 2, "M") * tr.SEX_LOAD["W"])
        self.assertEqual(tr.tolerance(20, 1), tr.tolerance(20, 1, "M"))

    def test_fatigue_index_is_bounded(self):
        self.assertEqual(tr.fatigue_index(0, 1e9, 100), 100)
        self.assertEqual(tr.fatigue_index(1e9, 0, 100), 0)


class InjuryTests(unittest.TestCase):
    BASE = {"minutes": 600, "ratio": 1.0, "mean_daily": 50, "sprint_minutes": 0, "gym_minutes": 0}

    def risk(self, gender="M", niggle=False, tol=100, fragility=1.0, physio=1, **changes):
        return tr.injury_risk({**self.BASE, **changes}, tol, fragility, physio, gender, niggle)

    def test_base_rate_per_training_hour(self):
        self.assertEqual(tr.INJURY_PER_1000H, {"M": 0.74, "W": 1.02})
        self.assertAlmostEqual(self.risk("M"), 0.74 / 1000 * 10)
        self.assertAlmostEqual(self.risk("W"), 1.02 / 1000 * 10)
        self.assertAlmostEqual(self.risk(minutes=1200), 2 * self.risk())
        self.assertEqual(self.risk(minutes=0, ratio=3.0, mean_daily=500), 0)

    def test_load_spikes_raise_risk(self):
        risks = [self.risk(ratio=r) for r in (1.0, 1.25, 1.4, 1.5, 2.0, 2.5)]
        self.assertAlmostEqual(risks[0], risks[1])
        self.assertTrue(all(a < b for a, b in zip(risks[1:], risks[2:])), risks)
        self.assertAlmostEqual(risks[3], risks[0] * (1 + 3 * 0.25))
        self.assertAlmostEqual(risks[4], risks[0] * (1 + 3 * (0.75 + 0.5)))

    def test_other_factors_and_bounds(self):
        normal = self.risk()
        for key, value in (("mean_daily", 200), ("sprint_minutes", 1000), ("gym_minutes", 3000)):
            self.assertGreater(self.risk(**{key: value}), normal, key)
        self.assertAlmostEqual(self.risk(niggle=True), 3 * normal)
        self.assertGreater(self.risk(fragility=1.5), normal)
        self.assertLess(self.risk(physio=5), normal)
        extreme = {"minutes": 1e9, "ratio": 1e9, "mean_daily": 1e9, "sprint_minutes": 1e9, "gym_minutes": 1e9}
        for gender in ("M", "W"):
            self.assertTrue(0 <= tr.injury_risk(extreme, 1, 1.5, 1, gender, True) <= 0.25)

    def test_injury_sites(self):
        rng = random.Random(3)
        for gender in ("M", "W"):
            draws = [tr.injury_site(rng, gender) for _ in range(20000)]
            self.assertLessEqual(set(draws), set(tr.INJURY_SITES[gender]) | set(tr.OTHER_SITES))
            for site, share in tr.INJURY_SITES[gender].items():
                self.assertAlmostEqual(draws.count(site) / len(draws) * 100, share, delta=1.5, msg=(gender, site))
            other = sum(draws.count(s) for s in tr.OTHER_SITES) / len(draws) * 100
            self.assertAlmostEqual(other, 100 - sum(tr.INJURY_SITES[gender].values()), delta=1.5)

    def test_injury_length(self):
        seen = set()
        for seed in range(500):
            plain = tr.injury_length(random.Random(seed), 1)
            better = tr.injury_length(random.Random(seed), 3)
            self.assertIn(plain, tr.INJURY_WEEKS)
            self.assertEqual(tr.injury_length(random.Random(seed), 2), plain)
            self.assertEqual(better, plain - 1 if plain > 1 else 1)
            seen.add(plain)
        self.assertEqual(seen, set(tr.INJURY_WEEKS))


class ObservationTests(unittest.TestCase):
    def walk(self, node):
        if isinstance(node, dict):
            for k, v in node.items():
                yield k, v
                yield from self.walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from self.walk(v)

    @staticmethod
    def numbers(node):
        """Every number inside a hidden value (dicts and lists of traits included)."""
        if isinstance(node, bool):
            return
        if isinstance(node, (int, float)):
            yield node
        elif isinstance(node, dict):
            for v in node.values():
                yield from ObservationTests.numbers(v)
        elif isinstance(node, (list, tuple)):
            for v in node:
                yield from ObservationTests.numbers(v)

    def secrets_of(self, a):
        """Text forms of an athlete's true hidden values that must never reach a coach: the exact float,
        and the float rounded to 4 decimals (too precise to match a measurement by chance)."""
        out = set()
        keys = ath.HIDDEN_KEYS + ("potential", "fragility", "ctl", "atl", "fatigue", "morale")
        for key in keys:
            for v in self.numbers(a[key]):
                if isinstance(v, float) and round(v, 4) != round(v, 3):     # not a round constant (floor, cap)
                    out.update((repr(v), repr(round(v, 4))))
        return out

    def test_no_hidden_values_leak_during_a_game(self):
        seed = 918273645
        world = run.new_world(seed, 2)
        record = {"seed": seed, "seasons": 2, "demo": True, "notebooks": {}, "log": []}
        forbidden = (set(mon.HIDDEN_KEYS) | {"seed"}) - set(mon.MEASUREMENT_NAMES) - VIEW_KEYS
        self.assertTrue({"cp", "fmax", "max_hr", "rest_hr", "trust", "potential", "fragility", "morale"} <= forbidden)
        number = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")
        checked = 0
        while not world.finished:
            secrets = {cid: set().union(*(self.secrets_of(a) for a in c["athletes"]))
                       for cid, c in world.clubs.items()}
            every = set().union(*secrets.values())
            for cid in world.clubs:
                obs = world.observation(cid)
                text = json.dumps(obs, allow_nan=False)
                for secret in ('potential":', "fragility", "seed", str(seed)):
                    self.assertNotIn(secret, text)
                # Workout names are the coach's own words (the bots call workouts "sprint" and "recovery").
                named = {**obs, "your_club": {**obs["your_club"],
                                              "workout_library": list(obs["your_club"]["workout_library"].values())}}
                keys = {k for k, _ in self.walk(named)}
                self.assertFalse(forbidden & keys, (world.season, world.turn, forbidden & keys))
                for view in obs["your_club"]["athletes"]:
                    self.assertEqual(set(view), VIEW_KEYS)
                leaked = every & set(number.findall(text))
                self.assertFalse(leaked, (world.season, world.turn, cid, sorted(leaked)[:5]))
                checked += 1
            run.play_turn(world, record, True, {})
        self.assertEqual(checked, 2 * TURNS_PER_SEASON * len(world.clubs))

    def test_prompt_does_not_leak_hidden_values(self):
        world = run.new_world(918273645, 1)
        prompt = coaches.build_prompt(world.observation("claude"), "")
        self.assertNotIn("fragility", prompt)
        self.assertNotIn("918273645", prompt)

    def test_observation_shape(self):
        world = run.new_world(4, 1)
        obs = world.observation("claude")
        self.assertEqual((obs["week"], obs["weeks_per_season"]), (1, TURNS_PER_SEASON))
        self.assertEqual(obs["week_starting"], "2026-10-05")
        first = min(MEETS)
        self.assertEqual(obs["next_meets"][0], {"week": first, "name": MEETS[first][0], "weeks_away": first - 1})
        world.turn = 27
        meet = world.observation("claude")["meet_this_week"]
        self.assertEqual(meet["selects_national_team_in"], list(MEETS[27][2]))
        self.assertEqual(meet["date"], week_info(1, 27)[1].isoformat())


class CustomDecisionReplayTests(unittest.TestCase):
    def test_replay_with_coach_written_programmes_is_exact(self):
        world = run.new_world(31, 2)
        record = {"seed": 31, "seasons": 2, "log": []}
        rng = random.Random(5)
        while not world.finished:
            decisions = {cid: run.bot_decide(world, world.observation(cid), cid) for cid in run.RIVALS}
            ai = {}
            for cid in run.AI_CLUBS:
                base = bots.decide(world.observation(cid), "balanced")
                name = f"own{rng.randint(1, 3)}"
                base["workouts"] = {**base["workouts"], name: workout("water", 10, 5, (rng.randint(1, 6), 5, 1, 3))}
                # Only some athletes get a new plan, so the others repeat their last one.
                base["plans"] = {a["id"]: {"week": [name, "rest"] * 3 + ["rest"],
                                           "load": rng.choice([rng.uniform(0.3, 1.4), [rng.uniform(0, 2)]])}
                                 for a in world.clubs[cid]["athletes"] if rng.random() < 0.3}
                ai[cid] = base
            record["log"].append(json.loads(json.dumps({"decisions": ai})))
            decisions.update(json.loads(json.dumps(ai)))
            world.step(decisions)
        again = run.replay(json.loads(json.dumps(record)))
        for attr in ("history", "results", "clubs", "national_teams", "champions"):
            self.assertEqual(getattr(world, attr), getattr(again, attr), attr)


class GarbageGameTests(unittest.TestCase):
    NAMES = ["a", "b", "c", " a ", "steady", "gym", "drills", "rest", "x+y", "", "q" * 80]
    JUNK = [None, True, 0, -3, 10 ** 9, 1.5, -1e308, 1e308, float("nan"), float("inf"), float("-inf"),
            "", "x", "rest", "a+b", [], [None], [[]], [{}], {}, {"a": {}}, {"": []}]

    def test_fixed_garbage(self):
        world = run.new_world(3, 1)
        junk = [None, [], "x", 7, {"workouts": [1], "plans": "no", "entries": "no", "upgrades": [None, "rocket"]},
                {"workouts": {"a": {"mode": [], "sets": {}}}, "plans": {"A1": {"week": [{}] * 7, "load": {}}},
                 "entries": {"M_K1_200": [[["A1"]], 5, "A1"], "W_K4_500": {}}, "upgrades": [[], {}],
                 "tests": {"A1": {}, "A2": "tt9999", "A3": ["tt200"]}},
                {"tests": [1]}, {"tests": "tt200"}]
        i = 0
        while not world.finished:
            world.step({cid: junk[i % len(junk)] for cid in world.clubs})
            i += 1
        self.assertEqual(i, TURNS_PER_SEASON)

    def test_random_garbage_over_two_seasons(self):
        rng = random.Random(99)
        world = run.new_world(4, 2)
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
            load = rng.choice([maybe(rng.uniform(-1, 3)), maybe([maybe(rng.uniform(-1, 3))
                                                                 for _ in range(rng.randint(0, 6))])])
            return maybe({"week": maybe([maybe("+".join(rng.choices(self.NAMES, k=rng.randint(1, 3))))
                                         for _ in range(rng.choice([7] * 9 + [6, 8]))]),
                          "load": load})

        def decision(club):
            ids = [a["id"] for a in club["athletes"]] + ["A0", "nobody"]
            return maybe({
                "workouts": maybe({rng.choice(self.NAMES): a_workout() for _ in range(rng.randint(0, 8))}),
                "plans": maybe({i: a_plan() for i in rng.sample(ids, rng.randint(0, len(ids)))}),
                "entries": maybe({e: maybe([maybe([maybe(rng.choice(ids)) for _ in range(rng.randint(1, 4))])
                                            for _ in range(rng.randint(0, 4))]) for e in EVENTS}),
                "upgrades": maybe([maybe(rng.choice(list(FACILITIES))) for _ in range(rng.randint(0, 4))]),
                "tests": maybe({rng.choice(ids): maybe(rng.choice(list(engine.TESTS) + ["x"]))
                                for _ in range(rng.randint(0, 6))}),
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
                self.assertLessEqual(len(club["news"]), MAX_NEWS)
                for plan in club["plans"].values():
                    self.assertTrue(tr.LOAD_RANGE[0] <= plan["load"] <= tr.LOAD_RANGE[1])
                for a in club["athletes"]:
                    for key in CAPACITIES + ("fatigue", "morale", "ctl", "atl"):
                        self.assertTrue(math.isfinite(a[key]), key)
                    for key in CAPACITIES:
                        self.assertGreater(a[key], 0, key)
                    for key in ("fatigue", "morale"):
                        self.assertTrue(0 <= a[key] <= 100, (key, a[key]))
                    self.assertTrue(0 <= world.technique(a) <= 100)
                    self.assertTrue(a["ctl"] >= 0 and a["atl"] >= 0)
                    self.assertGreaterEqual(a["injured"], 0)
                    h = a["health"]
                    self.assertEqual(a["injured"], h["injury"]["weeks_left"] if h["injury"] else h["ill"])
        self.assertEqual(turns, 2 * TURNS_PER_SEASON)
        self.assertGreater(accepted_plans, 0)


class ReportTests(unittest.TestCase):
    def test_squad_keys_exist(self):
        world = run.new_world(2, 1)
        a = world.clubs["claude"]["athletes"][0]
        self.assertLessEqual(set(viewer.SQUAD_KEYS), set(a))
        self.assertLessEqual({"cp", "wprime", "fmax", "eff", "mass_kg"}, set(viewer.SQUAD_KEYS))

    def test_bots_order_tests_from_measurements(self):
        world = run.new_world(2, 1)
        decision = bots.decide(world.observation("grinder"), "grinder")
        self.assertIn("tests", decision)
        self.assertTrue(decision["tests"])
        self.assertEqual(world._sanitise(decision)["tests"], decision["tests"])

    def test_report_data_stays_readable_by_a_browser_after_nan_reply(self):
        # Python's JSON parser accepts NaN from a coach, but the report page uses the browser's JSON.parse.
        world = run.new_world(2, 1)
        decision = json.loads('{"plans": {"A1": {"load": NaN}, "A2": {"load": [Infinity]}}}')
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


class DilemmaTests(unittest.TestCase):
    """Weekly dilemma cards (dilemmas.py) and press statements."""

    def world_at_card(self, kind, seed_range=range(40)):
        """A fresh world advanced (with bots) to the first week that draws a card of this kind."""
        for seed in seed_range:
            world = run.new_world(seed, 1)
            while world.turn < 40:
                card = dilemmas.draw(world, world.clubs["claude"])
                if card and card["kind"] == kind:
                    return world, card
                obs = {c: world.observation(c) for c in world.clubs}
                world.step({c: bots.decide(obs[c], c if c in bots.PERSONALITIES else "balanced")
                            for c in world.clubs})
        self.fail(f"no {kind} card found")

    def test_coaches_get_different_cards_in_the_same_weeks(self):
        world = run.new_world(3, 1)
        seen = 0
        for turn in range(1, 53):
            world.turn = turn
            cards = {cid: dilemmas.draw(world, club) for cid, club in world.clubs.items()}
            self.assertEqual(len({c is None for c in cards.values()}), 1)          # same weeks for all
            if cards["claude"] is None:
                continue
            seen += 1
            self.assertEqual(len({cards[cid]["kind"] for cid in run.AI_CLUBS}), len(run.AI_CLUBS), turn)
            slots = {}
            for cid, c in cards.items():
                if c["athlete"]:
                    ids = [a["id"] for a in world.clubs[cid]["athletes"]]
                    slots.setdefault(c["kind"], set()).add(ids.index(c["athlete"]))
            for kind, found in slots.items():
                self.assertEqual(len(found), 1, kind)                              # same kind, same slot
        self.assertGreaterEqual(seen, 14)                  # weeks with a meet deal no cards

    def test_no_coach_gets_a_kind_again_soon(self):
        world = run.new_world(12, 1)
        history = {cid: [] for cid in run.AI_CLUBS}
        for turn in range(1, 53):
            world.turn = turn
            for cid in run.AI_CLUBS:
                card = dilemmas.draw(world, world.clubs[cid])
                if card:
                    self.assertNotIn(card["kind"], history[cid][-dilemmas.COOLDOWN:], (cid, turn))
                    history[cid].append(card["kind"])

    def test_kinds_do_not_repeat_quickly_and_there_is_variety(self):
        world = run.new_world(8, 1)
        kinds = []
        for turn in range(1, 53):
            world.turn = turn
            card = dilemmas.draw(world, world.clubs["claude"])
            if card:
                kinds.append(card["kind"])
        self.assertGreaterEqual(len(set(kinds)), 10)
        for i, kind in enumerate(kinds):
            self.assertNotIn(kind, kinds[max(0, i - dilemmas.COOLDOWN):i])

    def test_every_option_applies_and_defaults_cost_nothing(self):
        for kind, spec in dilemmas.CARDS.items():
            self.assertIn(spec["default"], spec["options"], kind)
            self.assertNotIn((kind, spec["default"]), dilemmas.COSTS, kind)
            for choice in spec["options"]:
                world = run.new_world(6, 1)
                club = world.clubs["claude"]
                athlete = next(a for a in club["athletes"] if a["age"] <= 17)
                card = {"kind": kind, "athlete": athlete["id"], "name": athlete["name"], "real": True,
                        "meet": 27, "spreads": True, "also": [club["athletes"][0]["id"]]}
                self.assertEqual(dilemmas.apply(world, club, card, choice), choice, (kind, choice))
                self.assertGreaterEqual(club["money"], 0, (kind, choice))
                self.assertTrue(dilemmas.view(card)["text"], kind)

    def test_a_club_that_cannot_pay_gets_the_free_option(self):
        for (kind, choice), cost in dilemmas.COSTS.items():
            world = run.new_world(6, 1)
            club = world.clubs["claude"]
            club["money"] = cost - 1
            athlete = club["athletes"][0]
            card = {"kind": kind, "athlete": athlete["id"], "name": athlete["name"], "spreads": False, "also": []}
            self.assertEqual(dilemmas.apply(world, club, card, choice), dilemmas.CARDS[kind]["default"])
            self.assertEqual(club["money"], cost - 1)

    def test_no_cards_in_meet_weeks(self):
        world = run.new_world(1, 1)
        for turn in MEETS:
            world.turn = turn
            self.assertIsNone(dilemmas.draw(world, world.clubs["claude"]))

    def test_observation_shows_options_but_not_the_hidden_truth(self):
        world, card = self.world_at_card("sore_shoulder")
        view = world.observation("claude")["dilemma"]
        self.assertEqual(set(view), {"card", "text", "options", "default"})
        self.assertNotIn('"real"', json.dumps(view))
        prompt = coaches.build_prompt(world.observation("claude"), "")
        self.assertIn("sore shoulder", prompt)

    def test_unknown_answer_uses_the_default(self):
        world, card = self.world_at_card("rest_request")
        a = next(x for x in world.clubs["claude"]["athletes"] if x["id"] == card["athlete"])
        trust = a["trust"]
        self.assertEqual(dilemmas.apply(world, world.clubs["claude"], card, "<script>"), "easy")
        self.assertEqual(a["trust"], trust + 3)

    def test_rest_grant_means_no_training_and_more_trust(self):
        world, card = self.world_at_card("rest_request")
        aid = card["athlete"]
        a = next(x for x in world.clubs["claude"]["athletes"] if x["id"] == aid)
        trust = a["trust"]
        world.step({"claude": {"dilemma": "grant"}})
        self.assertEqual(a["load_log"]["minutes"], 0)
        self.assertGreater(a["trust"], trust)

    def test_camp_costs_money_opens_the_timetable_and_ends(self):
        world, card = self.world_at_card("camp_offer")
        club = world.clubs["claude"]
        money = club["money"]
        going = [a for a in club["athletes"] if not a["injured"]]
        world.step({"claude": {"dilemma": "all"}})
        self.assertLessEqual(club["money"], money - dilemmas.CAMP_COST * len(going) + 2000)
        a = going[0]
        self.assertTrue(dilemmas.active(a, "camp", world.week_index()))       # second camp week
        for _ in range(2):
            world.step({})
        self.assertFalse(dilemmas.active(a, "camp", world.week_index()))

    def test_camp_refused_without_money(self):
        world, card = self.world_at_card("camp_offer")
        club = world.clubs["claude"]
        club["money"] = 100
        dilemmas.apply(world, club, card, "all")
        self.assertEqual(club["money"], 100)
        self.assertTrue(any("Camp refused" in n for n in club["news"]))

    def test_broken_sponsor_deal_costs_money(self):
        world, card = self.world_at_card("sponsor_deal")
        club = world.clubs["claude"]
        world.step({"claude": {"dilemma": "accept"}})
        self.assertIsNotNone(club["obligation"])
        while world.turn < card["meet"]:
            world.step({})
        money = club["money"]
        world.step({"claude": {"entries": {}}})              # no boats at the meet
        self.assertIsNone(club["obligation"])
        self.assertTrue(any("Sponsor deal broken" in n for n in club["news"]))
        self.assertLess(club["money"], money - dilemmas.SPONSOR_PENALTY + 2000)

    def test_press_is_cleaned_capped_and_published(self):
        world = run.new_world(2, 1)
        world.step({"claude": {"press": "We\x00 will   win\n" + "x" * 500}})
        press = dict(world.observation("codex")["press_last_week"])
        text = press[world.clubs["claude"]["name"]]
        self.assertTrue(text.startswith("We will win x"))
        self.assertLessEqual(len(text), engine.PRESS_LIMIT)
        world.step({})
        self.assertEqual(world.observation("codex")["press_last_week"], [])

    def test_garbage_dilemma_and_press_are_ignored(self):
        world = run.new_world(4, 1)
        for junk in (None, 5, ["grant"], {"x": 1}, float("nan")):
            world.step({"claude": {"dilemma": junk, "press": junk}, "codex": "nonsense"})
        self.assertFalse(world.finished)

    def test_replay_is_exact_with_dilemmas(self):
        world, record = play(6)
        again = run.replay(record)
        self.assertEqual([c["points"] for c in world.standings()], [c["points"] for c in again.standings()])
        self.assertEqual(world.clubs["claude"]["money"], again.clubs["claude"]["money"])

    def test_weekly_report_shows_dilemma_and_press(self):
        world = run.new_world(5, 1)
        record = {"seed": 5, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        found = False
        while world.turn < 25 and not found:
            entry = run.play_turn(world, record, True, {})
            entry["decisions"]["claude"]["press"] = "Bring it on."
            text = reports.week_report(world, entry, run.AI_CLUBS)
            if entry.get("dilemmas"):
                self.assertIn("Dilemma:", text)
                found = True
            self.assertIn('Press statement: "Bring it on."', text)
        self.assertTrue(found)


class LearningBotTests(unittest.TestCase):
    """Rule-based clubs as simple learning agents (bots.py, 'learning')."""

    @classmethod
    def setUpClass(cls):
        cls.world, cls.record = play(12, 2)

    def test_every_rival_learns_and_tells_its_story(self):
        for cid in run.RIVALS:
            m = self.world.bot_memory[cid]
            tried = m["volume"]["stats"]
            self.assertGreaterEqual(len(tried), 2, cid)               # it explored more than one volume
            self.assertGreater(sum(n for n, _ in tried.values()), 10, cid)
            self.assertTrue(m["taper"]["stats"], cid)
            self.assertTrue(m["story"], cid)

    def test_rivals_make_mistakes(self):
        stories = [t for cid in run.RIVALS for _, _, t in self.world.bot_memory[cid]["story"]]
        self.assertTrue(any("forgot the easy week" in t for t in stories))
        self.assertTrue(any("at random" in t or "exploring" in t for t in stories))

    def test_memory_is_never_observed(self):
        for cid in self.world.clubs:
            text = json.dumps(self.world.observation(cid))
            self.assertNotIn("stats", text)
            self.assertNotIn("forgot the easy week", text)

    def test_replay_rebuilds_the_learning_exactly(self):
        again = run.replay(json.loads(json.dumps(self.record)))
        self.assertEqual(self.world.bot_memory, again.bot_memory)
        self.assertEqual([c["points"] for c in self.world.standings()], [c["points"] for c in again.standings()])

    def test_without_memory_the_rules_are_fixed(self):
        world = run.new_world(3, 1)
        obs = world.observation("racer")
        self.assertEqual(bots.decide(obs, "racer"), bots.decide(obs, "racer"))

    def test_epsilon_greedy_choice(self):
        bandit = {"arm": "1.0", "stats": {"1.0": [3, 0.5], "1.2": [2, 1.5]}}
        never = mock.Mock(random=mock.Mock(return_value=0.99))
        self.assertEqual(bots._choose(bandit, ["1.0", "1.2"], 0.1, never), ("1.2", False))
        always = mock.Mock(random=mock.Mock(side_effect=[0.0, 0.0]))
        self.assertEqual(bots._choose(bandit, ["1.0", "1.2"], 0.1, always), ("1.0", True))

    def test_weekly_report_has_rival_lines(self):
        world = run.new_world(12, 1)
        record = {"seed": 12, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        texts = []
        while world.turn < 20:
            entry = run.play_turn(world, record, True, {})
            texts.append(reports.week_report(world, entry, run.AI_CLUBS))
        self.assertTrue(any("Rival clubs (learning machines)" in t for t in texts))


if __name__ == "__main__":
    unittest.main()


class WeeklyReportTests(unittest.TestCase):
    def test_every_week_has_a_report_for_both_ai_clubs(self):
        import reports
        world = run.new_world(5, 1)
        record = {"seed": 5, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        texts = []
        while not world.finished:
            entry = run.play_turn(world, record, True, {})
            texts.append(reports.week_report(world, entry, run.AI_CLUBS))
            self.assertEqual(len(reports.console_lines(world, entry, run.AI_CLUBS)), len(run.AI_CLUBS))
        self.assertEqual(len(texts), 52)
        for text in texts:
            for name in run.AI_CLUBS.values():
                self.assertIn(f"### {name}", text)
        meet_weeks = [t for t in texts if "Meet: **" in t]
        self.assertEqual(len(meet_weeks), len(engine.MEETS))
        self.assertTrue(any("Gold:" in t for t in meet_weeks))
        self.assertFalse(any(word in t for t in texts for word in ("None", "nan", "{")))

    def test_points_and_money_changes_add_up(self):
        import reports
        world = run.new_world(6, 1)
        record = {"seed": 6, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        total = {cid: 0 for cid in run.AI_CLUBS}
        while not world.finished:
            entry = run.play_turn(world, record, True, {})
            for cid, name in run.AI_CLUBS.items():
                total[cid] += reports.club_summary(world, entry, cid, name)["points_this_week"]
        for cid in run.AI_CLUBS:
            self.assertEqual(total[cid], world.history[-1]["clubs"][cid]["points"])

    def test_ordinals(self):
        import reports
        self.assertEqual([reports.ordinal(n) for n in (1, 2, 3, 4, 8, 11, 12, 13, 21)],
                         ["1st", "2nd", "3rd", "4th", "8th", "11th", "12th", "13th", "21st"])


class JointPlaceTests(unittest.TestCase):
    def test_equal_points_share_a_place(self):
        import reports
        world = run.new_world(5, 1)
        world.step({})
        self.assertEqual(reports.place_text(world, "claude"), "joint 1st of 8")
        world.history[-1]["clubs"]["claude"]["points"] = 10
        self.assertEqual(reports.place_text(world, "claude"), "1st of 8")
        self.assertEqual(reports.place_text(world, "codex"), "joint 2nd of 8")


class ModelPinningTests(unittest.TestCase):
    def test_defaults_are_exact_models(self):
        self.assertEqual(run.DEFAULT_MODELS, {"claude": "claude-haiku-5-5", "codex": "gpt-6-luna",
                                              "gemini": "gemini-3.5-flash-lite"})

    def test_change_on_resume_is_logged(self):
        record = {"models": {"claude": None, "codex": None}}
        lines = run.set_models(record, {"claude": "claude-haiku-5-5", "codex": "gpt-6-luna"}, 1, 2)
        self.assertEqual(record["models"], {"claude": "claude-haiku-5-5", "codex": "gpt-6-luna"})
        self.assertEqual([c["club"] for c in record["model_changes"]], ["claude", "codex"])
        self.assertEqual(record["model_changes"][1], {"season": 1, "week": 2, "club": "codex",
                                                      "from": None, "to": "gpt-6-luna"})
        self.assertEqual(len(lines), 2)
        self.assertEqual(run.set_models(record, {"claude": None, "codex": "gpt-6-luna"}, 1, 3), [])
        self.assertEqual(len(record["model_changes"]), 2)

    def test_each_live_week_records_its_models(self):
        world = run.new_world(4, 1)
        record = {"seed": 4, "seasons": 1, "demo": False, "notebooks": {"claude": "", "codex": ""}, "log": []}
        original = coaches.ai_decide
        coaches.ai_decide = lambda cid, obs, note, model: ({"reasoning": f"{cid} on {model}"}, None)
        try:
            entry = run.play_turn(world, record, False, {"claude": "claude-haiku-5-5", "codex": "gpt-6-luna"})
        finally:
            coaches.ai_decide = original
        self.assertEqual(entry["models"], {"claude": "claude-haiku-5-5", "codex": "gpt-6-luna", "gemini": None})
        import reports
        self.assertIn("Kingfisher Paddlers = gpt-6-luna", reports.week_report(world, entry, run.AI_CLUBS))
