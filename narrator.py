"""Text-to-speech for the stream commentary.

Two engines:
- "edge:<voice>" (default "edge:en-US-BrianMultilingualNeural", a natural, upbeat male voice): Microsoft's neural
  Read Aloud voices through the edge-tts package (pip install edge-tts). Free, needs internet, and
  uses an unofficial endpoint that could change; if it fails, the Windows voice is used instead.
- A Windows voice name (e.g. "Microsoft David Desktop"): the voices built into Windows
  (System.Speech), offline. The texts and file names travel in a JSON file named by an environment
  variable, never inside the command line, so commentary text cannot inject commands.

synthesize(items, voice) takes [{"text", "stem"}] (stem = output path without extension) and returns
the list of files written (.mp3 for edge, .wav for Windows), or None (captions only).

  python narrator.py --list          show the voices
  python narrator.py --say "Hello"   write runs/live/audio/test.(mp3|wav)
"""
import argparse
import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_VOICE = "edge:en-US-BrianMultilingualNeural"
WINDOWS_VOICE = "Microsoft David Desktop"
EDGE_RATE = "+6%"          # a touch brisker than normal speech, like a race commentator
WINDOWS_RATE = 1
EDGE_PARALLEL = 4          # clips made at the same time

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


def _ok(path):
    return Path(path).exists() and Path(path).stat().st_size > 1000


def _edge(items, voice):
    try:
        import edge_tts
    except ImportError:
        return None

    async def one(sem, item):
        async with sem:
            out = f"{item['stem']}.mp3"
            await edge_tts.Communicate(str(item["text"])[:1500], voice, rate=EDGE_RATE).save(out)
            return out

    async def run_all():
        sem = asyncio.Semaphore(EDGE_PARALLEL)
        return await asyncio.gather(*(one(sem, i) for i in items))

    try:
        files = asyncio.run(asyncio.wait_for(run_all(), timeout=120))
    except Exception:          # network trouble, endpoint changed: fall back to Windows voices
        return None
    return files if all(_ok(f) for f in files) else None


def _windows(items, voice, timeout=300):
    if sys.platform != "win32":
        return None
    files = [f"{i['stem']}.wav" for i in items]
    with tempfile.TemporaryDirectory() as box:
        jobs = Path(box) / "jobs.json"
        jobs.write_text(json.dumps([{"text": str(i["text"])[:1500], "file": f} for i, f in zip(items, files)]),
                        encoding="utf-8")
        env = {**os.environ, "KCS_TTS_JOBS": str(jobs), "KCS_TTS_VOICE": voice or "",
               "KCS_TTS_RATE": str(WINDOWS_RATE)}
        try:
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "-"], input=SCRIPT,
                           text=True, capture_output=True, env=env, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired):
            return None
    return files if all(_ok(f) for f in files) else None


def synthesize(items, voice=DEFAULT_VOICE):
    """Speak each {"text", "stem"} item to a file. Returns the files written, or None."""
    if not items or not voice or voice == "off":
        return None
    if voice.startswith("edge:"):
        return _edge(items, voice[5:]) or _windows(items, WINDOWS_VOICE)
    return _windows(items, voice)


def voices():
    out = []
    try:
        import edge_tts
        out += ["edge:" + v["ShortName"] for v in asyncio.run(edge_tts.list_voices())
                if v["Locale"].startswith("en-")]
    except Exception:
        pass
    if sys.platform == "win32":
        res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              "Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis."
                              "SpeechSynthesizer).GetInstalledVoices() | % { $_.VoiceInfo.Name }"],
                             text=True, capture_output=True, timeout=60)
        out += [v.strip() for v in res.stdout.splitlines() if v.strip()]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--say")
    ap.add_argument("--voice", default=DEFAULT_VOICE)
    args = ap.parse_args()
    if args.list:
        print("\n".join(voices()) or "No voices found.")
    if args.say:
        stem = Path(__file__).parent / "runs" / "live" / "audio" / "test"
        stem.parent.mkdir(parents=True, exist_ok=True)
        print(synthesize([{"text": args.say, "stem": str(stem)}], args.voice) or "failed")


if __name__ == "__main__":
    main()
