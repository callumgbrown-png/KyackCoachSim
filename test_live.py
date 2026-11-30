"""Tests for the 24/7 runner (live.py) and the stream page server (dashboard.py)."""
import json
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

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
            for path in ("/run.py", "/runs/", "/../README.md", "/dashboard.py", "/runs/live/state.json"):
                with self.assertRaises(urllib.error.HTTPError, msg=path):
                    urllib.request.urlopen(base + path)
        finally:
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
