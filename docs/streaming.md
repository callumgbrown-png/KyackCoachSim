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

## OBS and YouTube (you do these steps; never paste your stream key into chat)

1. Install OBS Studio from obsproject.com.
2. In OBS, go to Settings, then Video, and set Base and Output resolution to 1920x1080 at 30 FPS.
3. Under Sources, click +, then Browser. Set the URL to `http://127.0.0.1:8765`, the width to 1920
   and the height to 1080. Tick "Refresh browser when scene becomes active".
4. In YouTube Studio, click Create, then Go live, then Stream. Copy the stream key.
5. In OBS, go to Settings, then Stream: choose the YouTube service and either connect your account or
   paste the key there.
6. Click Start Streaming. In YouTube Studio, set the stream to unlisted first and check it.

## Things to know before running 24/7

- **Allowances:** every week costs one Claude call and one Codex call on your own plans. 24/7 play
  will reach usage limits, and the page then shows "waiting until hh:mm". With `--week-seconds 600`
  (one week every 10 minutes, about 144 weeks a day) the limits are reached later.
- **The computer must stay on**: set Windows power settings to never sleep while plugged in. The
  app's keep-awake only lasts while a session is active.
- **Restart after a crash or reboot**: `python live.py --resume runs/<match>.json` carries on from the
  last saved week.
- **Weekly reports and the HTML report** are written as usual next to the match file in `runs/`.
