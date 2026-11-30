# AI coaches, bots and the match runner

Exact reference for `coaches.py` (the Claude and Codex coaches), `bots.py` (the six rule-based clubs)
and `run.py` (playing, saving, resuming and replaying a match). One turn is one week. It describes what
the code does, not what it should do. Line references are `file.py:<line>`; every number was produced by
running the code (never the AI command line tools).

Related pages (not repeated here):

- [engine.md](engine.md): `World.observation`, `World.step`, `_sanitise`, `_programme`, `_entries`,
  racing, money and seasons.
- [training.md](training.md): `clean_workout`, `clean_plan`, TRIMP, `simulate_week`, injury risk.
- [report-and-tests.md](report-and-tests.md): `viewer.write_report` and `test_sim.py`.
- [review-findings.md](review-findings.md): problems from an earlier review and which are fixed.

---

## 1. coaches.py

### 1.1 Constants

| Name | Value | Where | Used for |
|---|---|---|---|
| `TIMEOUT` | `600` (seconds) | `coaches.py:20` | per CLI call, passed to `subprocess.run` |
| `NOTEBOOK_LIMIT` | `1200` (characters) | `coaches.py:21` | stated in the prompt; `run.py:89` cuts the stored notebook to it |
| `MEET_TEXT`, `BOAT_TEXT`, `PHASE_TEXT`, `ZONE_TEXT`, `REP_TEXT`, `DOSE_TEXT` | strings | `coaches.py:23-31` | pieces of `RULES` built from engine and training constants |
| `RULES` | the rules text | `coaches.py:33-116` | every prompt |
| `LAST_MEET_WEEKS` | `2` | `coaches.py:119` | `compact`: full last-meet results are kept this many weeks after the meet |
| `COHESION_SHOWN` | `8` | `coaches.py:120` | `compact`: the most practised current crews shown |
| `FORMAT_NOTE` | how the compact JSON is laid out | `coaches.py:179-185` | every prompt |
| `DECISION_KEYS` | `{"workouts", "plans", "entries", "upgrades", "reasoning", "notebook"}` | `coaches.py:194` | `extract_json` |
| `MAX_REPLY` | `200_000` (characters) | `coaches.py:195` | `extract_json` reads only this much of a reply |
| `CODEX_OFF` | 21 feature names | `coaches.py:243-246` | each becomes `--disable <name>` for Codex |
| `CODEX_ALLOWED_ITEMS` | `{"agent_message", "reasoning", "error", "todo_list"}` | `coaches.py:247` | Codex event audit |
| `AI` | `{"claude": ask_claude, "codex": ask_codex}` | `coaches.py:275` | dispatch by club id |

### 1.2 How `RULES` is built

`RULES` (`coaches.py:33-116`) is one f-string evaluated **once, at import time**. Changing one of these
constants changes the prompt on the next run:

| Source | Constant |
|---|---|
| `MEET_TEXT` (`coaches.py:23-25`) | `engine.MEETS`, with each meet's **season-1** Saturday from `week_info(1, w)`, plus the selecting boat classes |
| `BOAT_TEXT` (`coaches.py:26-27`) | `engine.BOATS`: crew size and the four skill weights as integer percentages |
| race order | `", ".join(BOATS)` |
| `PHASE_TEXT` (`coaches.py:28`) | `engine.PHASE_GAIN` |
| `ZONE_TEXT`, `REP_TEXT` (`coaches.py:29-30`) | `tr.ZONES`, `tr.ZONE_NAMES`, `tr.MAX_REP_MIN` |
| `DOSE_TEXT` (`coaches.py:31`) | `tr.DOSE` |
| calendar, entries | `TURNS_PER_SEASON`, `BOATS_PER_CLUB`, `MAX_EVENTS_PER_ATHLETE`, `ENTRY_FEE`, `LANES` |
| weather | the keys of `engine.CONDITIONS`, `FORECAST_ACCURACY` |
| national team | `NATIONAL_PLACES`, `STANDARD`, `JUNIOR_MAX_AGE`, `NATIONAL_POINTS`, `NATIONAL_GRANT` |
| other events | `len(POINTS)`, `POINTS`, `PRIZES` (printed as Python lists) |
| training | `tr.MODES`, `tr.MAX_SETS`, `tr.MAX_SESSION_MIN`, `tr.MAX_WORKOUTS`, `tr.LOAD_RANGE`, `tr.REST_HRR`, `tr.CTL_DAYS`, `tr.ATL_DAYS`, `tr.BASELINE_FLOOR` |
| facilities | `MAX_LEVEL`, `MAX_UPGRADES_PER_TURN`, `engine.FACILITIES` (name: description) |
| reply format | `NOTEBOOK_LIMIT` |

Numbers typed into the text by hand, which do **not** follow a constant change: the phase months
(Oct-Feb, Mar-Apr, May), "10 men ... 10 women", "aged 32+ may retire", the heat rules (first 3, 4th-7th),
the field ranges (warm-up 0-40, cool-down 0-30, reps 1-40, rest 0-15), "Z6 ... counted as 0.95", the
Banister coefficients and "about 14%", the 1.25x / 1.5x spike levels, "1-8 weeks", the monotony level 2,
the per-minute stimulus values for water, drills and gym, "up to about 7%" for morale, and "70 a week" of
upkeep per facility level. All of them match the code today.

The rendered text is 8,273 characters (84 lines). Output of `python -c "import coaches; print(coaches.RULES)"`:

```text
You are the head coach AND manager of a sprint kayak club in a turn-based league simulation.
GOAL: finish with the most total championship points of any club after the final season
(tie-breaks: season titles, then reputation). One rival club is run by another AI coach;
the rest are run by fixed computer rules. You are not told which.

CALENDAR: one turn is one WEEK; a season is 52 weeks from early October. Training phases follow the
months: winter (Oct-Feb), spring (Mar-Apr), summer (May until the last meet), then off-season.
Meets (all on Saturday): week 27 (10 Apr): National Regatta and K1 selection, selection in K1_200, K1_500, K1_1000; week 31 (08 May): Regional Regatta; week 34 (29 May): National Regatta and crew selection, selection in K2_500, K4_500; week 39 (03 Jul): Inter-Club Regatta; week 44 (07 Aug): Regional Regatta; week 48 (04 Sep): National Championships.
All clubs act at the same time. Each week: facility upgrades, 7 days of training, the meet (if any), then money.
SQUADS: 10 men (gender M) and 10 women (gender W). There are NO transfers: you cannot sign or release
anyone. Between seasons everyone ages a year; paddlers aged 32+ may retire and are replaced by a youth academy junior.

EVENTS: each boat class is raced by men (prefix M_) and women (prefix W_), e.g. M_K1_200.
Boat classes (crew size): skill weighting sprint/endurance/technique/strength: K1_1000 (1): 10/50/25/15; K4_500 (4): 25/25/35/15; K1_500 (1): 25/30/25/20; K2_500 (2): 25/25/35/15; K1_200 (1): 45/5/20/30.
Race order: K1_1000, K4_500, K1_500, K2_500, K1_200; paddlers tire through the day.
You may enter up to 2 boats per event and at most 3 events per athlete per meet.
Each seat costs an entry fee of 30. With more than 9 boats there are two heats: the first 3 of each
heat go to the final, 4th-7th go to a semi-final, and the semi-final fills the remaining final lanes.
Every round adds fatigue and training load. Only boats in the final score points.
Weather (flat calm, tailwind, headwind, crosswind and chop) changes times and which skills matter; the forecast is right about
70% of the time. Crosswind raises capsize risk for weak technique. 200 m races carry a
small false-start risk. K2 and K4 are faster the more often that exact crew has raced together.
AVAILABILITY: "unavailable_weeks" is how many more weeks an athlete misses, including this one. An athlete who
falls ill or is injured during this week's training also misses this week's meet, and that boat is not raced.

NATIONAL TEAM: selection meets choose it in the listed boat classes. In each of those events, the first
2 boats in the final whose time is within 24% of the elite reference time
take the senior places, and the first 2 all-junior boats (every paddler aged 18 or under)
within 32% take the junior places. Both places can be yours. A senior place gives your
club 8 points and 900; a junior place 5 points and
500. Selection events give no other points or prizes; the other events at those meets score
normally. Selected paddlers gain morale and train slightly better until next season's first selection meet.
OTHER EVENTS: points for final places 1-9: [12, 10, 8, 7, 5, 4, 3, 2, 1]. Prize money: [500, 350, 250, 180, 130, 100, 70, 50, 30]. The National Championships
pay DOUBLE. The season's top scorer wins a cash and reputation bonus.

TRAINING: you are the coach and must write structured workouts and a weekly plan for EACH athlete.
A workout has a mode (water, drills, gym), warmup_min (0-40), cooldown_min (0-30) and up to 8 sets.
A set is reps (1-40) x work_min at a zone, with rest_min (0-15) between reps. Zones are %heart-rate-reserve bands,
mid value used: Z1 recovery 0.55, Z2 aerobic base 0.65, Z3 tempo 0.75, Z4 threshold 0.85, Z5 VO2max 0.95, Z6 sprint 0.95. Z6 is sprint work, counted as 0.95 for load. Longest single rep in minutes: Z1 150, Z2 120, Z3 60, Z4 30, Z5 8, Z6 2.
Gym is limited to Z4 and drills to Z3. A session is at most 180 minutes; out-of-range numbers are
clamped and an over-long session is rejected. Your library holds at most 16 workouts.
A plan is a 7-day week (Mon-Sun; each day a workout name, "rest", or two joined with "+") and ONE load factor
(0.3-1.4) that scales the whole week's volume.
LOAD AND FATIGUE:
TRIMP (Banister) = minutes x HRR x a x e^(b x HRR); men a=0.64 b=1.92, women a=0.86 b=1.67, so the same session
gives women about 14% more TRIMP (their tolerance is scaled to match). Warm-up and cool-down count at Z1, rests
between reps at 0.50 HRR. Racing adds load too.
Fitness CTL and fatigue ATL are exponential averages of DAILY TRIMP over about 42 and 7 days
(better physio shortens the fatigue average). Form TSB = CTL - ATL. The 0-100 fatigue score rises when ATL exceeds
CTL or exceeds the athlete's daily load tolerance (lower for juniors). Race speed improves a little with fitness and
positive form and drops with fatigue, so taper (reduce load for 1-2 weeks) before important meets.
INJURY: the base risk is per training hour (published kayak rates; higher for women). It rises when this week's
TRIMP is above 1.25x (much more above 1.5x) the average of the previous 3 weeks (an average under
150 counts as 150, so the first full week back after time off reads as a spike),
when mean daily TRIMP exceeds tolerance, and with very high weekly sprint (Z6) or gym minutes. Injuries last
1-8 weeks. ILLNESS is likelier in winter, when fatigued, and when MONOTONY (mean/SD of daily load) was above 2
last week: vary hard and easy days.
SKILL GAINS come from the work itself, with diminishing returns each week, slowed by overload and fatigue, and
faster for young athletes and with better facilities. Weekly minutes for one strong dose: endurance 130, sprint 10, technique 82, strength 58.
Water work builds endurance per minute Z1 0.5, Z2 1.0, Z3 1.2, Z4 1.5, Z5 1.6, Z6 0.1; sprint Z4 0.1, Z5 0.5,
Z6 1.6; technique 0.25-0.8 (most at Z1 and Z6); Z6 also strength 0.5. Drills: technique 1.6, endurance 0.3.
Gym builds strength 0.45 (Z1), 0.7 (Z2), 1.0 (Z3), 1.15 (Z4). Warm-up and cool-down on water add a little
endurance and technique. A skill that gets little work fades. Time of year multiplies gains: winter: sprint x0.7, endurance x1.25, technique x1.0, strength x1.3; spring: sprint x1.05, endurance x1.05, technique x1.15, strength x0.95; summer: sprint x1.25, endurance x0.85, technique x1.05, strength x0.75; off-season: sprint x0.75, endurance x0.85, technique x0.9, strength x0.85.
Gains slow near an athlete's hidden potential (you only see a scouted range). From age 30 athletes lose some
sprint, strength and endurance each season.
MORALE affects race speed (up to about 7%). It rises with medals and national selection and falls with high
fatigue, monotonous training, being left out of a meet, injury and club debt.
FACILITIES (levels 1-5, at most 1 upgrade per week, each level adds 70 a week of upkeep):
gym: better strength and sprint training; boats: slightly faster boats and paddles; physio: fewer injuries and illnesses, faster recovery; coaching: better technique, endurance and crew training; scouting: stronger youth academy juniors and more accurate talent reports.
MONEY: weekly sponsor and membership income grows with reputation. You pay running costs, facility upkeep
and entry fees. Debt damages morale and reputation every week.

REPLY with ONE JSON object and nothing else. Every key is optional; send only what changes:
{"workouts": {"name": {"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                        "sets": [{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}]}},
 "plans": {"<athlete_id>": {"week": ["name","name+name","rest","name","rest","name","name"], "load": 1.0}},
 "entries": {"M_K1_200": [["id"], ["id"]], "W_K2_500": [["id","id"], ["id","id"]]},
 "upgrades": ["facility_name"],
 "reasoning": "2-3 sentences explaining this week's strategy",
 "notebook": "private notes to your future self, max 1200 characters"}
Each event is a list of boats; each boat a list of athlete ids. Entries count only in meet weeks.
Workouts stay in your library. Athletes you leave out of "plans" repeat their last plan INCLUDING its load factor,
so remember to raise the load again after a taper. Tailor plans to each athlete.
Your only memory between weeks is the notebook. Use no tools.
```

Claims in this text that are looser than the engine (details in [engine.md](engine.md)):

- "Selected paddlers ... train slightly better until next season's first selection meet": matches the
  flag and its 1.08 gain bonus.
- The meet dates in the rules are season 1's; later seasons start on their own first Monday of October,
  so dates differ by a few days but week numbers and phases are the same.
- The forecast is right exactly 70% of the time, as stated.

### 1.3 `compact(obs)` (`coaches.py:128-176`)

Shrinks the observation for the prompt. It works on a deep copy (`json.loads(json.dumps(obs))`):

1. **Club codes.** Each club in `league_table` order gets `C1`, `C2`, ...; `obs["club_codes"] = {code: name}`
   is added, and the league table, `last_meet` finals and national-team places use codes. The table is
   sorted by `(-points, name)`, so the codes are reassigned every week.
2. **Tables.** `league_table` and `your_club.athletes` become `{"columns": [...], "rows": [[...], ...]}`
   (`_table`, `coaches.py:123-125`). Each athlete's `last_week` dict is replaced by the columns
   `week_trimp`, `trimp_by_day`, `week_minutes`, `sessions_missed`, `load_vs_prior_3_weeks`, `monotony`.
3. **Cohesion.** Only crews made entirely of current squad members, the 8 highest values.
4. **Plans.** `current_plans` becomes a list of `{"plan": ..., "athletes": [ids]}`, one per distinct plan.
5. **Last meet.** If it was this season and at most 2 weeks ago, `finals` becomes `finals_top_3`
   (`[place, club code, time or status]` for the first 3 finalists of each event) and `your_boats` stays.
   Otherwise only `name`, `season`, `week`, `conditions` and a `note` remain.
6. **Workout library.** `trimp_men` and `trimp_women` are removed (the prompt shows only `minutes`), and
   each set becomes `[reps, work_min, rest_min, zone]`.
7. **National team.** Club names become codes, and `crew` is removed for other clubs' places.

Seed 3, week 1: the raw observation is 9,590 characters as compact JSON; `compact` makes it 4,562.

### 1.4 `build_prompt(obs, notebook)` (`coaches.py:188-191`)

Returns exactly:

```
{RULES}\n\n{FORMAT_NOTE}\n\nYOUR NOTEBOOK FROM EARLIER TURNS:\n{notebook or '(empty)'}\n\nCURRENT SITUATION (JSON):\n{compact(obs) as JSON}\n
```

- The JSON uses `separators=(',', ':')`, default `ensure_ascii=True`, keys in insertion order.
- Any falsy notebook (`""`, `None`) prints `(empty)`.
- `FORMAT_NOTE` is 536 characters.
- Sizes (seed 3): week 1 with an empty notebook 13,445 characters; with a full notebook (then 1,500 characters; now 1,200)
  14,938. Over a whole demo season with a full notebook the largest is 19,761 (week 41). Seeds 1, 5 and 7
  reach 20,096, 20,146 and 20,020; `test_prompt_stays_short` (seed 11, limit 20,000) passes with 19,964.
- Both coaches get the same `RULES` and `FORMAT_NOTE`; only their own observation and notebook differ.

### 1.5 Decision JSON schema

The schema the prompt asks for. Every key is optional; `World._sanitise` (`engine.py:311`) drops anything of
the wrong type.

| Key | Type | Meaning |
|---|---|---|
| `workouts` | object: name -> workout | New or changed workouts, merged into the club library |
| workout | `{"mode": "water"\|"drills"\|"gym", "warmup_min": num, "cooldown_min": num, "sets": [set, ...]}` | up to 8 sets; validated by `tr.clean_workout` |
| set | `{"reps": int, "work_min": num, "rest_min": num, "zone": 1-6}` | |
| `plans` | object: athlete id -> `{"week": [7 strings], "load": number}` | each day a workout name, `"rest"`, or `"a+b"`; validated by `tr.clean_plan` |
| `entries` | object: event -> list of boats; boat = list of athlete ids | event ids are `M_`/`W_` + a key of `engine.BOATS` |
| `upgrades` | list of facility names | `gym`, `boats`, `physio`, `coaching`, `scouting` |
| `reasoning` | string | not read by the engine; printed by `run.py:164` and shown in the report |
| `notebook` | string | stored by `run.py:87-89`, see 1.10 |

Bots send `workouts`, `plans`, `entries`, `upgrades` only.

### 1.6 `extract_json(text)` (`coaches.py:198-215`)

1. Keeps only `text[:200_000]`.
2. Builds `json.JSONDecoder(parse_constant=lambda _: None, parse_float=finite)`: `NaN`, `Infinity`,
   `-Infinity` become `None`; any number with a fraction or exponent that is not finite (e.g. `1e999`) becomes
   `None`. JSON integers do not go through `parse_float`; `tr._number` handles ints too big for a float.
3. Scans every `{` from left to right and tries `decoder.raw_decode(text, start)` at each one.
4. Returns the **first** decoded value that is a `dict` with at least one top-level key from `DECISION_KEYS`.
   The values are not checked.
5. `JSONDecodeError` at a position is ignored. Any other exception propagates.
6. If nothing qualifies: `ValueError("no decision JSON in reply: " + text[:300])`.

| Reply | Result |
|---|---|
| `Sure {not json} ```json {"plans": {}, "reasoning": "ok"} ``` done` | the fenced object (`test_reply_parsing`) |
| `{"reasoning": "rest week"}`, `{"upgrades": ["gym"]}` | accepted (`test_reply_with_only_one_key`) |
| `{"workouts": 1} {"plans": 2}` | `{"workouts": 1}`: the first match wins |
| `{"answer": {"plans": {}}, "x": 1}` | `{"plans": {}}`: the outer object has no decision key, so the scan reaches the nested one |
| a broken or cut-off outer object containing `{"workouts": ...}` | the inner object |
| `{"training": {}}` | `ValueError` (`test_obsolete_training_reply_is_not_a_decision`) |
| an object that starts after character 200,000 | `ValueError` (`test_reply_length_cap`) |
| `{"plans": ` followed by 100,000 `[` | `RecursionError`, a subclass of `RuntimeError`, so `ai_decide` catches it |

### 1.7 The CLI calls

Both run through `_run(cmd, prompt, cwd)` (`coaches.py:218-223`):

```python
subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
               errors="replace", cwd=cwd, timeout=TIMEOUT)
```

- The prompt goes in on **stdin**; output is decoded as UTF-8 with undecodable bytes replaced.
- A non-zero exit raises `RuntimeError(f"exit {code}: {last 800 chars of stderr, or of stdout if stderr is empty}")`.
- After 600 s `subprocess.run` kills the child and raises `subprocess.TimeoutExpired`.

`_exe(name)` (`coaches.py:226-230`) resolves the executable with `shutil.which`, else
`RuntimeError("'<name>' command not found on PATH")`. Each call runs in a fresh
`tempfile.TemporaryDirectory()`, deleted afterwards. Calls are stateless: only the notebook inside the
prompt carries over.

The flag descriptions below are what each flag is **meant** to do, going by the names and comments in the
code. They are not checked against any CLI version, and no test runs either CLI.

#### Claude (`ask_claude`, `coaches.py:233-239`)

```
<path to claude> -p --tools "" --safe-mode --strict-mcp-config --no-session-persistence --output-format text [--model <model>]
```

| Flag | Intended effect |
|---|---|
| `-p` | non-interactive print mode: read the prompt from stdin, print the answer, exit |
| `--tools ""` | an empty tool list |
| `--safe-mode` | a restricted start-up mode (the code relies on its name only) |
| `--strict-mcp-config` | only MCP servers given by `--mcp-config`; none are given |
| `--no-session-persistence` | do not save the conversation |
| `--output-format text` | stdout is just the reply text |
| `--model <m>` | only if `--claude-model` was given |

There is no audit of the Claude reply.

#### Codex (`ask_codex`, `coaches.py:261-272`)

```
<path to codex> exec --skip-git-repo-check --ephemeral --ignore-user-config --sandbox read-only
  -c web_search="disabled" --json -C <tempdir> -o <tempdir>/reply.txt
  --disable <feature> (once per CODEX_OFF entry) [-m <model>] -
```

| Flag | Intended effect |
|---|---|
| `exec` | non-interactive run |
| `--skip-git-repo-check` | allow the temp folder, which is not a git repository |
| `--ephemeral` | do not persist the session |
| `--ignore-user-config` | do not load the user's Codex configuration |
| `--sandbox read-only` | commands may not write files (reading relies on the shell tools being disabled) |
| `-c web_search="disabled"` | web search off |
| `--json` | JSON-lines event log on stdout (used only for the audit) |
| `-C <tempdir>`, `-o <file>` | working directory; the final message is written to this file, which is the reply |
| `--disable <feature>` | `shell_tool`, `unified_exec`, `apps`, `plugins`, `remote_plugin`, `multi_agent`, `hooks`, `memories`, `goals`, `image_generation`, `browser_use`, `browser_use_external`, `browser_use_full_cdp_access`, `in_app_browser`, `computer_use`, `view_image`, `sleep_tool`, `tool_suggest`, `skill_search`, `skill_mcp_dependency_install`, `workspace_dependencies` |
| `-m <m>` | only if `--codex-model` was given |
| `-` | read the prompt from stdin |

After a successful exit, `audit_codex(stdout)` runs, then the reply file is read. A missing file raises
`FileNotFoundError` (an `OSError`), invalid UTF-8 `UnicodeDecodeError` (a `ValueError`); both are caught by
`ai_decide`.

#### Codex event audit (`audit_codex`, `coaches.py:250-258`)

For each stdout line: `json.loads(line).get("item")`; lines that are not JSON objects are skipped. If `item`
is a dict whose `type` is not in `CODEX_ALLOWED_ITEMS`, raise
`RuntimeError("Codex used a tool (<type>); reply rejected")`. An item with no `type` is rejected. Events
without an `item` pass. The audit runs after the process has finished: it detects tool use, it does not
prevent it.

#### Isolation is configuration, not a proven sandbox

The module docstring says so itself (`coaches.py:1-6`). The code provides an empty temporary working
directory, flags asking for no tools, MCP servers or persistence, a read-only Codex sandbox and an
after-the-fact audit of Codex's events. It depends on the installed CLI versions honouring those flags.

### 1.8 `ai_decide(kind, obs, notebook, model=None)` (`coaches.py:278-287`)

1. `prompt = build_prompt(obs, notebook)`.
2. Up to **2 attempts** with the same prompt: `extract_json(AI[kind](prompt, model))`.
3. Success returns `(decision, None)`.
4. Catches `RuntimeError` (includes `RecursionError`, CLI not found, non-zero exit, audit failure),
   `ValueError` (includes no decision JSON and `UnicodeDecodeError`), `OSError` and
   `subprocess.TimeoutExpired`. The error string is `f"{type(e).__name__}: {e}"` cut to 900 characters;
   only the last attempt's error is kept.
5. After two failures returns `(None, error)`. Anything else (e.g. `KeyError` for an unknown `kind`,
   `KeyboardInterrupt`) propagates.

Worst case per coach per week: 2 x 600 s = 20 minutes. The two coaches run in parallel.

### 1.9 Retries and failure, end to end

A failed attempt is retried once inside `ai_decide`. If a seat still fails, `run.play_turn` keeps the other
seat's answer in `record["pending"]`, does **not** step the world, and `run.main` saves the record and stops.
On `--resume` only the failed seat is asked again and the kept answer is used, so the seat that answered
gets no second try (section 3.3).

### 1.10 Notebooks

- Stored in `record["notebooks"][club_id]`, initially `""` (`run.py:139`).
- Updated in `play_turn` (`run.py:85-89`) only once **both** seats have answered for the week, and only when
  `decision["notebook"]` is a `str`; it is cut to 1,200 characters. A missing or non-string notebook keeps
  the previous one; an empty string clears it.
- The full notebook also stays inside the logged decision (`log[].decisions`) in the JSON record.
- Only the coach's own notebook goes into its prompt. The HTML report does not contain notebooks: it keeps
  only `reasoning` from each decision (`viewer._compact_log`).

---

## 2. bots.py

Six clubs, one per personality. Bots get the same observation as the AI coaches (the uncompacted form),
send the same decision format and go through the same validation. The module docstring says their weekly
volume is set near the 10-13 hours a week reported for national-level sprint kayakers (Matzka et al. 2022),
scaled down for juniors.

### 2.1 Personalities (`bots.py:9-24`)

| Key (club id) | Club name | `volume` | `ease_above` | `reserve` | `facilities` priority |
|---|---|---|---|---|---|
| `grinder` | Ironwater Canoe Club | 1.15 | 60 | 6000 | gym, physio, coaching |
| `racer` | Goldcrest Paddlers | 1.0 | 45 | 3000 | boats, gym, coaching, physio |
| `academy` | Heron Youth Kayak Club | 0.95 | 42 | 7000 | scouting, coaching, gym, physio |
| `cautious` | Millpond Boating Society | 0.8 | 35 | 15000 | physio, boats, coaching |
| `engineer` | Carbon Blade KC | 1.0 | 40 | 5000 | boats, coaching, physio, gym |
| `balanced` | Riverside Kayak Club | 1.05 | 42 | 8000 | coaching, gym, physio, boats, scouting |

`volume` scales the load factor; `ease_above` is the fatigue score above which load is cut by 25%;
`reserve` is the cash kept after an upgrade; `facilities` is the upgrade priority. In `--demo` mode both AI
seats play as `balanced`.

### 2.2 Workout library (`bots.py:27-42`)

Built with `_w(mode, warmup, cooldown, *sets)`, each set `(reps, work_min, rest_min, zone)`.

| Name | Mode | Warm/cool | Sets | Minutes | TRIMP men / women |
|---|---|---|---|---|---|
| `recovery` | water | 5/5 | 1 x 25 min Z1 | 35 | 35.4 / 41.5 |
| `aerobic` | water | 10/5 | 1 x 50 min Z2 | 65 | 87.6 / 100.5 |
| `long` | water | 10/0 | 1 x 90 min Z2 | 100 | 140.5 / 160.8 |
| `tempo` | water | 15/10 | 3 x 12 min Z3, rest 3 | 67 | 103.2 / 116.8 |
| `threshold` | water | 15/10 | 4 x 6 min Z4, rest 2 | 55 | 97.1 / 108.1 |
| `vo2` | water | 15/10 | 6 x 3 min Z5, rest 2 | 53 | 101.5 / 111.4 |
| `sprint` | water | 20/10 | 10 x 0.25 min Z6, rest 2.5; 4 x 0.75 min Z6, rest 4 | 70 | 79.9 / 91.7 |
| `drills` | drills | 10/5 | 6 x 6 min Z1, rest 1 | 56 | 55.8 / 65.4 |
| `gym` | gym | 10/5 | 6 x 6 min Z3, rest 3 | 66 | 100.6 / 113.9 |

The whole `LIBRARY` is sent as `workouts` every week. `drills` and `gym` replace the engine's default
workouts of the same name, so a bot club's library is these 9 plus the default `steady` (10 of 16).

### 2.3 Phase weeks (`bots.py:44-50`)

Keyed by `obs["training_phase"]`; every athlete in a bot club gets the same week.

| Phase | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| winter | aerobic+gym | tempo | long | drills+gym | rest | long | aerobic |
| spring | aerobic+gym | threshold | long | drills+gym | rest | vo2+aerobic | long |
| summer | aerobic+gym | vo2 | aerobic+drills | sprint+gym | rest | threshold | long |
| off-season | rest | drills | gym | recovery | rest | aerobic | rest |

At load 1.0 for a man (from CTL = ATL = 100):

| Phase | Hours | TRIMP men / women | Monotony | Stimulus endurance / sprint / technique / strength |
|---|---|---|---|---|
| winter | 9.75 | 816.7 / 932.7 | 2.06 | 370.0 / 0 / 254.8 / 87.8 |
| spring | 10.43 | 912.0 / 1035.4 | 2.15 | 401.6 / 11.4 / 259.0 / 88.1 |
| summer | 9.93 | 851.4 / 966.3 | 2.05 | 320.2 / 20.2 / 219.9 / 86.4 |
| off-season | 3.70 | 279.5 / 321.3 | 1.01 | 89.3 / 0 / 112.1 / 39.8 |

`CYCLE = [0.95, 1.05, 1.15, 0.75]` (`bots.py:50`): three building weeks and one easier week.

### 2.4 `decide(obs, personality)` step by step (`bots.py:53-103`)

Inputs read: `your_club` (athletes, money, facilities, upgrade costs, income, running costs),
`meet_this_week`, `next_meets`, `week` and `training_phase`. Bots ignore the league table, last meet, weather
forecast, crew cohesion, current plans, news, morale, form, potential range and national-team status.

```
coming = next_meets[0] or None; soon = coming.weeks_away (99 if none)
big    = coming exists and its name starts with "National"        # both selection meets and the championships
```

**Load per athlete** (`bots.py:62-74`):

1. `scale = volume * min(1.0, load_tolerance_per_day / 130)`. Men's tolerance reaches 130 only from age 21
   (physio 1), women's from 19, so mostly juniors are scaled down.
2. If `fatigue > ease_above`: `scale *= 0.75`.
3. `shape`: meet this week -> 0.55 if `big` else 0.75; meet next week (`soon == 1`) -> 0.8 if `big` else 0.9;
   otherwise `CYCLE[week % 4]`.
4. `plan = {"week": PHASE_WEEKS[phase], "load": round(max(0.3, shape * scale), 2)}`.

The largest factor is grinder 1.15 x 1.15 = 1.32, inside 0.3-1.4. Example (seed 3, week 1, `balanced`):
a 16-year-old man (tolerance 95) gets `1.05 x 95/130 x 1.05 = 0.81`; a 20-year-old woman (tolerance 140.5)
gets `1.05 x 1.05 = 1.1`.

**Entries** (`bots.py:76-93`), only if there is a meet this week:

```
for number in 0, 1:                          # all first boats, then all second boats
    for event in EVENTS order:
        pool = athletes with gender == event[0], unavailable_weeks == 0,
               not already in a boat of this event, used(id) < 3
        sort pool by score, highest first (stable)
        if len(pool) >= crew size: enter the top `size` as one boat, used(id) += 1 each
```

`score(a) = sum(a[skill] * weight) * (1 - fatigue / 450) - 4 * used(a)`. The `-4` per event already entered
spreads athletes across events. With 10 men and 10 women a bot fills every boat (18 seats per gender), so
every event has 16 boats and is raced with heats.

**Upgrade** (`bots.py:95-101`), at most one a week:

1. `net = income - running costs`. No upgrade unless `net > 70` (an upgrade adds 70 a week of upkeep).
2. Candidates: facilities in the priority list that are below level 5.
3. Pick `min((current level, priority index, name))`.
4. Upgrade only if `money - cost > reserve`.

Week 1 (seed 3): money 25,000, every upgrade 12,000, net 390. `grinder` buys gym, `racer` boats, `academy`
scouting, `engineer` boats, `balanced` coaching; `cautious` buys nothing (13,000 left is not above 15,000).

Returns `{"workouts": LIBRARY, "plans": plans, "entries": entries, "upgrades": upgrades}`. It is a pure
function of the observation and the personality, which `replay` depends on.

---

## 3. run.py

### 3.1 CLI (`run.py:118-130`)

| Option | Default | Meaning |
|---|---|---|
| `--seasons N` | 1 | seasons in a new match; stored as `max(1, N)` |
| `--seed N` | random in 1..999,999 | world seed for a new match |
| `--demo` | off | no AI calls; both AI seats play the `balanced` bot |
| `--resume PATH` | none | load a saved record and continue |
| `--turns N` | none | stop after N weeks **played in this invocation** |
| `--claude-model M` | none | passed as `--model M` |
| `--codex-model M` | none | passed as `-m M` |

On `--resume` only `--turns` has an effect; `seasons`, `seed`, `demo` and the models come from the saved
record. stdout is reconfigured to UTF-8 with replacement.

`AI_CLUBS = {"claude": "Otterburn Kayak Club", "codex": "Kingfisher Paddlers"}` (`run.py:23`): neutral names,
so neither coach can tell which rival is the other AI (`test_neutral_ai_club_names`).

### 3.2 `new_world(seed, seasons)` (`run.py:26-28`)

`World(seed, seasons, clubs)` with clubs in this order: `claude`, `codex`, then the six bots in
`PERSONALITIES` order (`grinder`, `racer`, `academy`, `cautious`, `engineer`, `balanced`).

### 3.3 `play_turn(world, record, demo, models)` (`run.py:55-98`)

1. `observations` for all eight clubs, before anything changes. Bot decisions from them.
2. `pending = record.setdefault("pending", {})`; a pending entry for a different `(season, turn)` is cleared.
3. **demo**: `bots.decide(obs, "balanced")` for both AI seats.
4. **live**: `answered` = the pending decisions; only seats not in `answered` are asked, in parallel
   (`ThreadPoolExecutor(max_workers=2)`; the `with` block waits for both). If any seat failed:
   `record["pending"] = {"season", "turn", "decisions": answered}` and return
   `{"season", "turn", "errors": {...}}` **without stepping the world**. Otherwise clear `pending`, use the
   answers and update notebooks (1.10).
5. `entry = {"season", "turn", "decisions": {claude, codex}, "errors": {}}`. Only the AI seats' decisions
   are logged: the full parsed reply (with `reasoning` and `notebook`), or the bot dict in demo mode.
6. Before stepping: `squads` (a shallow copy of each AI club's athlete list) and `rested` (ids with
   `injured > 0`, the athletes who will be `out` this week).
7. `world.step(decisions)`; then `entry["news"]` and `entry["training"]` for the AI clubs.

Tested with a fake `ai_decide` (`RunTests`): a failed Codex seat leaves the world at week 1 with Claude's
answer pending and Claude's notebook unchanged; on the next call only Codex is asked and Claude's first
answer is used.

### 3.4 Training snapshot (`training_snapshot`, `run.py:31-52`)

For the report. For each athlete in the pre-step squad list:

- `source`: `"out"` if in `rested` (plan shown as 7 rest days, load 1.0); `"coach"` if the club has a stored
  plan for the id after the step; otherwise `"default"` (`DEFAULT_PLAN` cleaned against the club's library).
- `week` as strings (`"a+b"`, empty day -> `"rest"`), `load`.
- From the athlete after the step: `trimp_by_day`, `weekly_trimp`, `minutes`, `missed`
  (`sessions_missed`), `ratio`, `monotony`, `ctl`, `atl`, `tsb` (1 dp), `fatigue` (integer).

Plus `library`: every workout in the club's library after the step, with `minutes`, `trimp_men`,
`trimp_women`. Example row (demo, seed 3, week 1):

```json
{"id": "A1", "name": "Tomas Calloway", "gender": "M", "source": "coach",
 "week": ["aerobic+gym", "tempo", "long", "drills+gym", "rest", "long", "aerobic"], "load": 0.81,
 "trimp_by_day": [153, 84, 114, 127, 0, 114, 71], "weekly_trimp": 662, "minutes": 474, "missed": 0,
 "ratio": 0.95, "monotony": 2.1, "ctl": 99.0, "atl": 93.0, "tsb": 6.0, "fatigue": 13}
```

### 3.5 Saved record format

`runs/<demo|match>-<seed>.json` under the folder that holds `run.py`; `-2`, `-3`, ... is appended if the
name exists. The report is the same path with `.html`. Written with `json.dumps(record, indent=1)`.

```json
{
 "seed": 3, "seasons": 1, "demo": true,
 "models": {"claude": null, "codex": null},
 "notebooks": {"claude": "", "codex": ""},
 "log": [
  {"season": 1, "turn": 1,
   "decisions": {"claude": {"workouts": {}, "plans": {}, "entries": {}, "upgrades": []}, "codex": {}},
   "errors": {},
   "news": {"claude": ["Upgraded coaching to level 2.", "..."], "codex": ["..."]},
   "training": {"claude": {"athletes": [], "library": {}}, "codex": {}}}
 ],
 "pending": {}
}
```

(Values shortened.) `notebooks` holds the latest notebook of each coach. `errors` is always `{}` in the log,
because a week with an error is never appended. `pending` holds a kept answer between a failure and the
resume.

### 3.6 Saving and replay

**`save(path, record)`** (`run.py:112-115`) writes `<name>.tmp` and `os.replace`s it over the real file, so
the JSON on disk is always complete. The HTML report is written directly, not atomically.

**`replay(record)`** (`run.py:101-109`): `new_world(seed, seasons)`, then for each log entry compute the six
bot decisions from the current observation, overlay `entry["decisions"]` and `world.step`. It never calls an
AI and ignores `pending`, `news` and `training`. It is exact because all randomness comes from
`World.rng(*key)`, bots are deterministic, and the logged decisions are plain JSON values that the engine
does not modify. It is exact **only with the same code version**: resuming after editing `engine.py`,
`training.py` or `bots.py` gives a different world from the one the coaches saw, with no warning.

### 3.7 `main` loop (`run.py:149-183`)

Each week: print `--- Season <s>, week <w>, <dd Mon> (<n>/<total>)` plus ` : <meet name>` on a meet week,
`entry = play_turn(...)`, then for each AI seat print `!! <name> FAILED to answer: <error>` or (live only)
the first 300 characters of `reasoning`.

If `entry["errors"]` is not empty: save the record (with `pending`), print "Stopped so neither coach loses a
week to a technical fault." and the command `python run.py --resume runs/<file name>`, rewrite the report
and exit with code 1.

Otherwise: append the entry, save, rewrite the report, `played += 1`, and after a meet week print both AI
clubs' total points. The loop ends when the world is finished or `played == --turns`; then the standings are
printed as "FINAL STANDINGS" or "STANDINGS SO FAR", followed by the report path.

### 3.8 Demo check

`python run.py --demo --seed 3 --turns 2` plays weeks 1 and 2, writes `runs/demo-3.json` (93 KB) and
`runs/demo-3.html` (49 KB), and prints "STANDINGS SO FAR" with every club on 0 points; `replay` of that file
gives a world at season 1, week 3. A full one-season demo with seed 3 takes about 4 seconds, writes a 2.4 MB
record and a 593 KB report, and ends with Ironwater Canoe Club first on 507 points and Goldcrest Paddlers
last on 172.

---

## 4. Quirks and known issues

Each item can be checked in the code or with a short snippet.

1. **Isolation is configuration only** (1.7). Claude replies are not audited at all; the Codex audit is
   after the fact and depends on the event format (if items stop appearing under `item`, every line passes).
2. **Pointless retries.** A missing CLI (`_exe`) or a reply the model will repeat is retried with the
   identical prompt.
3. **Uncaught exceptions end the program.** Anything `ai_decide` does not catch (e.g. `KeyboardInterrupt`)
   propagates from `job.result()`; the current week is lost and no `pending` answer is saved, but earlier
   saved weeks are safe.
4. **Resume ignores most options** (3.1), and the printed resume command is always `runs/<file name>` even
   if the record was loaded from somewhere else.
5. **Resume after a code change silently diverges** (3.6).
6. **`extract_json` takes nested or partial objects** with any decision key, and the first match wins even
   if the reply later sends a corrected object. A reply holding only `{"notebook": "..."}` is a valid
   decision that changes nothing.
7. **Hand-typed numbers in `RULES`** (1.2) will not follow a constant change. The meet dates are season 1's,
   so later seasons' dates can differ by a few days.
8. **The prompt hides each workout's TRIMP.** `compact` removes `trimp_men` and `trimp_women` from the
   library, so a coach sees only minutes and must work TRIMP out from the formula (athletes' weekly TRIMP is
   still shown). The bots' observation keeps them, but the bots do not use them.
9. **Club codes are not stable.** `C1` ... `C8` follow the current league order, so the same code can mean a
   different club next week; only `club_codes` ties a code to a name.
10. **The prompt-size test has little margin.** Seed 11 peaks at 19,964 characters against the 20,000 limit,
    and seeds 1, 5 and 7 go over it (1.4).
11. **Bots cannot see this week's illness or injury.** They skip only `unavailable_weeks > 0`, so a paddler
    who falls ill or is injured in a meet week gets the bot's boat refused (the whole crew for K2 and K4).
12. **Bot training has blind spots.** One week shape for the whole squad; the winter and off-season weeks
    have no sprint stimulus, so sprint fades 0.25 a week; the winter, spring and summer weeks have monotony
    just above 2 (2.05-2.15), which raises illness chance a little every week.
13. **Bots ignore weather, selection and entry cost** and always fill every boat, so every event at every
    meet has 16 boats and heats.
14. **Demo mode never exercises `coaches.py`.** A demo run says nothing about whether the live CLIs, flags or
    parsing work.
15. **The HTML report is not written atomically**, unlike the JSON record.
