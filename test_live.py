"""Tests for the 24/7 runner (live.py) and the stream page server (dashboard.py)."""
import functools
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import commentary
import dashboard
import live
import run


class RetryTimeTests(unittest.TestCase):
    NOW = datetime(2026, 11, 30, 11, 27)

    def test_pm_time_today(self):
        self.assertEqual(live.retry_at("ERROR: usage limit ... or try again at 1:30 PM.", self.NOW),
                         datetime(2026, 11, 30, 13, 30))

    def test_time_already_passed_means_tomorrow(self):
        self.assertEqual(live.retry_at("try again at 9:05 AM", self.NOW), datetime(2026, 12, 1, 9, 5))

    def test_24_hour_clock_and_no_time(self):
        self.assertEqual(live.retry_at("try again at 18:00", self.NOW), datetime(2026, 11, 30, 18, 0))
        self.assertIsNone(live.retry_at("Codex used a tool; reply rejected", self.NOW))
        self.assertIsNone(live.retry_at(None, self.NOW))


class StreamStateTests(unittest.TestCase):
    def test_state_after_a_meet_has_everything_the_page_needs(self):
        world = run.new_world(9, 1)
        record = {"seed": 9, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        while world.turn <= 28:
            record["log"].append(run.play_turn(world, record, True, {}))
        state = json.loads(json.dumps(live.stream_state(world, record, Path("demo-9.json"))))
        self.assertEqual(len(state["standings"]), 8)
        self.assertEqual({r["coach"] for r in state["standings"]}, {None, "Claude", "Codex", "Gemini"})
        self.assertEqual(set(state["coaches"]), set(run.AI_CLUBS))
        finals = state["last_meet"]["finals"]
        self.assertTrue(any(len(lanes) > 3 for lanes in finals.values()))      # whole finals for the replay
        self.assertEqual(len(state["chart"]["weeks"]), len(world.history))

    def test_state_never_holds_notebooks_or_hidden_values(self):
        world = run.new_world(10, 1)
        record = {"seed": 10, "seasons": 1, "demo": True, "notebooks": {"claude": "SECRET-NOTE"}, "log": []}
        for _ in range(6):
            record["log"].append(run.play_turn(world, record, True, {}))
        text = json.dumps(live.stream_state(world, record, Path("demo-10.json")))
        for secret in ("SECRET-NOTE", '"potential"', '"fragility"', '"trust"', '"cp"', '"seed"'):
            self.assertNotIn(secret, text)


class DashboardServerTests(unittest.TestCase):
    def test_only_the_page_and_live_files_are_served(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urllib.request.urlopen(base + "/") as r:
                self.assertIn(b"AI Kayak League", r.read())
            for path in ("/run.py", "/runs/", "/../README.md", "/dashboard.py", "/runs/live/state.json", "/audio/../x.wav", "/audio/test.wav", "/audio/w1.mp3"):
                with self.assertRaises(urllib.error.HTTPError, msg=path):
                    urllib.request.urlopen(base + path)
        finally:
            server.shutdown()


@functools.lru_cache(maxsize=None)
def demo_season_lines(seed):
    """week_lines for every week of a one-season demo game (no AI calls)."""
    world = run.new_world(seed, 1)
    record = {"seed": seed, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
    out = []
    while not world.finished:
        entry = run.play_turn(world, record, True, {})
        out.append(commentary.week_lines(world, entry, run.AI_CLUBS))
    return out


class CommentaryTests(unittest.TestCase):
    def test_week_and_race_lines(self):
        world = run.new_world(9, 1)
        record = {"seed": 9, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        entry = None
        while world.turn <= 27:
            entry = run.play_turn(world, record, True, {})
            entry["decisions"]["claude"]["press"] = "We train harder than anyone"
            lines = commentary.week_lines(world, entry, run.AI_CLUBS)
            self.assertRegex(lines[0].lower(), rf"week {entry['turn']}\b")
            self.assertIn("season 1", lines[0].lower())
            self.assertTrue(any("We train harder than anyone." in t for t in lines))
            self.assertTrue(lines[2].startswith(("Codex", "Kingfisher Paddlers", "For Codex")))
            self.assertIn("Kingfisher Paddlers", lines[2])
        names = {run.AI_CLUBS[c]: commentary.COACH[c] for c in run.AI_CLUBS}
        races = commentary.race_lines(world.results[-1], names)
        self.assertTrue(races)
        for event, parts in races.items():
            self.assertIn("And they're away", parts["intro"])
            winner = [x for x in world.results[-1]["events"][event] if x["reached"] == "final"][0]
            self.assertIn(winner["club"], parts["result"])
            self.assertIn(commentary.time_words(winner["time"]), parts["result"])

    def test_week_lines_are_repeatable(self):
        first, second = demo_season_lines(9), demo_season_lines.__wrapped__(9)      # a fresh replay
        self.assertEqual(first, second)
        self.assertNotEqual(first, demo_season_lines(11))

    def test_race_lines_are_repeatable_and_keep_the_old_signature(self):
        world = run.new_world(9, 1)
        record = {"seed": 9, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        while world.turn <= 27:
            run.play_turn(world, record, True, {})
        names = {run.AI_CLUBS[c]: commentary.COACH[c] for c in run.AI_CLUBS}
        result = world.results[-1]
        self.assertEqual(commentary.race_lines(result, names), commentary.race_lines(result, names, seed=0))
        self.assertEqual(commentary.race_lines(result, names, seed=9), commentary.race_lines(result, names, seed=9))
        self.assertNotEqual(commentary.race_lines(result, names, seed=1), commentary.race_lines(result, names, seed=2))

    def test_intros_vary_over_a_season(self):
        intros = [lines[0] for lines in demo_season_lines(9)]
        openings = {next(i for i, t in enumerate(commentary.WEEK_INTRO)
                         if intro.startswith(t.split("{")[0])) for intro in intros}
        self.assertGreaterEqual(len(openings), 3)
        self.assertGreater(len({intro.split(",")[0] for intro in intros}), 3)

    def test_week_sentence_cap_and_speech_friendly_text(self):
        for lines in demo_season_lines(9) + demo_season_lines(12):
            self.assertLessEqual(sum(commentary.sentence_count(t) for t in lines), commentary.MAX_SENTENCES)
            for t in lines:
                for bad in ("+", "%", "_", "K1", "K2", "K4", " x1", "(A"):
                    self.assertNotIn(bad, t)

    def test_head_to_head_and_lead_change(self):
        world = run.new_world(9, 1)
        record = {"seed": 9, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        while world.turn <= 27:
            entry = run.play_turn(world, record, True, {})
        now = world.history[-1]["clubs"]
        gap = abs(now["claude"]["points"] - now["codex"]["points"])
        self.assertGreater(gap, 0)
        lines = commentary.week_lines(world, entry, run.AI_CLUBS)
        h2h = [t for t in lines if "Claude" in t and "Codex" in t and f"{gap} points" in t]
        self.assertEqual(len(h2h), 1)
        leader = "Claude" if now["claude"]["points"] > now["codex"]["points"] else "Codex"
        before = world.history[-2]["clubs"]
        before[leader.lower()]["points"], before["codex" if leader == "Claude" else "claude"]["points"] = 0, 5
        changed = commentary.week_lines(world, entry, run.AI_CLUBS)
        self.assertTrue(any(t in " ".join(changed) for t in ("lead change", "changed hands", "Big swing")))

    def test_photo_finish_close_finish_and_upset(self):
        lanes = [{"place": i + 1, "club": c, "club_id": c.lower(), "time": t, "status": None, "reached": "final"}
                 for i, (c, t) in enumerate([("Minnow", 100.0), ("Pike", 100.2), ("Otterburn Kayak Club", 101.5)])]
        result = {"season": 2, "turn": 31, "name": "Regional Regatta", "conditions": "a headwind",
                  "events": {"W_K2_500": lanes}}
        names = {"Otterburn Kayak Club": "Claude"}
        text = commentary.race_lines(result, names, seed=3)["W_K2_500"]["result"]
        self.assertIn("0.20 seconds", text)
        self.assertTrue(any(w in text for w in ("Photo finish", "photo finish", "What a finish")))
        self.assertIn("1 minute 40.0", text)
        self.assertNotIn("K2", commentary.race_lines(result, names)["W_K2_500"]["intro"])
        lanes[1]["time"] = 101.0                                          # a clear win: no photo
        text = commentary.race_lines(result, names, seed=3)["W_K2_500"]["result"]
        self.assertNotIn("0.20", text)
        self.assertNotIn("hoto", text)
        places = {"minnow": 8, "pike": 1, "otterburn kayak club": 2, "a": 3, "b": 4, "c": 5, "d": 6, "e": 7}
        text = commentary.race_lines(result, names, seed=3, places=places)["W_K2_500"]["result"]
        self.assertIn("8th in the league", text)

    def test_milestones(self):
        weeks = demo_season_lines(9)
        self.assertTrue(any(w in " ".join(weeks[25]) for w in ("halfway", "Halfway", "Half the season")))
        self.assertTrue(any(w in " ".join(weeks[48]) for w in ("3 weeks", "run-in")))
        self.assertTrue(any(w in " ".join(weeks[51]) for w in ("champions", "Champions")))

    def test_time_words(self):
        self.assertEqual(commentary.time_words(101.23), "1 minute 41.2")
        self.assertEqual(commentary.time_words(36.04), "36.0 seconds")
        self.assertEqual(commentary.time_words(212.5), "3 minutes 32.5")

    def test_voice_json_and_clip_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(live, "LIVE", Path(tmp)), \
                mock.patch.object(live.narrator, "synthesize", return_value=False):
            world = run.new_world(9, 1)
            record = {"seed": 9, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
            v = {}
            while world.turn <= 28:
                entry = run.play_turn(world, record, True, {})
                v = live.make_voice(world, entry, "Microsoft David Desktop", v)
            saved = json.loads((Path(tmp) / "voice.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["week"]["key"], "1-28")
            self.assertFalse(saved["audio"])                 # captions only when speech is unavailable
            self.assertEqual(saved["race"]["key"], "1-27")   # race clips kept until the next meet
            self.assertEqual(len(saved["recent_weeks"]), 3)


if __name__ == "__main__":
    unittest.main()
