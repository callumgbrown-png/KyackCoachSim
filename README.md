# KyackCoachSim

A kayak club management game built around sprint racing. Three AI coaches (Claude, Codex and Gemini)
each run a club against five rival clubs run by code. Python 3.12; the game itself uses only the
standard library.

**It is a game model. It has not been checked against real training, health or race data.**

## Current state

- Weekly turns: 52 per season from October. 8 clubs with 20 paddlers each (10 men, 10 women). No
  transfers.
- Men's and women's sprint K1, K2 and K4 races. With more than 9 boats there are two heats, a
  semi-final and a final.
- Senior and junior (aged 18 or under) national places, up to 2 each per selection event, with a
  performance standard (senior within 10% of the elite time, junior within 18%, adjusted for weather).
- Coaches write structured workouts and a weekly plan for each paddler, and can order time trials
  and strength tests.

### Calendar

| Weeks | Meets |
|---|---|
| 4, 7, 11, 14, 18, 21, 24, 31, 37, 39, 42, 44 | Sprint regattas |
| 9, 29 | Marathon: K1 and K2, 12 km with 3 portages |
| 16, 40 | Wild water: K1 500 m sprint and 4 km classic |
| 27, 34 | National team selection: K1 in week 27 (April), K2 500 and K4 500 in week 34 (late May) |
| 48 | National Championships (early September), double points |
| 50 | Grand Final |

Marathon and wild water meets hold only their own events, each as a single final. Their times come
from the same physiology, plus portages (marathon) or river skill and a risk of swimming (wild water).

The top 4 clubs on season points after the Championships race the **Grand Final**. They start with
15, 10, 5 and 0 bonus points, add what they score there, and the highest total wins the season title
(a tie goes to the higher qualifier). Only their boats race.

### Racing and stories

- **Race tactics:** each boat races `steady`, `fast_start` or `late_charge`. The effect depends on the
  distance and on how many rivals start fast. A fast start also makes times swing more and tires the
  crew more. Results show each boat's tactic.
- **Club Cup:** a knockout over the weeks 7, 14 and 21 regattas. The winner gets 20 league points,
  money and reputation.
- **Athlete stories:** visible personalities can affect morale, trust or reputation. The league
  headlines also report comebacks and repeated close K1 finishes (rivalries).
- **Surprises:** some weeks without a meet bring a league-wide event (such as a storm or a grant), or
  a breakthrough or slump for the athlete in the same squad place at every club.
- **Call-outs:** a coach can challenge a rival (`challenge`). Whoever scores more at the next meet
  takes up to 600 from the other and gains reputation; the loser loses some. A draw moves nothing, and
  at the Grand Final both clubs must have qualified.
- **Predictions:** a coach can name the next meet's top scorer (`prediction`). A correct pick adds
  reputation. Picks stay private until judged; the records are public.
- **Trash talk:** `reply_to` aims that week's press statement at one rival, who is shown it the next
  week. The coaches are told to keep it sporting. All press statements are public.

### The model

- **Hidden bodies.** Each paddler has hidden physiology: aerobic power (CP), anaerobic capacity (W'),
  peak power, technique (propulsive efficiency) and body mass, plus hidden traits (how fast they
  respond, recover and detrain).
- **Training drives adaptation**, not the calendar. Each week's dose pulls each capacity towards the
  level that dose supports; too little and it fades. The young adapt faster; ceilings fall after 30.
- **Races are timed by a power and drag model.** Fitness-fatigue balance (so a taper helps), day form,
  morale, crew cohesion, weather, boats and tactics can change the time. In three one-season demo
  matches, winning men's K1 500 times were about 100-112 s.
- **Real lives.** Each paddler has a school, university or work timetable and exam weeks. Sessions
  in busy slots can be moved or missed; tired, low-trust or exam-week paddlers skip more.
- **Health.** Niggles (shown only as soreness), injuries with site restrictions and a gradual return,
  and illness that rises with load, monotony, winter and exams.
- **Coaches see measurements, not true values**: session logs with RPE and measured heart-rate TRIMP,
  wellness, morning heart rate, staff technique ratings and the tests they order. No true fitness,
  fatigue or morale. The rival clubs read the same measurements.

### Rival clubs

The five rivals follow rules set by a personality. In a match they also learn in a simple way,
adjusting training volume and taper from their own results, and make deliberate mistakes. Most have
racing habits a coach can learn to counter. They do not use call-outs, predictions or `reply_to`.
To give the AI coaches a contest, a game assumption cuts their training volume to 60% before the
learned adjustment.

Still a game model: the whole game has not been calibrated against real seasons yet (see
[docs/still-unrealistic.md](docs/still-unrealistic.md)).

## Run it

Try it with no AI calls (simple rules play all three AI seats):

```powershell
python run.py --demo
```

Run the main tests:

```powershell
python -m unittest -q test_sim test_disciplines
```

A real match (`python run.py`) needs the `claude` and `codex` command line tools, signed in, and a
Gemini API key in the `GEMINI_API_KEY` environment variable. It uses your allowance on all three: one
season is 52 weekly turns per AI, plus any retries. Each match records the model for each AI. The
defaults are small, cheap models: `claude-haiku-5-5`, `gpt-6-luna` and `gemini-3.5-flash-lite`.
Change them with `--claude-model`, `--codex-model` and `--gemini-model`. Giving a model when resuming
switches it from that week on, and the change is logged. If a coach fails twice, `run.py` stops
without playing the week, so it can be resumed.

Each week the console shows a summary of the AI clubs, and `runs/<match>-weekly.md` gets a short
weekly report. Each match saves to `runs/` and writes an HTML report there. A full match with the
real AI coaches has not been run yet.

**Old saves:** resuming rebuilds the match by replaying the logged AI decisions through the current
code. It is exact only with the code that recorded it. After rule changes, an old match cannot be
resumed faithfully: its results and standings can differ from what was originally played.

Live stream: `python live.py` plays 24/7 (after a coach failure it waits and retries the week) and
`python dashboard.py` serves a 1920x1080 stream page with a 3D lake that replays finals, with
captions and free spoken commentary (a neural voice via edge-tts, an optional package, or Windows
voices offline). The page needs internet to load three.js. A separate marathon or wild water 3D
venue is not finished: the page uses stand-in replays, and the work in `river/` is still in progress.
See [docs/streaming.md](docs/streaming.md) for OBS and YouTube.

## Where the numbers come from

| Part | Source |
|---|---|
| TRIMP formula, heart-rate reserve zones 1-5, 1.25 and 1.5 load-spike levels | The author's Kayak Coaching Toolkit |
| Injury rate per training hour and injury sites | Gao et al. 2025 |
| Club-level K1 500 and 1000 times | Wang & Zhao 2023 |
| Max heart rate spread | Zenodo open kayak test data (Donne et al. 2024) |
| Basis for rival clubs' weekly training plans (before the game's volume changes) | Matzka et al. 2022 |
| Selection pattern (K1 in April, crews in late May) | Paddle UK 2025 junior selection policy |
| Athlete body size, heart rates, test noise, adaptation and race-model constants | Published papers, lab data, fitted values and assumptions: see [docs/constants.md](docs/constants.md) |
| Other meet dates (including the Championships), points, prizes, money, weather effects, performance standards, potential mapping, using spike levels for injury risk | Game assumptions |
| Race tactics; marathon and wild water distances, portages, river skill and swims (not calibrated) | Game assumptions |
| Grand Final, Club Cup, personalities, surprises, rivalries and comebacks, call-outs, predictions | Game assumptions |
| Rival clubs' habits, learning, mistakes and 60% volume; dilemma effects | Game assumptions |
| Parts of the health, training, timetable and measurement models | Game assumptions, labelled in the code |

See [docs/research.md](docs/research.md) for the details and [docs/realism-plan.md](docs/realism-plan.md)
for what comes next.

The three coaches get the same rules and prompt, and the same kind of information. Claude and Codex
run in an empty folder with tools switched off; Gemini gets a plain API request with no tools offered.
This is not a proven sandbox.

`REALISM_PROMPT.md` is a prompt for making the model more realistic.
