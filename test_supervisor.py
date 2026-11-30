"""Tests for supervisor.py. Nothing is really started: processes are mocks, files live in temp dirs."""
import argparse
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import supervisor


def touch(path, mtime):
    path.write_text("{}", encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


class ResumeChoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_match_means_new_league(self):
        self.assertIsNone(supervisor.find_resume(self.runs))
        self.assertIsNone(supervisor.find_resume(self.runs / "missing"))

    def test_newest_by_modification_time(self):
        touch(self.runs / "live-900.json", 1000)
        newest = touch(self.runs / "live-100.json", 3000)
        touch(self.runs / "live-500-2.json", 2000)
        self.assertEqual(supervisor.find_resume(self.runs), newest)

    def test_ignores_other_files(self):
        live = touch(self.runs / "live-1.json", 1000)
        touch(self.runs / "demo-2.json", 5000)
        touch(self.runs / "match-42.json", 5000)
        touch(self.runs / "live-1-weekly.md", 5000)
        touch(self.runs / "live-3.tmp", 5000)
        (self.runs / "live").mkdir()
        self.assertEqual(supervisor.find_resume(self.runs), live)

    def test_demo_only_resumes_demo_matches(self):
        touch(self.runs / "live-1.json", 5000)
        self.assertIsNone(supervisor.find_resume(self.runs, demo=True))
        demo = touch(self.runs / "demo-7.json", 1000)
        self.assertEqual(supervisor.find_resume(self.runs, demo=True), demo)


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name)
        self.runs = self.project / "runs"
        self.runs.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def cmd(self, **kw):
        return supervisor.live_command("py", self.runs, project=self.project, **kw)

    def test_new_league_when_nothing_to_resume(self):
        self.assertEqual(self.cmd(demo=True), ["py", "live.py", "--demo"])

    def test_resume_uses_relative_path(self):
        touch(self.runs / "demo-3.json", 1000)
        touch(self.runs / "demo-5.json", 2000)
        self.assertEqual(self.cmd(demo=True), ["py", "live.py", "--resume", "runs/demo-5.json", "--demo"])

    def test_real_league_resumes_live_file(self):
        touch(self.runs / "live-12.json", 1000)
        touch(self.runs / "demo-5.json", 2000)
        self.assertEqual(self.cmd(), ["py", "live.py", "--resume", "runs/live-12.json"])

    def test_options_pass_through(self):
        self.assertEqual(self.cmd(demo=True, week_seconds=5.0, voice="off"),
                         ["py", "live.py", "--demo", "--week-seconds", "5", "--voice", "off"])
        self.assertEqual(self.cmd(demo=True, week_seconds=2.5)[-2:], ["--week-seconds", "2.5"])

    def test_dashboard_command(self):
        self.assertEqual(supervisor.dashboard_command("py"), ["py", "dashboard.py"])
        self.assertEqual(supervisor.dashboard_command("py", 9000), ["py", "dashboard.py", "--port", "9000"])


class BackoffTests(unittest.TestCase):
    def test_sequence(self):
        self.assertEqual([supervisor.backoff_delay(n) for n in range(0, 7)], [0, 10, 30, 120, 300, 300, 300])


class FakeProc:
    count = 0

    def __init__(self, cmd, **kw):
        FakeProc.count += 1
        self.cmd, self.kw, self.pid, self.returncode = cmd, kw, 1000 + FakeProc.count, None

    def poll(self):
        return self.returncode


class SupervisorLoopTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.runs = Path(self.tmp.name)
        self.started = []
        self.lines = []

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, port_busy=False):
        def popen(cmd, **kw):
            p = FakeProc(cmd, **kw)
            self.started.append(p)
            return p
        args = argparse.Namespace(demo=True, week_seconds=5.0, voice="off")
        return supervisor.Supervisor(args, popen=popen, port_check=lambda: port_busy,
                                     runs_dir=self.runs, out=self.lines.append)

    def test_starts_both_and_logs(self):
        sup = self.make()
        sup.check(0)
        names = [p.cmd[1] for p in self.started]
        self.assertEqual(names, ["dashboard.py", "live.py"])
        self.assertIn("--demo", self.started[1].cmd)
        self.assertTrue((self.runs / "supervisor-live.log").exists())
        self.assertIn("started live", (self.runs / "supervisor.log").read_text(encoding="utf-8"))

    def test_no_second_dashboard_when_port_busy(self):
        sup = self.make(port_busy=True)
        sup.check(0)
        sup.check(30)
        self.assertEqual([p.cmd[1] for p in self.started], ["live.py"])
        self.assertEqual(sum("already serving" in line for line in self.lines), 1)

    def test_restart_resumes_newest_match_with_backoff(self):
        sup = self.make(port_busy=True)
        sup.check(0)
        self.assertNotIn("--resume", self.started[0].cmd)       # first start: nothing to resume
        touch(self.runs / "demo-9.json", 1000)                  # live.py saved its first week
        self.started[0].returncode = 1
        sup.check(30)                                           # exit noticed, 10 s back-off
        self.assertEqual(len(self.started), 1)
        self.assertIn("exited with code 1", self.lines[-1])
        self.assertEqual(sup.next_wake(31, 30), 40)
        sup.check(40)
        self.assertEqual(len(self.started), 2)
        self.assertEqual(self.started[1].cmd[2], "--resume")
        self.assertTrue(self.started[1].cmd[3].endswith("demo-9.json"))
        self.started[1].returncode = 2                          # crashes again quickly: 30 s
        sup.check(50)
        self.assertEqual(sup.live.restart_at, 80)
        sup.check(79)
        self.assertEqual(len(self.started), 2)
        sup.check(80)
        self.assertEqual(len(self.started), 3)

    def test_long_run_resets_backoff(self):
        sup = self.make(port_busy=True)
        sup.live.failures = 4
        sup.check(0)
        self.started[0].returncode = 0
        sup.check(supervisor.STABLE_SECONDS + 5)
        self.assertEqual(sup.live.failures, 1)
        self.assertEqual(sup.live.restart_at, supervisor.STABLE_SECONDS + 5 + 10)


class CheckOptionTests(unittest.TestCase):
    def test_check_prints_and_starts_nothing(self):
        with mock.patch("supervisor.port_in_use", return_value=True), \
                mock.patch("supervisor.subprocess.Popen") as popen, \
                mock.patch("builtins.print") as out:
            supervisor.main(["--check", "--demo", "--week-seconds", "5"])
        popen.assert_not_called()
        text = "\n".join(str(c.args[0]) for c in out.call_args_list)
        self.assertIn("already serving", text)
        self.assertIn("live.py", text)
        self.assertIn("--demo", text)


if __name__ == "__main__":
    unittest.main()
