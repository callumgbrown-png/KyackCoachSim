"""Fast test of calibrate.py: 2 demo seeds through the harness (about 10 s).
The full calibration is `python3 calibrate.py` (200 seeds)."""
import json
import tempfile
import unittest
from pathlib import Path

import calibrate as cal
import run


class TestHarness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = cal.play_all(2, seasons=1, workers=1)
        cls.rows = cal.calibration_rows(cls.data)
        cls.by = {r["id"]: r for r in cls.rows}

    def test_data_collected(self):
        for d in self.data:
            self.assertEqual(len({(w[0], w[1]) for w in d["weeks"]}), 52)      # every week of the season
            self.assertTrue(d["races"])
            self.assertTrue(d["season_change"])
            self.assertTrue(d["taper"])
            self.assertEqual(set(d["rank"]), set(run.AI_CLUBS))

    def test_rows(self):
        for rid in ("time.win.M500", "time.median.W1000", "time.ratio.1000", "injury.rate.all", "injury.share",
                    "illness.rate", "hours.league", "season.reference", "taper.gain", "fairness.seats"):
            self.assertIn(rid, self.by)
        for r in self.rows:
            self.assertIn(r["status"], cal.STATUSES, r)
            self.assertNotEqual(r["status"], "ERROR", r)
            self.assertTrue(r["source"], r["id"])
        self.assertEqual(self.by["fairness.seats"]["status"], "INFO")
        json.dumps(self.rows)

    def test_deterministic(self):
        again = cal.play_seed((1, 1))
        self.assertEqual(again["races"], self.data[0]["races"])
        self.assertEqual(again["injuries"], self.data[0]["injuries"])

    def test_outputs(self):
        self.assertTrue(cal.recommendations(self.rows))
        meta = {"date": "2026-11-30", "commit": "abc123", "seeds": 2, "first_seed": 1, "seasons": 1, "workers": 1,
                "seconds": 1.0}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "calibration.md"
            cal.write_markdown(self.rows, meta, path)
            md = path.read_text(encoding="utf-8")
        for text in ("abc123", "Seeds: 2", "## What to tune and where", "| row | name | target |"):
            self.assertIn(text, md)

    def test_band_logic(self):
        self.assertEqual(cal.make_row("x", "x", 1, 1.0, (0.5, 1.5))["status"], "PASS")
        self.assertEqual(cal.make_row("x", "x", 1, 2.0, (0.5, 1.5))["status"], "FAIL")
        self.assertEqual(cal.make_row("x", "x", 1, None, (0.5, 1.5))["status"], "FAIL")
        self.assertEqual(cal.make_row("x", "x", 1, 2.0)["status"], "INFO")


if __name__ == "__main__":
    unittest.main()
