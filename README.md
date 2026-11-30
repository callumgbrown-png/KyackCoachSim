# KyackCoachSim

A sprint kayak club management game. A Claude coach and a Codex coach each run a club against six
clubs that follow fixed rules. Python 3.12, standard library only.

**It is a game model. It has not been checked against real training, health or race data.**

## Current state

- Weekly turns: 52 per season from October, with a British-style racing season (K1 selection in
  April, crew selection at the end of May, National Championships in early September).
- 8 clubs with 20 paddlers each (10 men, 10 women). No transfers.
- Men's and women's K1, K2 and K4 races, with heats, a semi-final and a final.
- Senior and junior (under 18) national places, 2 per event, with a performance standard.
- Coaches write structured workouts and a weekly plan for each paddler.
- Load uses Banister TRIMP, with daily fitness, fatigue and form. Injury rates per training hour
  come from published kayak data.
- `monitoring.py` (what a real coach can observe) is written but **not connected yet**.
  Coaches currently see exact skill scores.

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
(by default `claude-opus-5-5` for Claude and `gpt-6-astra` for Codex; change with `--claude-model` and
`--codex-model`). Giving a model when resuming switches it from that week on, and the change is logged. Each week the console shows a one-line summary
per AI club, and `runs/<match>-weekly.md` gets a short weekly report (decisions, training, health,
race results, league position, money). A full match has not been run yet, and the
live coaches have not been tried with the weekly format. Each match saves to `runs/` and writes an HTML report there.

## Where the numbers come from

| Part | Source |
|---|---|
| TRIMP formula, heart-rate reserve zones 1-5, 1.25 and 1.5 load-spike levels | The author's Kayak Coaching Toolkit |
| Injury rate per training hour and injury sites | Gao et al. 2025 |
| Club-level K1 500 and 1000 times | Wang & Zhao 2023 |
| Max heart rate spread | Zenodo open kayak test data (Donne et al. 2024) |
| Code-run clubs' weekly training volume | Matzka et al. 2022 |
| Selection pattern (K1 in April, crews in late May) | Paddle UK 2025 junior selection policy |
| Using spike levels for injury risk, performance standards, points, money, skill gains, weather | Game assumptions |

See [docs/research.md](docs/research.md) for the details and [docs/realism-plan.md](docs/realism-plan.md)
for what comes next.

The two coaches get the same rules and the same kind of information. They run in an empty folder with
tools switched off. This is not a proven sandbox.

`REALISM_PROMPT.md` is a prompt for making the model more realistic.
