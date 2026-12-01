"""Race tactics, marathon and wild water meets, the Grand Final, trash talk and replay of all of them.
No AI calls: demo mode and the rule-based clubs only."""
import copy
import json
import unittest
from unittest import mock

import bots
import engine
import run
from engine import EVENTS, MEETS, POINTS, TACTIC_TIME, World, meet_events

MARATHON, WILDWATER, FINAL = 9, 16, 50
SEED = 11
JAB = "Our juniors paddle faster than your seniors."


def clear_injuries(world):
    for club in world.clubs.values():
        for a in club["athletes"]:
            a.update(injured=0, injury=None, out=False, hurt=None, ill=0)
            a["health"].update(injury=None, ill=0, ramp=[])


def bot_decisions(world):
    return {cid: bots.decide(world.observation(cid), cid if cid in run.RIVALS else "balanced") for cid in world.clubs}


def full_field(world):
    """Every club's two best-available crews in every event of this week's meet, already validated."""
    clear_injuries(world)
    decisions = bot_decisions(world)
    return {cid: world._entries(club, world._sanitise(decisions[cid])) for cid, club in world.clubs.items()}


def setUpModule():
    """One demo season, shared by everything. The demo AI seats also talk trash, so that is replayed too."""
    global SEASON, RECORD, BEFORE
    real = bots.decide

    def chatty(obs, personality, memory=None, rng=None):
        decision = real(obs, personality, memory, rng)
        if memory is None:                      # only the two demo AI seats are called this way
            rival = next(x["club"] for x in obs["league_table"] if x["club"] != obs["your_club"]["name"])
            decision.update(press=JAB, reply_to=rival, challenge=rival, prediction=rival)
        return decision

    world = run.new_world(SEED, 1)
    RECORD = {"seed": SEED, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
    BEFORE = {}
    with mock.patch.object(bots, "decide", chatty):
        while not world.finished:
            if world.turn in (MARATHON, WILDWATER, FINAL):
                BEFORE[world.turn] = copy.deepcopy(world)
            RECORD["log"].append(run.play_turn(world, RECORD, True, {}))
    SEASON = world


class TacticTests(unittest.TestCase):
    effect = staticmethod(World.tactic_effect)

    def test_steady_changes_nothing(self):
        for distance in ("200", "500", "1000", "MAR", "WWS", "WWC"):
            for rivals in ([], ["fast_start"] * 4, ["steady"] * 4, ["fast_start", "steady", "steady"]):
                self.assertEqual(self.effect("steady", distance, rivals), 0.0)

    def test_crowded_clear_and_middle_fields(self):
        crowded = ["fast_start", "steady"]                       # exactly CROWDED
        middle = ["fast_start", "steady", "steady"]
        clear = ["fast_start"] + ["steady"] * 4                  # exactly CLEAR
        for distance in TACTIC_TIME["fast_start"]:
            for tactic in ("fast_start", "late_charge"):
                base = TACTIC_TIME[tactic][distance]
                self.assertAlmostEqual(self.effect(tactic, distance, []), base)
                self.assertAlmostEqual(self.effect(tactic, distance, middle), base)
                self.assertAlmostEqual(self.effect(tactic, distance, crowded),
                                       base + engine.CROWDED_TIME[tactic])
                self.assertAlmostEqual(self.effect(tactic, distance, clear),
                                       base + engine.CLEAR_TIME.get(tactic, 0.0))

    def test_bad_input_is_sanitised(self):
        for bad in (None, 7, "fast_start", ["fast_start"]):
            self.assertEqual(World._sanitise({"tactics": bad})["tactics"], {})
        clean = World._sanitise({"tactics": {"M_K1_200": ["fast_start", "cheat", {"a": 1}, "late_charge"],
                                             "W_K1_200": "fast_start", "NOPE": ["fast_start"]}})["tactics"]
        self.assertEqual(clean, {"M_K1_200": ["fast_start", "steady", "late_charge"]})

    def test_a_tactic_stays_with_its_crew(self):
        world = run.new_world(3, 1)
        world.turn = 4
        clear_injuries(world)
        men = [a["id"] for a in world.clubs["claude"]["athletes"] if a["gender"] == "M"]
        decision = {"entries": {"M_K1_200": [["nobody"], [men[0]]]},
                    "tactics": {"M_K1_200": ["fast_start", "late_charge"]}}
        seen = {}
        with mock.patch.object(World, "_training", lambda self, clean: None), \
                mock.patch.object(World, "_measure", lambda self: None), \
                mock.patch.object(World, "_record_week", lambda self: None):
            world.step({"claude": decision})
        for lane in world.results[-1]["events"]["M_K1_200"]:
            seen[tuple(lane["crew_ids"])] = lane["tactic"]
        self.assertEqual(seen, {(men[0],): "late_charge"})


class DisciplineTests(unittest.TestCase):
    def test_meet_programmes(self):
        self.assertEqual(set(meet_events("marathon")), {f"{g}_{b}" for g in "MW" for b in ("K1_MAR", "K2_MAR")})
        self.assertEqual(set(meet_events("wildwater")), {f"{g}_{b}" for g in "MW" for b in ("K1_WWS", "K1_WWC")})
        for kind in ("regatta", "selection", "championships", "grand_final", None):
            self.assertEqual(meet_events(kind), EVENTS)

    def test_only_the_meets_own_events_can_be_entered(self):
        for week, kind in ((MARATHON, "marathon"), (WILDWATER, "wildwater"), (4, "regatta")):
            world = run.new_world(3, 1)
            world.turn = week
            clear_injuries(world)
            club = world.clubs["claude"]
            man = next(a["id"] for a in club["athletes"] if a["gender"] == "M")
            wanted = ["M_K1_200", "M_K1_MAR", "M_K1_WWS"]
            valid = world._entries(club, world._sanitise({"entries": {e: [[man]] for e in wanted}}))
            self.assertEqual(set(valid), set(wanted) & set(meet_events(kind)), kind)
            self.assertEqual(len(valid), 1)

    def test_season_special_meets(self):
        for week, kind in ((MARATHON, "marathon"), (WILDWATER, "wildwater")):
            self.assertEqual(MEETS[week][1], kind)
            meet = next(r for r in SEASON.results if r["turn"] == week)
            self.assertEqual(set(meet["events"]), set(meet_events(kind)))
            lanes = [x for event in meet["events"].values() for x in event]
            self.assertTrue(lanes)
            self.assertTrue(all(x["reached"] == "final" for x in lanes))
            self.assertEqual(BEFORE[week].observation("claude")["meet_this_week"]["events"],
                             list(meet_events(kind)))

    def test_single_final_with_more_than_nine_boats(self):
        for week, event in ((MARATHON, "M_K1_MAR"), (WILDWATER, "W_K1_WWC")):
            world = copy.deepcopy(BEFORE[week])
            entries = full_field(world)
            world._meet(entries)
            lanes = world.results[-1]["events"][event]
            self.assertGreater(len(lanes), engine.LANES)
            self.assertEqual({x["reached"] for x in lanes}, {"final"})
            self.assertEqual([x["place"] for x in lanes], list(range(1, len(lanes) + 1)))
            self.assertTrue(all(x["points"] == 0 for x in lanes[len(POINTS):]))

    def boats(self, world, event, size, count=6):
        clear_injuries(world)
        out = []
        for cid, club in list(world.clubs.items())[:count]:
            crew = [a for a in club["athletes"] if a["gender"] == event[0]][:size]
            out.append({"cid": cid, "number": 0, "crew": crew, "cohesion": 0, "tactic": "steady"})
        return out

    def test_marathon_adds_portage_time(self):
        for event, size in (("M_K1_MAR", 1), ("W_K2_MAR", 2)):
            times = []
            for portages in (True, False):
                world = copy.deepcopy(BEFORE[MARATHON])
                boats = self.boats(world, event, size)
                if portages:
                    world._round(event, "flat calm", "final", boats)
                else:
                    with mock.patch.object(World, "_special_conditions", lambda *a: None):
                        world._round(event, "flat calm", "final", boats)
                times.append({b["cid"]: b["time"] for b in boats})
            for cid in times[0]:
                carried = times[0][cid] - times[1][cid]
                self.assertGreaterEqual(carried, engine.PORTAGES * 18.0 - 0.02)
                self.assertLess(carried, engine.PORTAGES * 60.0)

    def test_swimmers_get_no_time_and_no_points(self):
        world = copy.deepcopy(BEFORE[WILDWATER])
        entries = full_field(world)
        money = {c: (club["points"], club["season_points"]) for c, club in world.clubs.items()}
        with mock.patch.object(engine, "SWIM_BASE", 1.0):
            world._meet(entries)
        lanes = [x for event in world.results[-1]["events"].values() for x in event]
        self.assertTrue(lanes)
        for x in lanes:
            self.assertEqual((x["status"], x["time"], x["points"]), ("swam", None, 0))
        self.assertEqual(money, {c: (club["points"], club["season_points"]) for c, club in world.clubs.items()})
        finals = world.observation("claude")["last_meet"]["finals"]
        self.assertTrue(all(row[2] == "swam" for rows in finals.values() for row in rows))


class GrandFinalTests(unittest.TestCase):
    def setUp(self):
        self.world = copy.deepcopy(BEFORE[FINAL])
        self.seeds = list(self.world.playoff["seeds"])
        self.outside = [c for c in self.world.clubs if c not in self.seeds]

    def test_season_result(self):
        final = SEASON.playoff
        meet = next(r for r in SEASON.results if r["type"] == "grand_final")
        racers = {x["club_id"] for lanes in meet["events"].values() for x in lanes}
        self.assertEqual(len(final["seeds"]), 4)
        self.assertEqual(final["seeds"], self.seeds)
        self.assertLessEqual(racers, set(final["seeds"]))
        scored = {c: sum(x["points"] for lanes in meet["events"].values() for x in lanes if x["club_id"] == c)
                  for c in final["seeds"]}
        self.assertEqual(final["scores"],
                         {c: (15, 10, 5, 0)[i] + scored[c] for i, c in enumerate(final["seeds"])})
        best = max(final["scores"].values())
        winner = next(c for c in final["seeds"] if final["scores"][c] == best)
        self.assertEqual(final["winner"], winner)
        self.assertEqual(SEASON.champions[0]["club"], SEASON.clubs[winner]["name"])
        self.assertEqual(SEASON.clubs[winner]["titles"], 1)
        self.assertEqual(sum(c["titles"] for c in SEASON.clubs.values()), 1)

    def test_qualifiers_are_the_top_four_after_the_championships(self):
        world = run.new_world(3, 1)
        for i, club in enumerate(world.clubs.values()):
            club["season_points"] = i * 10
        engine.dr.seed_playoff(world)
        self.assertEqual(world.playoff["seeds"], list(world.clubs)[::-1][:4])

    def test_champion_is_the_final_winner_not_the_points_leader(self):
        world = self.world
        winner = self.seeds[3]
        world.playoff["winner"] = winner
        other = self.outside[0]
        world.clubs[other]["season_points"] = 10 ** 6
        world._end_season()
        self.assertEqual(world.champions[-1]["club"], world.clubs[winner]["name"])

    def test_non_qualifiers_lose_nothing_by_not_racing(self):
        world = self.world
        entries = full_field(world)
        entries = {c: (e if c in self.seeds else {}) for c, e in entries.items()}
        world.challenges, world.picks = {}, {}

        def state():
            return {c: (world.clubs[c]["reputation"], [a["morale"] for a in world.clubs[c]["athletes"]])
                    for c in self.outside}

        before = state()
        world._meet(entries)
        self.assertEqual(state(), before)

    def test_non_qualifier_entries_are_ignored(self):
        world, cid = self.world, self.outside[0]
        clear_injuries(world)
        world.step(bot_decisions(world))
        meet = world.results[-1]
        self.assertNotIn(cid, {x["club_id"] for lanes in meet["events"].values() for x in lanes})
        self.assertTrue(any("did not qualify" in n for n in world.clubs[cid]["news"]))

    def test_callout_with_a_non_qualifier_is_void(self):
        world = self.world
        a, b = self.seeds[0], self.outside[0]
        world.challenges, world.picks = {a: b}, {}
        money = (world.clubs[a]["money"], world.clubs[b]["money"])
        reputation = world.clubs[b]["reputation"]
        world.headlines = []
        engine.dr._settle(world, {a: 20}, self.seeds)
        self.assertEqual((world.clubs[a]["money"], world.clubs[b]["money"]), money)
        self.assertEqual(world.clubs[b]["reputation"], reputation)
        self.assertTrue(any(h.startswith("CALL-OUT VOID") for h in world.headlines))
        self.assertEqual(world.challenges, {})

    def test_bug_pre_race_nerves_hit_non_qualifiers(self):
        world = self.world
        athletes = [a for c in self.outside for a in world.clubs[c]["athletes"]]
        self.assertTrue(any(engine.dr.personality(world, world.clubs[c], a) == "nervous starter"
                            for c in self.outside for a in world.clubs[c]["athletes"]))
        before = [a["morale"] for a in athletes]
        engine.dr.before_meet(world, "grand_final")
        self.assertEqual([a["morale"] for a in athletes], before)

    def test_bug_non_qualifier_marathon_tactics_crash_the_final(self):
        self.world.step({self.outside[0]: {"tactics": {"M_K1_MAR": ["steady"]}}})


class TrashTalkTests(unittest.TestCase):
    def test_only_the_target_hears_it_and_only_next_week(self):
        world = run.new_world(3, 1)
        speaker, target = "claude", "codex"
        heard = lambda: {c: world.observation(c)["aimed_at_you"] for c in world.clubs}
        world.step({speaker: {"press": JAB, "reply_to": world.clubs[target]["name"].upper()}})
        now = heard()
        self.assertEqual(now.pop(target), [[world.clubs[speaker]["name"], JAB]])
        self.assertTrue(all(v == [] for v in now.values()))
        world.step({})
        self.assertTrue(all(v == [] for v in heard().values()))

    def test_bad_targets_are_ignored(self):
        world = run.new_world(3, 1)
        own = world.clubs["claude"]["name"]
        for reply_to, press in ((own, JAB), ("No Such Club", JAB), (["x"], JAB),
                                (world.clubs["codex"]["name"], "")):
            engine.dr.banter(world, {c: World._sanitise({"reply_to": reply_to, "press": press} if c == "claude"
                                                        else {}) for c in world.clubs})
        self.assertEqual(world.exchanges, [])


class ReplayTests(unittest.TestCase):
    def test_full_season_replays_exactly_from_the_log(self):
        self.assertEqual(len(RECORD["log"]), 52)
        self.assertTrue(SEASON.finished and SEASON.exchanges)
        again = run.replay(json.loads(json.dumps(RECORD)))
        for key in ("history", "results", "clubs", "champions", "national_teams", "playoff", "exchanges",
                    "headlines", "cup", "rivalries", "pick_record", "bot_memory", "finished"):
            self.assertEqual(getattr(again, key), getattr(SEASON, key), key)


if __name__ == "__main__":
    unittest.main()
