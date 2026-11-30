# Code guide

This folder explains exactly what the code does, for people and AI agents who need to change it.
Start here, then read the page for the file you are working on. One turn is one week; a season is
52 weeks from early October.

| Page | Covers |
|---|---|
| [engine.md](engine.md) | `engine.py`: world state, calendar, training turn, health, measurement, racing, national team, money, seasons |
| [training.md](training.md) | `training.py` (workouts, TRIMP, fitness and fatigue, injury risk) |
| [physiology.md](physiology.md) | `physiology.py`: the race-time model (power, drag, crew, weather) |
| [adaptation.md](adaptation.md) | `adaptation.py`: how capacities follow training, age, taper |
| [health-and-life.md](health-and-life.md) | `health.py` (niggles, injuries, illness, return ramps) and `life.py` (timetables, exams, attendance) |
| [measurement.md](measurement.md) | `athletes.py` (hidden physiology of a new athlete) and `monitoring.py` (what a coach can measure) |
| [competition.md](competition.md) | `competition.py`: British competition structure. Not connected to the engine yet |
| [ai-and-bots.md](ai-and-bots.md) | `coaches.py` (the Claude and Codex coaches and their prompt), `bots.py` (rule-based clubs), `run.py` (matches) |
| [report-and-tests.md](report-and-tests.md) | `viewer.py` (HTML report) and `test_sim.py` |
| `reports.py` | Weekly reports: `week_report` (Markdown appended to `runs/<match>-weekly.md`), `console_lines` (one line per AI club per week) and `club_summary` (the facts behind both). For the user only: never put it in a prompt. |
| [streaming.md](streaming.md) | `live.py` (24/7 runner), `dashboard.py` and `dashboard.html` (3D stream page), OBS and YouTube setup |
| [dilemmas.md](dilemmas.md) | `dilemmas.py`: weekly dilemma cards, training camps, hidden trust changes, press statements |
| [research.md](research.md) | Published kayak research and open data. Partly applied (see the README table). |
| [review-findings.md](review-findings.md) | Problems found by a code review, and which are fixed |
| [realism-plan.md](realism-plan.md) | The phased plan, calibration targets and definition of "done" |
| [constants.md](constants.md) | Register of every numeric constant with its label (published, official, lab data, fitted, assumption) |
| [still-unrealistic.md](still-unrealistic.md) | What is still unrealistic, and what data would fix each item |

## What the program is

A turn-based league of 8 sprint kayak clubs. Two clubs are coached by AI models (Claude and Codex)
through their command line tools; six follow fixed rules in `bots.py`. Python 3.12, standard library
only. It is a game model: most numbers are assumptions, not values validated against real data.

## Files and how they depend on each other

```
run.py ──> engine.py ──> training.py, life.py, health.py, monitoring.py,
   │          ▲          athletes.py, adaptation.py, physiology.py
   ├──> bots.py (reads observations from engine)
   ├──> coaches.py (builds the prompt from engine, training and monitoring constants, calls the CLIs)
   └──> viewer.py (writes the HTML report)
competition.py   not imported by the engine yet
test_sim.py      tests the game as a whole (being updated for the new engine)
test_*.py        one test file per realism module (physiology, adaptation, health, life, measure,
                 competition)
```

The realism modules are pure: they take a `random.Random` from the engine and never keep state.

## One turn, end to end

1. `run.play_turn` asks `World.observation(club_id)` for each club. An observation is everything that
   club may know. It holds measurements only, never hidden values (capacities, fatigue, morale,
   potential, fragility, traits, heart-rate limits, niggles, the seed).
2. The six bots decide with `bots.decide`. The two AI seats get `coaches.ai_decide`, which sends the
   rules plus a compacted observation to `claude` and `codex` in parallel and parses one JSON reply
   each (one retry). In `--demo` mode the AI seats use the `balanced` bot instead.
3. If a seat still fails, the other seat's answer is kept in `record["pending"]`, the world is not
   stepped, and `run.py` saves and stops; `--resume` asks only the failed seat again.
4. Otherwise `World.step(decisions)` applies all decisions at once: sanitise input, buy upgrades, apply
   workouts and plans, then for every athlete: decide which sessions happen (timetable, exams, trust,
   fatigue, or injury restrictions), simulate 7 days of training, run any test ordered (Sunday), adapt
   the hidden capacities and roll health (niggle, injury, illness). Then race the meet if this week has
   one, record the week's measurements, pay money, record history, advance the calendar (and run the
   season end after week 52).
5. `run.py` appends the AI decisions to the match record, saves it, and rewrites the HTML report.

## Decision format (what every club sends each turn)

```json
{
  "workouts": {"<name>": {"mode": "water|drills|gym", "warmup_min": 15, "cooldown_min": 10,
                          "sets": [{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}]}},
  "plans":    {"<athlete_id>": {"week": ["<name>", "<name>+<name>", "rest", "...7 days"],
                                "load": 1.0}},
  "entries":  {"M_K1_200": [["<id>"], ["<id>"]], "W_K4_500": [["<id>", "<id>", "<id>", "<id>"]]},
  "upgrades": ["gym|boats|physio|coaching|scouting"],
  "tests":    {"<athlete_id>": "tt200|tt1000|strength"},
  "reasoning": "AI seats only, shown in the report",
  "notebook":  "AI seats only, the coach's memory for the next turn"
}
```

Everything is optional. Anything malformed is ignored or clamped, never trusted. A test is one per
athlete per week, run on Sunday after training; it adds a little load (`monitoring.TEST_TRIMP`) and is
skipped if the athlete is injured or ill. Results appear in next week's observation.

## Rules every change must keep

- **Determinism.** All randomness goes through `World.rng(*key)`, a fresh `random.Random` seeded from
  the match seed plus a descriptive key. One club's choices never change another club's training luck (race
  luck is not fully isolated yet: see quirk 9 in [engine.md](engine.md)), and
  `run.replay` rebuilds a match exactly from the logged AI decisions. Never use the global `random`.
- **Hidden information.** Nothing hidden may reach `observation()` or the prompt. Tests check this.
- **Untrusted input.** AI replies go through `World._sanitise`, `training.clean_workout` and
  `training.clean_plan`. New input fields need the same treatment and a hostile-input test.
- **Equal seats.** Both AI coaches get the same rules text and the same kind of observation.
- **Reports contain secrets.** The HTML report embeds the match seed, every club's money, every crew
  in every round, and both AI clubs' squads, plans, libraries and reasoning; the JSON record in `runs/`
  also holds both coaches' notebooks. Never give report or record files to a coach.

## Running

```powershell
python run.py --demo
```

```powershell
python -m unittest -q test_sim
```

`python run.py` without `--demo` calls both AI command line tools and uses the user's allowance. A
one-season demo takes a few seconds and writes its record and report to `runs/`.

## Status

- Weekly turns with a British-style calendar (K1 selection in week 27, crew selection in week 34,
  National Championships in week 48). Every season starts on the first Monday of October, and
  training phases follow week numbers, so all seasons have the same shape.
- The realism modules are connected (stage 1 integration): hidden physiology, adaptation, the race
  model, timetables and attendance, health, and measurements. Coaches and bots see measurements only.
- `competition.py` (ICF heats and semis with rest, the British calendar) is not connected yet.
- The whole game is not calibrated yet; the calibration harness (Phase 1 of
  [realism-plan.md](realism-plan.md)) is still to build.
- `test_sim.py` is being updated for the new engine.
- Most review findings are fixed (see [review-findings.md](review-findings.md)).
- No full match with the real AI coaches has been run.
