"""Keep the live stream running 24/7: start dashboard.py and live.py and restart them if they stop.

  python supervisor.py                         stream page + league (resumes the newest runs/live-*.json)
  python supervisor.py --demo --week-seconds 5 no AI calls (resumes the newest runs/demo-*.json)
  python supervisor.py --check                 print what it would run, then exit

Every 30 seconds it checks both programs. One that has exited is started again; live.py always
RESUMES the most recent match (newest match file by modification time) with --resume, so a crash or
restart never starts a new league. If a program keeps crashing, the restarts slow down (10 s, 30 s,
2 min, then every 5 min). If something is already serving http://127.0.0.1:8765 (another
dashboard), no second dashboard is started. Ctrl+C stops both programs.

Logs (appended): runs/supervisor.log (starts, exits with exit codes, restarts),
runs/supervisor-dashboard.log and runs/supervisor-live.log (each program's own output).
"""
import argparse
import os
import signal
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
RUNS = HERE / "runs"
PORT = 8765
CHECK_SECONDS = 30
BACKOFF = [10, 30, 120, 300]   # seconds before restart after 1, 2, 3, 4+ crashes in a row
STABLE_SECONDS = 600           # a program that ran this long before exiting starts the count again
STOP_SECONDS = 15              # how long a program gets to stop on Ctrl+C before it is killed


def backoff_delay(failures):
    """Seconds to wait before a restart, after `failures` exits in a row (1 = first exit)."""
    if failures <= 0:
        return 0
    return BACKOFF[min(failures, len(BACKOFF)) - 1]


def find_resume(runs_dir, demo=False):
    """The match file to carry on: the newest live-*.json (demo-*.json with --demo), or None.

    Demo runs only resume demo matches, so a --demo supervisor never carries on a real-AI match."""
    files = [p for p in Path(runs_dir).glob(("demo" if demo else "live") + "-*.json") if p.is_file()]
    return max(files, key=lambda p: p.stat().st_mtime) if files else None


def live_command(python, runs_dir, demo=False, week_seconds=None, voice=None, project=HERE):
    """The command line for live.py: --resume the newest match if there is one, else a new league."""
    cmd = [python, "live.py"]
    match = find_resume(runs_dir, demo)
    if match is not None:
        try:
            match = match.resolve().relative_to(Path(project).resolve())
        except ValueError:
            pass
        cmd += ["--resume", match.as_posix()]
    if demo:
        cmd.append("--demo")
    if week_seconds is not None:
        cmd += ["--week-seconds", f"{week_seconds:g}"]
    if voice is not None:
        cmd += ["--voice", voice]
    return cmd


def dashboard_command(python, port=PORT):
    cmd = [python, "dashboard.py"]
    if port != PORT:
        cmd += ["--port", str(port)]
    return cmd


def port_in_use(port=PORT, host="127.0.0.1"):
    """True when something on this computer is already accepting connections on the port."""
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


class Child:
    """One supervised program: its command builder, process, log file and crash count."""

    def __init__(self, name, build, log_path, popen=subprocess.Popen):
        self.name, self.build, self.log_path, self.popen = name, build, Path(log_path), popen
        self.proc = None
        self.started = 0.0
        self.failures = 0
        self.restart_at = 0.0      # monotonic time the next start is allowed

    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, log, now):
        cmd = self.build()
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        out = open(self.log_path, "a", encoding="utf-8", errors="replace")
        out.write(f"\n===== {stamp()} supervisor started: {' '.join(cmd)}\n")
        out.flush()
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
        try:
            self.proc = self.popen(cmd, cwd=str(HERE), stdout=out, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, env=env, creationflags=flags)
        finally:
            out.close()            # the child keeps its own handle
        self.started = now
        log(f"started {self.name} (pid {self.proc.pid}): {' '.join(cmd)}")

    def exited(self, log, now):
        """Record an exit: count the crash and schedule the restart with back-off."""
        code = self.proc.returncode
        ran = now - self.started
        self.failures = 1 if ran >= STABLE_SECONDS else self.failures + 1
        delay = backoff_delay(self.failures)
        self.restart_at = now + delay
        self.proc = None
        log(f"{self.name} exited with code {code} after {ran:.0f} s "
            f"(exit {self.failures} in a row); restarting in {delay} s")

    def stop(self, log):
        if not self.running():
            return
        log(f"stopping {self.name} (pid {self.proc.pid})")
        try:
            if os.name == "nt":
                self.proc.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                self.proc.send_signal(signal.SIGINT)
            self.proc.wait(STOP_SECONDS)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            self.proc.kill()
            self.proc.wait()
        log(f"{self.name} stopped (code {self.proc.returncode})")


def stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Supervisor:
    def __init__(self, args, popen=subprocess.Popen, port_check=port_in_use, runs_dir=RUNS, out=print):
        self.args, self.port_check, self.runs_dir, self.out = args, port_check, Path(runs_dir), out
        py = sys.executable
        self.dashboard = Child("dashboard", lambda: dashboard_command(py),
                               self.runs_dir / "supervisor-dashboard.log", popen)
        self.live = Child("live", lambda: live_command(py, self.runs_dir, args.demo, args.week_seconds,
                                                       args.voice), self.runs_dir / "supervisor-live.log", popen)
        self.external_dashboard = None    # last port check result, to log changes only

    def log(self, message):
        line = f"{stamp()} {message}"
        self.out(line)
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        with open(self.runs_dir / "supervisor.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def check(self, now):
        """One check: note exits, then start whatever is down and due."""
        for child in (self.dashboard, self.live):
            if child.proc is not None and child.proc.poll() is not None:
                child.exited(self.log, now)
        if not self.dashboard.running() and now >= self.dashboard.restart_at:
            busy = self.port_check()
            if busy != self.external_dashboard:
                if busy:
                    self.log(f"port {PORT} is already serving: not starting a second dashboard")
                self.external_dashboard = busy
            if not busy:
                self.dashboard.start(self.log, now)
        if not self.live.running() and now >= self.live.restart_at:
            self.live.start(self.log, now)

    def next_wake(self, now, last_check):
        """Monotonic time of the next check: every CHECK_SECONDS, sooner when a restart is due."""
        due = [c.restart_at for c in (self.dashboard, self.live)
               if c.proc is None and c.restart_at > last_check]
        return min([last_check + CHECK_SECONDS] + due)

    def run(self):
        self.log("supervisor started" + (" (demo)" if self.args.demo else ""))
        last = time.monotonic()
        try:
            self.check(last)
            while True:
                time.sleep(1)
                now = time.monotonic()
                if now >= self.next_wake(now, last):
                    last = now
                    self.check(now)
        except KeyboardInterrupt:
            self.log("Ctrl+C: stopping")
        finally:
            for child in (self.live, self.dashboard):
                child.stop(self.log)
            self.log("supervisor stopped")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="pass --demo to live.py (no AI calls)")
    ap.add_argument("--week-seconds", type=float, help="pass --week-seconds to live.py")
    ap.add_argument("--voice", help="pass --voice to live.py")
    ap.add_argument("--check", action="store_true", help="print what would run, then exit")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.check:
        py = sys.executable
        busy = port_in_use()
        print("dashboard: " + (f"not started, port {PORT} is already serving" if busy
                               else " ".join(dashboard_command(py))))
        print("live:      " + " ".join(live_command(py, RUNS, args.demo, args.week_seconds, args.voice)))
        print(f"logs:      runs/supervisor.log, runs/supervisor-dashboard.log, runs/supervisor-live.log")
        print(f"checks every {CHECK_SECONDS} s; restart back-off {', '.join(f'{s} s' for s in BACKOFF)}")
        return
    Supervisor(args).run()


if __name__ == "__main__":
    main()
