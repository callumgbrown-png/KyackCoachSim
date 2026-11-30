# Code guide

This folder explains exactly what the code does, for people and AI agents who need to change it.
Start here, then read the page for the file you are working on. One turn is one week; a season is
52 weeks from early October.

| Page | Covers |
|---|---|
| [engine.md](engine.md) | `engine.py`: world state, calendar, training turn, racing, national team, money, seasons |
| [training.md](training.md) | `training.py` (workouts, TRIMP, fitness and fatigue, injury risk) and `monitoring.py` |
| [ai-and-bots.md](ai-and-bots.md) | `coaches.py` (the Claude and Codex coaches and their prompt), `bots.py` (rule-based clubs), `run.py` (matches) |
| [report-and-tests.md](report-and-tests.md) | `viewer.py` (HTML report) and `test_sim.py` |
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
run.py ──> engine.py ──> training.py
   │          ▲
   ├──> bots.py (reads observations from engine)
   ├──> coaches.py (builds the prompt from engine and training constants, calls the CLIs)
   └──> viewer.py (writes the HTML report)
monitoring.py   not imported by anything yet
test_sim.py     tests all of the above except monitoring.py and the live CLI calls
```

## One turn, end to end

1. `run.play_turn` asks `World.observation(club_id)` for each club. An observation is everything that
   club may know. It never contains hidden values (potential, fragility, the seed).
2. The six bots decide with `bots.decide`. The two AI seats get `coaches.ai_decide`, which sends the
   rules plus a compacted observation to `claude` and `codex` in parallel and parses one JSON reply
   each (one retry). In `--demo` mode the AI seats use the `balanced` bot instead.
3. If a seat still fails, the other seat's answer is kept in `record["pending"]`, the world is not
   stepped, and `run.py` saves and stops; `--resume` asks only the failed seat again.
4. Otherwise `World.step(decisions)` applies all decisions at once: sanitise input, buy upgrades, apply
   workouts and plans, simulate 7 days of training for every athlete, race the meet if this week has
   one, pay money, count down injuries, record history, advance the calendar (and run the season end
   after week 52).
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
  "reasoning": "AI seats only, shown in the report",
  "notebook":  "AI seats only, the coach's memory for the next turn"
}
```

Everything is optional. Anything malformed is ignored or clamped, never trusted.

## Rules every change must keep

- **Determinism.** All randomness goes through `World.rng(*key)`, a fresh `random.Random` seeded from
  the match seed plus a descriptive key. One club's choices never change another club's training luck (race
  luck is not fully isolated yet: see quirk 8 in [engine.md](engine.md)), and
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
- Coaches see exact skill scores. `monitoring.py` (realistic measurements) is not connected.
- Most review findings are fixed (see [review-findings.md](review-findings.md)).
- Phase 0 of [realism-plan.md](realism-plan.md) is done; phases 1-6 are not started.
- No full match with the real AI coaches has been run.
