# viewer.py (HTML report) and test_sim.py (tests)

Exact reference for `viewer.py` and `test_sim.py` in the monthly version. See [README.md](README.md)
for the overall picture, [engine.md](engine.md) for the world state the report reads,
[training.md](training.md) for TRIMP / CTL / ATL / load factors, and [ai-and-bots.md](ai-and-bots.md)
for `run.py`, the coaches and the bots.

> **Report files contain secrets. Never show a report (or the `runs/` folder) to an AI coach.**
> The page embeds the full internal athlete records of both AI squads, including the hidden
> `potential` and `fragility` values, plus the match seed and both coaches' raw decisions
> (in a real match these include each coach's private `notebook`).

## viewer.py

One public function, `write_report(world, record, ai_clubs, path)`, one helper `_finite`, and one
constant `PAGE`: a complete HTML page with inline CSS and JavaScript. It imports only `json`, `math`
and `engine.CALENDAR`, and the page loads nothing external.

### Who calls it

- `run.py` after every saved turn, and when a coach failed and the match stops (the world is rebuilt
  by `replay` first, so the failed turn is not in the report). The report path is the save path with
  `.html`, for example `runs/demo-3.html`.
- `test_sim.py` (the only report test).

The file is written with `Path.write_text(..., encoding="utf-8")`, not atomically.

### The embedded data object

`write_report` builds one dict, cleans it with `_finite`, serialises it and puts it in
`<script id="data" type="application/json">` by replacing the literal `__DATA__`. In the page it is `D`.

| Key | Source | Used for |
|---|---|---|
| `seed` | `record["seed"]` | sub-title |
| `demo` | `record["demo"]` | "DEMO" prefix; demo stand-in reasoning text |
| `finished` | `world.finished` | "Final result." / "Match in progress." |
| `ai` | `ai_clubs` (`{club_id: name}`) | which clubs are AI; ids double as CSS classes and colour variables |
| `calendar` | `engine.CALENDAR` (int keys become strings) | month and meet names |
| `names` | all club names | chart tooltips |
| `standings` | `world.standings()`, keys `id, name, points, titles, medals, national_places, reputation, money` | standings table |
| `champions` | `world.champions` | sub-title |
| `national_teams` | `world.national_teams` | national team section |
| `history` | `world.history` (one entry per turn) | points chart |
| `results` | `world.results` (one entry per meet, lanes with place, club, crew, time, status, reached, points) | meet box |
| `log` | `record["log"]`: `{season, turn, decisions, errors, news, training}` per turn | month picker, coach cards, training tables, load charts |
| `squads` | `world.clubs[cid]["athletes"]` for each AI club | "Current AI squads" table |

- `log[].decisions` is each AI seat's whole raw decision. The page reads only `reasoning`.
- `log[].training[ai_id]` comes from `run.training_snapshot`: per athlete `id, name, gender, source
  ("out" | "coach" | "default"), week, load, weekly_trimp, ratio, monotony, ctl, atl, tsb, fatigue`,
  plus the workout `library` with minutes and TRIMP for men and women. Entries without `training`
  are tolerated.
- `squads` are the engine's own athlete dicts, not the coach view, so they include `potential`,
  `fragility`, `weeks`, `load_log`, `morale` and unrounded `ctl` / `atl`.

### NaN handling and escaping

- `_finite` walks the data and turns NaN and ±Infinity floats into `None`, because the browser's
  `JSON.parse` rejects them. `json.dumps` still runs with `allow_nan=True`, so `_finite` is the only
  write-time guard. Coach replies are also cleaned at parse time by `coaches.extract_json`.
- `json.dumps(data).replace("<", "\\u003c")`: `json.dumps` writes non-ASCII as `\uXXXX`, and replacing
  `<` with its JSON escape means no `</script>` or `<!--` in AI text can end the data block.
  Verified with a reasoning of `</script><b>x</b> <!-- &`.
- The page reads the block with `.textContent` and `JSON.parse`, never by evaluating it.

### How the JavaScript renders

All DOM building goes through `$(id)`, `el(tag, text, cls)` (sets `textContent`) and
`row(table, cells, tag, cls)`. SVG is built with `createElementNS` and `setAttribute`, with labels and
tooltips set through `textContent`.

**Verified:** the page contains no `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` or
`eval`. Every string from data reaches the page only through `textContent`. The script was run end to
end in Node against a 2-season demo report with a stub DOM whose `innerHTML` setter throws.

### Page sections, top to bottom

1. **Title and sub-title**: demo prefix, seed, finished state, season champions.
2. **Standings**: place, club, AI or code, points, titles, medals, national places, reputation, money.
3. **National team**: a collapsible table per season, newest first.
4. **Championship points over time**: an SVG line per club; AI clubs thick and coloured, code-run clubs grey.
5. **AI squad training load over months**: squad-average CTL, ATL and TSB per AI club on a shared
   scale, with a collapsible table.
6. **Month by month**: previous / select / next. Opens on the latest month.
7. **Coach cards**: per AI club, any error text, the reasoning and that month's news.
8. **Training**: per AI club, weekly plans, load and form after the month, and the workout library.
9. **Meet**: shown only for months with a meet; one collapsible table per event.
10. **Current AI squads**: the squad at the time of writing (not the selected month), including the
    four skill values.

### Light and dark theme

CSS variables on `:root`, redefined under `@media (prefers-color-scheme: dark)`. The theme follows the
operating system; there is no toggle. Wide tables scroll inside their section.

## test_sim.py

Run from the project folder:

```powershell
python -m unittest -q test_sim
```

Result on 2026-11-29: `Ran 61 tests` — `OK`. No test calls the `claude` or `codex` CLIs, and no test
writes to `runs/`.

### Helpers

| Name | What it is |
|---|---|
| `play(seed, seasons=2)` | Plays a whole demo match and returns `(world, record)`. |
| `workout(mode, warm, cool, *sets)` | Builds a raw workout; each set is `(reps, work_min, rest_min, zone)`. |
| `banister(minutes, hrr, gender)` | Banister TRIMP written out independently of `training.py`. |
| `LONG`, `HEAVY_PLAN`, `REST_PLAN`, `REST_WEEK` | Fixed workouts and plans used by the load tests. |
| `block(...)` | Calls `training.simulate_block` with a default library. |

### Test classes

- **SimTests** (shares one 3-season demo match): equal start; no hidden values in the first
  observation; exact replay; illegal entries refused; no transfers; squads stay full over 8 seasons;
  two national places per race; race format; plausible winning times.
- **CoachTests**: reply parsing; an old-format reply is not a decision; the prompt does not ask for the
  old format; Codex tool use is rejected.
- **TrimpTests**: known TRIMP values for men and women; rests, warm-up and cool-down; single reps;
  several sets; each zone; the classic function by sex; duration; weekly TRIMP scales with load.
- **CleanWorkoutTests**: rejects non-workouts and bad modes; survives hostile values, NaN and huge
  integers in every field; session length limit and boundary; extra sets and zone caps; returns a
  copy; 3000 random hostile workouts.
- **CleanPlanTests**: rejects non-plans; hostile days become rest; sessions per day and unknown names;
  hostile and huge load factors are clamped.
- **LibraryAndPlanTests**: workouts persist and plans repeat; redefinitions apply; invalid updates
  keep the old values; libraries are private per club; the library size limit; workouts in use are
  never evicted.
- **LoadModelTests**: ATL reacts faster than CTL; tapering gives positive form; rest gives no load and
  causes detraining; load spikes raise the ratio and injury risk; other risk factors and bounds; the
  fatigue index is bounded and juniors tolerate less.
- **ObservationTests**: no hidden value leaks in any observation of a 2-season game or in the prompt.
- **CustomDecisionReplayTests**: replay is exact with coach-written programmes.
- **GarbageGameTests**: malformed decisions, and 4 seasons of random garbage, never crash the game or
  push values out of range.
- **ReportTests**: a reply with NaN and Infinity still produces a readable report.

### Not covered by tests

- `run.main`, `run.save`, the real-AI branch of `play_turn`, and the "default" plan source in
  `training_snapshot`.
- All CLI calls in `coaches.py` (`_run`, `_exe`, `ask_claude`, `ask_codex`, `ai_decide`).
- `monitoring.py` (nothing imports it).
- The report's JavaScript and the `<` escaping.
- Upgrades, money and debt, the season champion, retirement and juniors, scouting ranges, crew
  cohesion, capsizes and false starts, reputation, heat and semi-final details, and bot strategy.

## Quirks and known issues

1. The report never shows failed turns: `run.py` stops before saving a turn with an error, so saved
   log entries always have empty `errors`.
2. The page source contains secrets (see the top of this page).
3. The report grows every turn; a full 2-season demo report is about 0.94 MB, rewritten each turn.
4. Some number fields in the training tables would throw on `null` and leave the page half-drawn.
   Today they are always numbers.
5. Colours exist only for the `claude` and `codex` club ids, and the chart legend names them.
6. "Current AI squads" shows the latest squad while the training tables follow the selected month.
7. A non-string `reasoning` shows as `[object Object]`.
8. The points chart has no x-axis labels; the theme cannot be switched by hand.
9. One `continue` in `CleanWorkoutTests.test_missing_or_bad_sets` can never run.
10. `test_times_are_plausible` would raise `IndexError`, not fail cleanly, if an event had no entries.
11. `World.overall` in `engine.py` is never called.
