"""Tests for the 24/7 runner (live.py) and the stream page server (dashboard.py)."""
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
        self.assertEqual({r["coach"] for r in state["standings"]}, {None, "Claude", "Codex"})
        self.assertEqual(set(state["coaches"]), {"claude", "codex"})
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


class CommentaryTests(unittest.TestCase):
    def test_week_and_race_lines(self):
        world = run.new_world(9, 1)
        record = {"seed": 9, "seasons": 1, "demo": True, "notebooks": {}, "log": []}
        entry = None
        while world.turn <= 27:
            entry = run.play_turn(world, record, True, {})
            entry["decisions"]["claude"]["press"] = "We train harder than anyone"
            lines = commentary.week_lines(world, entry, run.AI_CLUBS)
            self.assertTrue(lines[0].startswith(f"Season 1, week {entry['turn']}"))
            self.assertTrue(any("Claude told the press: We train harder than anyone." in t for t in lines))
            self.assertTrue(any("Codex's Kingfisher Paddlers are" in t for t in lines))
        names = {run.AI_CLUBS[c]: commentary.COACH[c] for c in run.AI_CLUBS}
        races = commentary.race_lines(world.results[-1], names)
        self.assertTrue(races)
        for parts in races.values():
            self.assertIn("And they're away!", parts["intro"])
            self.assertIn(" win it in ", parts["result"])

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
