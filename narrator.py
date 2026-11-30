"""Free, offline text-to-speech for the stream: the speech voices built into Windows (System.Speech).

synthesize(items, voice) writes one WAV file per {"text", "file"} item in a single PowerShell call.
The texts and file names travel in a JSON file named by an environment variable, never inside the
command line, so commentary text cannot inject commands. On other systems, or if speech fails, it
returns False and the stream shows captions only.

  python narrator.py --list          show the installed voices
  python narrator.py --say "Hello"   write runs/live/audio/test.wav
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_VOICE = "Microsoft David Desktop"
RATE = 1                   # -10 (slow) to 10 (fast); 1 is a brisk commentator pace

SCRIPT = r"""
Add-Type -AssemblyName System.Speech
$items = Get-Content -Raw -Encoding UTF8 $env:KCS_TTS_JOBS | ConvertFrom-Json
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
if ($env:KCS_TTS_VOICE) { try { $s.SelectVoice($env:KCS_TTS_VOICE) } catch { } }
$s.Rate = [int]$env:KCS_TTS_RATE
foreach ($i in $items) { $s.SetOutputToWaveFile($i.file); $s.Speak($i.text) }
$s.SetOutputToNull()
$s.Dispose()
"""


def available():
    return sys.platform == "win32"


def synthesize(items, voice=DEFAULT_VOICE, rate=RATE, timeout=300):
    """items: [{"text": str, "file": absolute path}]. Returns True if every file was written."""
    if not items or not available():
        return False
    with tempfile.TemporaryDirectory() as box:
        jobs = Path(box) / "jobs.json"
        jobs.write_text(json.dumps([{"text": str(i["text"])[:1500], "file": str(i["file"])} for i in items]),
                        encoding="utf-8")
        env = {**os.environ, "KCS_TTS_JOBS": str(jobs), "KCS_TTS_VOICE": voice or "", "KCS_TTS_RATE": str(int(rate))}
        try:
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"], input=SCRIPT,
                           text=True, capture_output=True, env=env, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return False
    return all(Path(i["file"]).exists() and Path(i["file"]).stat().st_size > 1000 for i in items)


def voices():
    if not available():
        return []
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                          "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer)"
                          ".GetInstalledVoices() | % { $_.VoiceInfo.Name }"],
                         text=True, capture_output=True, timeout=60)
    return [v.strip() for v in out.stdout.splitlines() if v.strip()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--say")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    args = ap.parse_args()
    if args.list:
        print("\n".join(voices()) or "No voices found (Windows only).")
    if args.say:
        out = Path(__file__).parent / "runs" / "live" / "audio" / "test.wav"
        out.parent.mkdir(parents=True, exist_ok=True)
        print("written" if synthesize([{"text": args.say, "file": str(out)}], args.voice) else "failed", out)


if __name__ == "__main__":
    main()
