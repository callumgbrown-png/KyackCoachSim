# KyackCoachSim

A sprint kayak club management game. A Claude coach and a Codex coach each run a club against six
clubs that follow fixed rules. Python 3.12, standard library only.

**It is a game model. It has not been checked against real training, health or race data.**

## Current state

- Monthly turns. Weekly turns and a British-style calendar are planned, not built.
- 8 clubs with 20 paddlers each (10 men, 10 women). No transfers.
- Men's and women's K1, K2 and K4 races, with heats, a semi-final and a final.
- April national team trials with 2 boat places per event.
- Coaches write structured workouts and a weekly plan for each paddler.
- Load uses Banister TRIMP, with daily fitness, fatigue and form.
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
your allowance on both. A full match has not been run yet, and the live coaches have not been tried
with the current workout format. Each match saves to `runs/` and writes an HTML report there.

## Where the numbers come from

| Part | Source |
|---|---|
| TRIMP formula, heart-rate reserve zones 1-5, 1.25 and 1.5 load-spike levels | The author's Kayak Coaching Toolkit |
| Using those spike levels to set injury risk; counting sprints as 95% of heart-rate reserve | Game assumption |
| Calendar, trials format, 2 national places, race progression, points, money | Game rules |
| Skill gains, fatigue, injuries, weather, race times | Game assumptions |

The two coaches get the same rules and the same kind of information. They run in an empty folder with
tools switched off. This is not a proven sandbox.

`REALISM_PROMPT.md` is a prompt for making the model more realistic.
