# KyackCoachSim

A sprint kayak club management game. A Claude coach and a Codex coach each run a club against six
clubs that follow fixed rules. Python 3.12, standard library only.

**It is a game model. It has not been checked against real training, health or race data.**

## Current state

- Weekly turns: 52 per season from October, with a British-style racing season (K1 selection in
  April, crew selection at the end of May, National Championships in early September).
- 8 clubs with 20 paddlers each (10 men, 10 women). No transfers.
- Men's and women's K1, K2 and K4 races, with heats, a semi-final and a final.
- Senior and junior (under 18) national places, 2 per event, with a performance standard (senior
  within 10% of the elite time, junior within 18%).
- Coaches write structured workouts and a weekly plan for each paddler, and can order time trials
  and strength tests.

What is more realistic now (the realism modules are connected to the engine):

- **Hidden bodies.** Each paddler has hidden physiology: aerobic power (CP), anaerobic capacity (W'),
  peak power, technique (propulsive efficiency) and body mass, plus hidden traits (how fast they
  respond, recover and detrain). The old 0-100 skills are gone.
- **Training drives adaptation**, not the calendar. Each week's dose pulls each capacity towards the
  level that dose supports; too little and it fades. The young adapt faster; ceilings fall after 30.
- **Races are timed by a power and drag model.** Fitness-fatigue balance (so a taper helps), day form,
  morale, crew cohesion, weather and boats all change the time. Winning men's K1 500 times are about
  100-105 s.
- **Real lives.** Each paddler has a school, university or work timetable and exam weeks. Sessions
  in busy slots are missed; tired, low-trust or exam-week paddlers skip more.
- **Health.** Niggles (shown only as soreness), injuries with site restrictions and a gradual return,
  and illness that rises with load, monotony, winter and exams.
- **Coaches see measurements only**: session logs with RPE and measured heart-rate TRIMP, wellness,
  morning heart rate, staff technique ratings and the tests they order. No true fitness, fatigue or
  morale. The rule-based clubs read the same measurements.

Still a game model: the whole game has not been calibrated against real seasons yet (see
[docs/still-unrealistic.md](docs/still-unrealistic.md)).

## Run it

Try it with no AI calls (simple rules play both AI seats):

```powershell
python run.py --demo
```

Run the tests:

```powershell
python -m unittest -q test_sim
```

A real match (`python run.py`) needs the `claude` and `codex` command line tools, signed in, and uses
your allowance on both: one season is 52 calls per AI. Each match records the exact model for each AI
(by default the small, cheap models `claude-haiku-5-5` for Claude and `gpt-6-luna` for Codex, so 24/7
play stays affordable; change with `--claude-model` and `--codex-model`). Giving a model when resuming switches it from that week on, and the change is logged. Each week the console shows a one-line summary
per AI club, and `runs/<match>-weekly.md` gets a short weekly report (decisions, training, health,
race results, league position, money). A full match has not been run yet, and the
live coaches have not been tried with the weekly format. Each match saves to `runs/` and writes an HTML report there.

Live stream: `python live.py` plays 24/7 (it waits out usage limits instead of stopping) and
`python dashboard.py` serves a 1920x1080 stream page with a 3D blocky lake that replays each final,
with free spoken commentary (a natural neural voice via edge-tts, or Windows voices offline) and captions.
See [docs/streaming.md](docs/streaming.md) for OBS and YouTube.

## Where the numbers come from

| Part | Source |
|---|---|
| TRIMP formula, heart-rate reserve zones 1-5, 1.25 and 1.5 load-spike levels | The author's Kayak Coaching Toolkit |
| Injury rate per training hour and injury sites | Gao et al. 2025 |
| Club-level K1 500 and 1000 times | Wang & Zhao 2023 |
| Max heart rate spread | Zenodo open kayak test data (Donne et al. 2024) |
| Code-run clubs' weekly training volume | Matzka et al. 2022 |
| Selection pattern (K1 in April, crews in late May) | Paddle UK 2025 junior selection policy |
| Athlete body size, heart rates, test noise, adaptation and race-model constants | Published papers, lab data and fitted values: see [docs/constants.md](docs/constants.md) |
| Using spike levels for injury risk, performance standards, potential mapping, points, money, weather | Game assumptions |

See [docs/research.md](docs/research.md) for the details and [docs/realism-plan.md](docs/realism-plan.md)
for what comes next.

The two coaches get the same rules and the same kind of information. They run in an empty folder with
tools switched off. This is not a proven sandbox.

`REALISM_PROMPT.md` is a prompt for making the model more realistic.
