# Running the league 24/7 and streaming it to YouTube

Three programs run side by side:

| Program | What it does |
|---|---|
| `python live.py` | Plays the league week after week, season after season. When a coach hits a usage limit it waits (until the "try again at" time, or with back-off) and retries the same week, so no coach loses a week. Writes `runs/live/state.json` and `status.json` after every week. |
| `python dashboard.py` | Serves the stream page on this computer only, at `http://127.0.0.1:8765`. Only the page and the two live files are reachable. |
| OBS Studio | Captures the page and sends it to YouTube. |

## The stream page

`dashboard.html` is a 1920 x 1080 page:

- A **3D blocky lake** (three.js from cdnjs, so the computer needs internet): 9 buoyed lanes, a
  clubhouse, a grandstand, blocky trees and blocky kayaks with paddlers in each club's colour.
  Between regattas the clubs train on the lake. After a regatta, every final is replayed. The
  boats finish in the real order, and the clock and result board show the real times (the replay
  is sped up so the winner takes 16 seconds).
- The league table, with Claude's and Codex's clubs marked.
- A card for each AI coach: place, points, medals and training hours, plus its latest reasoning,
  press statement and dilemma choice.
- A points-race chart, and a news ticker that also shows what the learning rival clubs tried.
- A status pill: the coaches are thinking, a coach is waiting for a usage limit, or a season break.

The coaches never see this page.

## Voice-over (free)

- `commentary.py` writes the lines from each week's events, with no AI calls. Each week has an intro
  and what's next, both AI clubs' places, their press statements (or the first sentence of their
  reasoning) and dilemma choices, their injuries, and one rival club's blunder. Each final gets an
  intro and a result line.
- `narrator.py` speaks them. The default is a natural, upbeat neural voice, `edge:en-US-BrianMultilingualNeural`,
  using Microsoft's Edge Read Aloud voices through the `edge-tts` package (`pip install edge-tts`).
  It's free, needs internet, and uses an unofficial endpoint that Microsoft could change or block.
  If it fails, the narrator switches to the robotic but offline voices built into Windows.
  `python narrator.py --list` shows all voices. Choose one with
  `python live.py --voice edge:en-IE-ConnorNeural` (Irish) or `--voice "Microsoft David Desktop"`
  (offline), or use `--voice off` for no commentary.
- `live.py` writes the clips to `runs/live/audio` and lists them in `runs/live/voice.json`. Old week
  clips are deleted, and race clips are kept until the next meet.
- The page plays each week's lines once, in order, and says each final's lines when its 3D replay
  starts and finishes (the first replay only). Every line is also shown as a caption over the lake.
  Without speech (not Windows) it shows captions only.
- In OBS, tick "Control audio via OBS" on the Browser source so the commentary goes into the stream.
  In a normal browser, click "Click to turn the commentary on" once, because browsers block sound
  until you click.

## Music and sound effects (free, no files)

The page makes all of its music and effects itself with the Web Audio API, so there are no audio files
and nothing to license:

- **Music:** an original generative chiptune. While the clubs train it's a calm I-vi-IV-V loop at
  92 bpm. During race replays it switches to a faster, driving loop at 136 bpm. It drops to a third
  of its volume whenever the commentator speaks.
- **Effects:** a start horn when a replay begins, paddle splashes while the boats race, a crowd roar,
  applause and a finish bell at the line, and a soft chime each new week.
- **Options** go on the page address: `?music=0` or `?sfx=0` switch them off, and `?musicvol=0.12`
  or `?sfxvol=0.5` set the levels, for example `http://127.0.0.1:8765/?musicvol=0.08`.
- OBS captures them with the voice when "Control audio via OBS" is ticked. A normal browser may need
  one click on "Click to turn the sound on".

## Start it

Open two terminals in the project folder.

```powershell
python dashboard.py
```

```powershell
python live.py --resume runs/match-42-2.json
```

`live.py` without `--resume` starts a new long match of 99 seasons. `--week-seconds 180` (the
default) is the shortest time a week stays on screen. To test the page without any AI calls:

```powershell
python live.py --demo --week-seconds 5
```

## Keep it running

Instead of two terminals, one command starts both programs and restarts them if they stop:

```powershell
.\start_stream.ps1
```

This runs `python supervisor.py` from the project folder. Options are passed on to `live.py`:
`--demo`, `--week-seconds` and `--voice`, for example `.\start_stream.ps1 --demo --week-seconds 5`.
`python supervisor.py --check` shows what it would run and starts nothing. Ctrl+C stops both programs.

- **What it restarts:** it checks every 30 seconds. If `dashboard.py` or `live.py` has stopped, it
  starts it again. `live.py` always carries on the most recent match: the newest `runs/live-*.json`
  (by modification time) with `--resume`, so a crash never starts a new league. Only when there is no
  `live-*.json` at all does it start a new one. With `--demo` it uses the newest `runs/demo-*.json`
  instead, so a demo never carries on a real-AI match.
- **Back-off:** if a program keeps crashing, it waits 10 s, then 30 s, then 2 minutes, then 5 minutes
  between restarts. A program that ran for 10 minutes or more before stopping starts the count again.
- **One page server:** if something is already serving `http://127.0.0.1:8765` (a dashboard you
  started yourself), it does not start a second one.
- **Logs** (appended, in `runs/`): `supervisor.log` has each start, stop and restart with the time
  and exit code. `supervisor-dashboard.log` and `supervisor-live.log` hold each program's own output.

**Optional: start it when you log on.** `start_stream.ps1` ends with commented-out lines that register
it with Windows Task Scheduler (`Register-ScheduledTask`, at log-on, as you, no admin rights). Nothing
is registered until you run those lines yourself. The same file shows how to check and remove the task.

**Keep the PC awake.** The supervisor cannot stop Windows sleeping. In Settings, System, Power, set
"When plugged in, put my device to sleep after" to Never (and the screen can turn off, but the PC must
not sleep). A log-on task only runs after you log on, so after a Windows update restart you need to
log on again (or set up automatic log-on yourself).

## OBS and YouTube (you do these steps; never paste your stream key into chat)

1. Install OBS Studio from obsproject.com.
2. In OBS, go to Settings, then Video, and set Base and Output resolution to 1920x1080 at 30 FPS.
3. Under Sources, click +, then Browser. Set the URL to `http://127.0.0.1:8765`, the width to 1920
   and the height to 1080. Tick "Control audio via OBS" (for the commentary) and "Refresh browser when
   scene becomes active".
4. In YouTube Studio, click Create, then Go live, then Stream. Copy the stream key.
5. In OBS, go to Settings, then Stream: choose the YouTube service and either connect your account or
   paste the key there.
6. Click Start Streaming. In YouTube Studio, set the stream to unlisted first and check it.

## Things to know before running 24/7

- **Models:** new matches use small, cheap models by default (`claude-haiku-5-5` and `gpt-6-luna`).
  Change them with `--claude-model` and `--codex-model`.
- **Allowances:** every week costs one Claude call and one Codex call on your own plans. 24/7 play
  will reach usage limits, and the page then shows "waiting until hh:mm". With `--week-seconds 600`
  (one week every 10 minutes, about 144 weeks a day) the limits are reached later.
- **The computer must stay on**: set Windows power settings to never sleep while plugged in. The
  app's keep-awake only lasts while a session is active.
- **Restart after a crash or reboot**: `python live.py --resume runs/<match>.json` carries on from the
  last saved week.
- **Weekly reports and the HTML report** are written as usual next to the match file in `runs/`.
