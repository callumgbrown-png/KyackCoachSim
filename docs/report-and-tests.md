# viewer.py (HTML report) and test_sim.py (tests)

Exact reference for `viewer.py` and `test_sim.py` in the weekly version. See [README.md](README.md) for the
overall picture, [engine.md](engine.md) for the world state the report reads,
[training.md](training.md) for TRIMP, CTL, ATL and the load factor, and [ai-and-bots.md](ai-and-bots.md)
for `run.py`, the coaches and the bots. Line references are `file.py:<line>`.

> **Report files contain information the coaches must not see. Never show a report (or the `runs/`
> folder) to an AI coach.** The page embeds the match seed, every club's money and medals week by week,
> every crew in every race round, and both AI clubs' squads (hidden capacities, true fatigue, heart rates, injuries), weekly
> plans, workout libraries, news and reasoning. The JSON record in `runs/` also holds both coaches' full
> decisions, including their private notebooks.

## viewer.py

One public function, `write_report(world, record, ai_clubs, path)`; helpers `_finite`, `_round` and
`_compact_log`; constants `PAGE` (a complete HTML page with inline CSS and JavaScript, `viewer.py:7-181`),
`ATH_COLS` (`viewer.py:184`) and `SQUAD_KEYS` (`viewer.py:186`). It imports `json`, `math` and, from
`engine`, `CALENDAR`, `JUNIOR_MAX_AGE`, `NATIONAL_PLACES`, `STANDARD` and `week_info`. The page
loads nothing external.

### Who calls it

- `run.py` after every saved week, and when a coach failed and the match stops (the world has not been
  stepped for the failed week, so that week is not in the report). The report path is the save path with
  `.html`, for example `runs/demo-3.html`.
- `test_sim.py` (`ReportTests`, the only report test).

The file is written with `Path.write_text(..., encoding="utf-8")`, not atomically.

### Constants

| Name | Value | Used for |
|---|---|---|
| `ATH_COLS` | `id, name, gender, source, week, load, trimp_by_day, weekly_trimp, minutes, missed, ratio, monotony, ctl, atl, tsb, fatigue` | column order of the stored training rows; the page unpacks them |
| `SQUAD_KEYS` | `name, gender, age, cp, wprime, fmax, eff, mass_kg, fatigue, max_hr, rest_hr, injured, injury, national` (the old skills are gone) | fields kept for "Current AI squads" (no `potential`, `fragility`, `weeks` or `load_log`) |

### `_compact_log(log, ai_clubs)` (`viewer.py:204-227`)

Keeps only what the page shows, per log entry: `season`, `turn`, `errors`, `news`, `reasoning`
(`{cid: str(decision["reasoning"])}` for decisions that have a truthy one) and, if the entry has `training`,
`{cid: {"lib": index, "rows": [[values in ATH_COLS order], ...]}}`. Each club's distinct workout libraries are
stored once in `libraries[cid]` and referenced by `lib`, because the library rarely changes. Notebooks and the
rest of each decision are dropped.

### The embedded data object (`write_report`, `viewer.py:230-250`)

`write_report` builds one dict, cleans it with `_finite`, serialises it compactly and puts it in
`<script id="data" type="application/json">` by replacing the literal `__DATA__`. In the page it is `D`.

| Key | Source | Used for |
|---|---|---|
| `seed`, `demo`, `finished` | record and world | sub-title ("DEMO", "Final result." / "Match in progress.") |
| `ai` | `ai_clubs` (`{club_id: name}`) | which clubs are AI; the ids double as CSS classes and colour variables |
| `calendar` | `engine.CALENDAR` (season-1 labels, phases and meets; int keys become strings) | phases, meet names, meet lines on charts |
| `season_starts` | `week_info(s, 1)[0]` for each season | the page computes every Monday as that season's start + `(week - 1) * 7` days |
| `rules` | `NATIONAL_PLACES`, `JUNIOR_MAX_AGE`, `STANDARD` | national-team rules sentence |
| `names` | all club names | chart tooltips |
| `standings` | `world.standings()`: `id, name, points, titles, medals, national_places, reputation, money` | standings table |
| `champions` | `world.champions` | sub-title |
| `national_teams` | `world.national_teams` (includes `crew_ids`) | national team section |
| `history` | `world.history` (one entry per week) | points chart |
| `results` | `world.results` with `crew_ids` removed from every lane | meet box |
| `log`, `ath_cols`, `libraries` | `_compact_log(record["log"])` | week picker, coach cards, training tables, load charts |
| `squads` | `world.clubs[cid]["athletes"]` for each AI club, `SQUAD_KEYS` only, floats rounded to integers (`_round`) | "Current AI squads" table |

### NaN handling and escaping

- `_finite` (`viewer.py:189-197`) walks the data and turns NaN and +-Infinity floats into `None`, because the
  browser's `JSON.parse` rejects them. Coach replies are also cleaned when parsed (`coaches.extract_json`).
- `json.dumps(data).replace("<", "\\u003c")`: `json.dumps` already escapes non-ASCII, and replacing `<` means no
  `</script>` or `<!--` in AI text can end the data block. Checked with a reasoning of
  `</script><b>x</b> <!-- &`: the data block contains no `<`, and parsing it gives back the original text.
- The page reads the block with `.textContent` and `JSON.parse`, never by evaluating it.
- A non-string `reasoning` is stored as Python's `str()` of it (`{"a": 1}` becomes `"{'a': 1}"`).

### How the JavaScript renders

All DOM building goes through `$(id)`, `el(tag, text, cls)` (sets `textContent`) and
`row(table, cells, tag, cls)`. SVG is built with `createElementNS` and `setAttribute`; labels and tooltips are
set through `textContent`. A search of `viewer.py` finds no `innerHTML`, `outerHTML`, `insertAdjacentHTML`,
`document.write` or `eval(`. Number cells go through `fix(v, n)`, which prints `-` for anything that is not a
number. The JavaScript itself was not executed for this page.

### Page sections, top to bottom

1. **Title and sub-title**: demo prefix, seed, finished state, season champions.
2. **Standings**: place, club, AI or code, points, titles, gold / silver / bronze, national places,
   reputation, money.
3. **National teams**: one sentence of rules built from `D.rules` and the selection meets in `D.calendar`,
   then a collapsible table per season, newest first, with Senior 1-2 and Junior 1-2 columns per event.
4. **Championship points over time**: an SVG line per club over all weeks (AI clubs thick and coloured,
   code-run clubs grey), month ticks along the bottom and dashed lines at meet weeks.
5. **AI squad training load by week**: squad-average CTL, ATL and TSB per AI club, both on one scale, with
   meet lines, end labels pushed apart, and a collapsible table of the weekly averages.
6. **Week by week**: previous / select / next, the select grouped by month, and a "Meet weeks only" box.
   Opens on the latest week. Below it one line: dates, phase, and the meet (or the next meet and how many
   weeks away).
7. **Coach cards**: per AI club, any error text, the reasoning (or "Demo stand-in: no reasoning.") and that
   week's news.
8. **Training**: per AI club, the week plan actually trained (with "Injured or ill: rested" or
   "Default plan" notes), load and form after the week (TRIMP per day, week TRIMP, minutes, sessions missed,
   load ratio, monotony, CTL, ATL, TSB, fatigue) and the workout library.
9. **Meet**: shown only for weeks with a result; conditions, the championship multiplier, a note on
   selection races, then one collapsible table per event (place, club, crew, ages, result, last round, points).
10. **Current AI squads**: the squads at the time of writing (not the selected week).

### Light and dark theme

CSS variables on `:root`, redefined under `@media (prefers-color-scheme: dark)`. The theme follows the
operating system; there is no toggle. Wide tables scroll inside their section.

### Sizes

A full one-season demo (seed 3) gives a 593 KB report and a 2.4 MB JSON record. After 2 weeks the report is
49 KB.

## test_sim.py

Run from the project folder:

```powershell
python -m unittest -q test_sim
```

Note: `test_sim.py` is being updated for the stage 1 engine; this section describes the earlier version.

Result on 2026-11-30: `Ran 105 tests in 16.165s` — `OK`. No test calls the `claude` or `codex` CLIs, and no
test writes to `runs/` (`ReportTests` writes into a temporary folder).

### Helpers (`test_sim.py:24-65`)

| Name | What it is |
|---|---|
| `play(seed, seasons=1)` | Plays a whole demo match through `run.play_turn` and returns `(world, record)`. |
| `workout(mode, warm, cool, *sets)` | Builds a raw workout; each set is `(reps, work_min, rest_min, zone)`. |
| `banister(minutes, hrr, gender)` | Banister TRIMP written out independently of `training.py`. |
| `LONG`, `HEAVY_PLAN`, `REST_PLAN`, `REST_WEEK` | A 105-minute Z3 workout and fixed plans used by the load tests. |
| `week(plan, ...)` | Calls `training.simulate_week` with a default library, all sessions done, CTL = ATL = 50. |
| `clear_injuries(world)` | Makes every athlete available. |
| `raced_ids(meet)` | Every athlete id in a meet report. |

### Test classes (18 classes, 105 tests)

| Class | Line | Tests | What it checks |
|---|---|---|---|
| `SimTests` | 68 | 14 | Shares one 2-season demo match (seed 11): equal start; no hidden values in the first observation; exact replay; 52 weeks a season; illegal entries refused; no transfers; squads stay full over 5 seasons with retirements; two senior and two junior places per selecting race, and selection events score only national points; only finals score; race format; plausible winning times; the observation after the match; observations never name the AI seats; observations are copies. |
| `CalendarTests` | 228 | 3 | Monday and Saturday dates, each season starting on the first Monday of October, phases by week number, meet weeks. |
| `NationalSelectionTests` | 265 | 3 | Senior and junior places with the standards, places left empty, one club taking both places. |
| `FairnessTests` | 321 | 5 | Equal times broken by the seeded draw; tied champions drawn; scouting levels are independent readings; forecast accuracy about 70%; the observed forecast matches. |
| `AvailabilityTests` | 404 | 3 | An unavailable athlete neither trains nor races and the countdown drops at the end of the week; an athlete injured or ill this week cannot race. |
| `ClubLimitTests` | 466 | 3 | One upgrade a week; upgrades need money; news capped at 30 (in week 31). |
| `CoachTests` | 501 | 9 | Reply parsing; single-key replies; NaN and Infinity become null; the reply length cap; the old `training` reply is rejected and not asked for; the rules text mentions morale, 70%, weeks and the load range; the prompt stays under 20,000 characters (seed 11, full notebook); Codex tool use is rejected. |
| `RunTests` | 557 | 4 | A failed seat is asked again and the other seat's answer kept; both failing keeps nothing; a stale pending answer is dropped; neutral AI club names. Uses a fake `coaches.ai_decide`. |
| `TrimpTests` | 620 | 8 | Known TRIMP values for men and women; rests, warm-up and cool-down; single reps; several sets; each zone; the classic function by sex; duration; gym zone and strength stimulus. |
| `CleanWorkoutTests` | 670 | 11 | Rejects non-workouts and bad modes; survives hostile values, NaN and huge integers in every field; session length limit and boundary; extra sets and zone caps; returns a copy; 3000 random hostile workouts. |
| `CleanPlanTests` | 770 | 6 | Rejects non-plans; hostile days become rest; sessions per day and unknown names; hostile loads are clamped; one clamped number; a list load uses its first value. |
| `LibraryAndPlanTests` | 820 | 8 | Workouts persist and plans repeat with their load; redefinitions apply; invalid updates keep the old values; libraries are private; the 16-workout limit; workouts in use are never evicted; a full replacement library keeps saved and default plans training. |
| `LoadModelTests` | 905 | 16 | Weekly TRIMP and minutes scale with the load; CTL and ATL follow daily load; physio's shorter ATL; missed sessions add nothing; ATL reacts faster than CTL; tapering gives positive form; rest gives no load and detrains; monotony; the ratio uses the previous 3 weeks and the 150 floor; spikes show in the ratio; sprint and gym minutes; tolerance by age, physio and gender; fatigue index bounds. |
| `InjuryTests` | 1039 | 5 | Base rate per training hour; spike levels; other factors and the 0.25 cap; injury-site shares; injury lengths and the physio reduction. |
| `ObservationTests` | 1092 | 3 | No hidden value leaks in any observation of a 2-season game or in the prompt; observation shape (week, dates, next meets). |
| `CustomDecisionReplayTests` | 1137 | 1 | Replay is exact with coach-written workouts and partial plan updates. |
| `GarbageGameTests` | 1162 | 2 | Malformed decisions for a season, and 2 seasons of random garbage, never crash the game or push values out of range. |
| `ReportTests` | 1237 | 1 | A reply with NaN and Infinity still produces report data that `JSON.parse` can read. |

### Not covered by tests

- `run.main` and `run.save` (the stop-and-resume flow is tested only through `play_turn`).
- All CLI calls in `coaches.py` (`_run`, `_exe`, `ask_claude`, `ask_codex`, the real `ai_decide`).
- `monitoring.py` (nothing imports it).
- The report's JavaScript and the `<` escaping.
- Money and debt, reputation, crew cohesion, capsizes and false starts, heat and semi-final details beyond
  the format, the calendar after season 1, the season-end news count, and bot strategy.

## Quirks and known issues

1. **The report never shows errors.** `run.py` does not append a week with an error to the log, so saved
   entries always have empty `errors` and the coach cards' error line never appears.
2. **The page contains information hidden from coaches** (see the top of this page).
3. **The report grows every week** and is rewritten in full each week (593 KB after a one-season demo).
4. **Phases in the report are season 1's.** `D.calendar` comes from `engine.CALENDAR`, so from season 2 on
   the phase in the week line can differ from the phase the engine used (engine.md quirk 2), while the
   dates are computed per season and are right.
5. **The training note is wrong about race days.** The text under the load table says sessions missed
   counts sessions not done because of "illness, injury or a race day" (`viewer.py:118`), but a race never
   cancels a session: only illness and unavailability do.
6. **Colours exist only for the `claude` and `codex` club ids**, and the chart legend names them.
7. **"Current AI squads" shows the latest squad** while the training tables follow the selected week.
8. **The error colour is hard-coded** (`.err{color:#d33}`) and the theme cannot be switched by hand.
9. **One `continue` in `CleanWorkoutTests.test_missing_or_bad_sets` can never run**: it skips `[{}]`, which is
   not in the list it loops over.
10. **`test_times_are_plausible` would raise `IndexError`**, not fail cleanly, if an event had no entries.
11. **Some tests depend on the random illness draw.** `AvailabilityTests` checks some things only if the
    athlete did not fall ill, and `test_injured_this_week_cannot_race` can skip itself.
12. **`test_prompt_stays_short` has little margin**: seed 11 peaks at 19,964 characters against 20,000, and
    other seeds go over (ai-and-bots.md quirk 10).
13. **Efficiency and mass are shown as whole numbers.** `_round` turns every float in the squad data into an
    integer before the page formats it, so `eff` (0.85-0.975) shows as 1.000 and `mass_kg` loses its decimal.
