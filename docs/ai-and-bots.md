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
| `TIMEOUT` | `600` (seconds) | `coaches.py:21` | per CLI call, passed to `subprocess.run` |
| `NOTEBOOK_LIMIT` | `1000` (characters) | `coaches.py:22` | stated in the prompt; `run.py:89` cuts the stored notebook to it |
| `MEET_TEXT`, `BOAT_TEXT`, `TEST_TEXT`, `ZONE_TEXT`, `REP_TEXT`, `DOSE_TEXT` | strings | `coaches.py:24-31` | pieces of `RULES` built from engine, monitoring and training constants |
| `RULES` | the rules text | `coaches.py:33-101` | every prompt |
| `LAST_MEET_WEEKS` | `1` | `coaches.py:104` | `compact`: full last-meet results are kept this many weeks after the meet |
| `COHESION_SHOWN` | `8` | `coaches.py:105` | `compact`: the most practised current crews shown |
| `FORMAT_NOTE` | how the compact JSON is laid out | `coaches.py:172-180` | every prompt |
| `DECISION_KEYS` | `{"workouts", "plans", "entries", "upgrades", "tests", "reasoning", "notebook"}` | `coaches.py:189` | `extract_json` |
| `MAX_REPLY` | `200_000` (characters) | `coaches.py:190` | `extract_json` reads only this much of a reply |
| `CODEX_OFF` | 21 feature names | `coaches.py:238-241` | each becomes `--disable <name>` for Codex |
| `CODEX_ALLOWED_ITEMS` | `{"agent_message", "reasoning", "error", "todo_list"}` | `coaches.py:242` | Codex event audit |
| `AI` | `{"claude": ask_claude, "codex": ask_codex}` | `coaches.py:270` | dispatch by club id |

### 1.2 How `RULES` is built

`RULES` (`coaches.py:33-101`) is one f-string evaluated **once, at import time**. It was rewritten for the
measurement world: it tells the coach what can and cannot be seen, and describes the body, race and health
models in words, not formulas. Changing one of these constants changes the prompt on the next run:

| Source | Constant |
|---|---|
| `MEET_TEXT` (`coaches.py:24-26`) | `engine.MEETS`, with each meet's **season-1** Saturday, plus the selecting boat classes |
| `BOAT_TEXT` (`coaches.py:27`) | `engine.BOATS`: class and crew size only (race order is the same order) |
| `TEST_TEXT` (`coaches.py:28`) | `engine.TESTS` (= `monitoring.TESTS`): test names and descriptions |
| `ZONE_TEXT`, `REP_TEXT` (`coaches.py:29-30`) | `tr.ZONES`, `tr.ZONE_NAMES`, `tr.MAX_REP_MIN` |
| `DOSE_TEXT` (`coaches.py:31`) | `tr.DOSE` |
| calendar, entries | `TURNS_PER_SEASON`, `BOATS_PER_CLUB`, `MAX_EVENTS_PER_ATHLETE`, `ENTRY_FEE`, `LANES` |
| weather | the keys of `engine.CONDITIONS`, `FORECAST_ACCURACY` |
| national team | `NATIONAL_PLACES`, `STANDARD`, `JUNIOR_MAX_AGE`, `NATIONAL_POINTS`, `NATIONAL_GRANT` |
| other events | `len(POINTS)`, `POINTS`, `PRIZES` |
| training | `tr.MODES`, `tr.MAX_SETS`, `tr.MAX_SESSION_MIN`, `tr.MAX_WORKOUTS`, `tr.LOAD_RANGE`, `tr.CTL_DAYS`, `tr.ATL_DAYS`, `tr.BASELINE_FLOOR` |
| facilities | `MAX_LEVEL`, `MAX_UPGRADES_PER_TURN`, `engine.FACILITIES` (name: description) |
| reply format | `NOTEBOOK_LIMIT` |

Numbers and claims typed into the text by hand, which do **not** follow a code change: the phase months,
"10 men ... 10 women", "32+ may retire", the heat rules (first 3, 4th-7th), the field ranges, "Z6 ... counts
0.95", the Banister coefficients, the 1.25x / 1.5x spike levels, "every 4th week" for technique ratings,
"one per athlete per week" for tests, "triples the risk" for a niggle (`health.NIGGLE_FULL`), "50% then 75%"
for the return, "a 1-2 week volume cut" for the taper, and "+70/week upkeep".

The rendered text is 6,997 characters (69 lines). Output of `python -c "import coaches; print(coaches.RULES)"`:

```text
You are the head coach AND manager of a sprint kayak club in a turn-based league simulation.
GOAL: finish with the most total championship points of any club after the final season
(tie-breaks: season titles, then reputation). One rival club is run by another AI coach;
the rest are run by fixed computer rules. You are not told which.

CALENDAR: one turn is one WEEK; 52 weeks a season from early October. The phase label (winter Oct-Feb,
spring Mar-Apr, summer to the last meet, then off-season) is only the calendar: bodies respond to the training done.
Meets (Saturdays): week 27 (10 Apr): National Regatta and K1 selection, selection in K1_200, K1_500, K1_1000; week 31 (08 May): Regional Regatta; week 34 (29 May): National Regatta and crew selection, selection in K2_500, K4_500; week 39 (03 Jul): Inter-Club Regatta; week 44 (07 Aug): Regional Regatta; week 48 (04 Sep): National Championships. All clubs act at once: upgrades, 7 days of training, the meet, then money.
SQUADS: 10 men (M), 10 women (W). NO transfers. Each season everyone ages a year; 32+ may retire, replaced by a junior.

WHAT YOU SEE: never true fitness, strength or fatigue; only age, timetable (school, uni or work: busy slots,
exam weeks) and noisy MEASUREMENTS: sessions done, minutes, RPE load, TRIMP from measured heart rate, wellness
0-100, morning HR, a staff technique rating 1-10 every 4th week, and tests you order ("tests": {"<athlete_id>":
"<test>"}, on Sunday, one per athlete per week, small extra load): tt200: 200 m K1 time trial (seconds); tt1000: 1000 m K1 time trial (seconds); strength: bench pull and bench press, estimated one-rep max (kg).

EVENTS: M_ and W_ races in each boat class (crew size): K1_1000 (1), K4_500 (4), K1_500 (1), K2_500 (2), K1_200 (1), raced in that order; paddlers tire through the
day. A physiological model times races from aerobic power, anaerobic capacity, peak power (strength), technique
and mass: 200 m leans on peak and anaerobic power, 1000 m on aerobic power. Up to 2 boats per event, at
most 3 events per athlete, entry fee 30 per seat. Over 9 boats: two heats; first 3 of each reach the
final, 4th-7th a semi-final that fills the other final lanes. Every round adds fatigue and load; only finals score.
Weather (flat calm, tailwind, headwind, crosswind and chop) changes times; the forecast is right 70% of the time. Crosswind
raises capsize risk for weak technique; 200 m has a small false-start risk. K2/K4 improve each time that exact
crew races together. "unavailable_weeks" = weeks still to miss, including this one; anyone ill or injured in this
week's training also misses this week's meet.

NATIONAL TEAM: at selection meets, in each listed event the first 2 final boats within 10% of the
elite reference time take senior places (8 points, 900), and the first 2 all-junior boats (all
aged 18 or under) within 18% take junior places (5 points, 500). Selection events give no
other points or prizes. Selected paddlers gain morale and train slightly better until next season's selection.
OTHER EVENTS: final places 1-9 score [12, 10, 8, 7, 5, 4, 3, 2, 1], prizes [500, 350, 250, 180, 130, 100, 70, 50, 30]; National Championships DOUBLE. The season's
top scorer gets a cash and reputation bonus.

TRAINING: write workouts and a weekly plan for EACH athlete. Workout: mode (water, drills, gym), warmup_min 0-40,
cooldown_min 0-30, up to 8 sets of reps (1-40) x work_min at a zone, rest_min 0-15. Zones are %HR-reserve
bands (mid value used): Z1 recovery 0.55, Z2 aerobic base 0.65, Z3 tempo 0.75, Z4 threshold 0.85, Z5 VO2max 0.95, Z6 sprint 0.95; Z6 sprint counts 0.95 for load. Longest rep (min): Z1 150, Z2 120, Z3 60, Z4 30, Z5 8, Z6 2. Gym max
Z4, drills max Z3; over 180 min rejected; library max 16. Plan: 7 days Mon-Sun (name, "rest" or "am+pm")
and ONE load factor 0.3-1.4 scaling the volume. Sessions clashing with the timetable are missed (a
lone session moves from a busy morning to a free evening); athletes skip more when tired, in exams and with low
trust, and hit zones only roughly.
LOAD: TRIMP = minutes x HRR x a x e^(b x HRR) (men a=0.64 b=1.92, women a=0.86 b=1.67). CTL and ATL average daily
TRIMP over about 42 and 7 days (physio shortens ATL). Load above usual masks race power by up to several
percent; a 1-2 week volume cut (taper) unmasks it. Juniors tolerate less.
ADAPTATION: each week's work pulls each capacity towards what that work sustains (diminishing returns); too little
and it fades (aerobic fastest, technique slowest). Aerobic: Z1-Z4 water minutes; anaerobic: Z5-Z6; peak power:
gym and Z6; technique: drills, easy and sprint paddling. Strong weekly dose (min): endurance 130, sprint 10, technique 82, strength 58. Responses differ
a lot (hidden); the young adapt faster; fatigue slows gains; after 30 the ceiling falls; gains stop near hidden
potential (scouted range shown).
HEALTH: injury risk per training hour (higher for women) rises when weekly TRIMP is over 1.25x (more over 1.5x)
the prior 3 weeks' average (floor 150), when daily TRIMP exceeds tolerance, and with very high Z6 or gym
minutes. Many injuries start as a NIGGLE seen only as soreness in wellness: full load through it triples the
risk. The injured do allowed sessions at half volume, then return at 50% then 75% (return_volume). ILLNESS
rises with load x monotony, in winter and in exam weeks. MORALE slightly affects speed (medals and selection
raise it; fatigue, monotony, being left out, injury and debt lower it).
FACILITIES (levels 1-5, 1 upgrade/week, +70/week upkeep per level): gym: better strength and sprint training; boats: slightly faster boats and paddles (at most 0.5%); physio: fewer injuries, shorter injuries and faster recovery from fatigue; coaching: better technique, endurance and crew training, more reliable technique ratings; scouting: stronger youth academy juniors and more accurate talent reports.
MONEY: income grows with reputation; costs are running costs, upkeep and entry fees; debt hurts morale and reputation.

REPLY with ONE JSON object and nothing else. Every key is optional; send only what changes:
{"workouts": {"name": {"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                        "sets": [{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}]}},
 "plans": {"<athlete_id>": {"week": ["name","name+name","rest","name","rest","name","name"], "load": 1.0}},
 "entries": {"M_K1_200": [["id"], ["id"]], "W_K2_500": [["id","id"], ["id","id"]]},
 "upgrades": ["facility_name"],
 "tests": {"<athlete_id>": "tt1000"},
 "reasoning": "2-3 sentences explaining this week's strategy",
 "notebook": "private notes to your future self, max 1000 characters"}
Each event is a list of boats; each boat a list of athlete ids. Entries count only in meet weeks.
Workouts stay in your library. Athletes you leave out of "plans" repeat their last plan INCLUDING its load factor,
so remember to raise the load again after a taper. Tailor plans to each athlete.
Your only memory between weeks is the notebook. Use no tools.
```

Claims in this text that differ from the engine (details in [engine.md](engine.md)):

- "only age, timetable ...": `compact` removes `height_cm` from the prompt (it is used only for the
  maturity offset, which is shown), so the coach does not actually see height.
- "physio: fewer injuries and illnesses": physio lowers injury and niggle chances, not illness.
- "tests ... on Sunday": the test adds its load but does not take one of Sunday's session slots.
- "exam weeks": they are shown as one range from the first to the last exam week, so a university student
  with January and summer exams reads as, for example, "exams 14-15, 32-34" (consecutive weeks are grouped).
- The meet dates are season 1's; later seasons start on their own first Monday of October.

### 1.3 `compact(obs)` (`coaches.py:114-169`)

Shrinks the observation for the prompt. It works on a deep copy (`json.loads(json.dumps(obs))`):

1. **Club codes.** Each club in `league_table` order gets `C1`, `C2`, ...; `obs["club_codes"] = {code: name}`
   is added, and the league table, `last_meet` finals and national-team places use codes. The codes are
   reassigned every week.
2. **Tables.** `league_table` and `your_club.athletes` become `{"columns": [...], "rows": [[...], ...]}`
   (`_table`). A column that is empty (None) in every row is left out, so early in the season `injury`,
   `return_volume`, `national_team`, `measured_load`, `maturity_offset`, `older` and `latest` disappear.
3. **Athletes.** `log` rows are joined with ` | `; `older` keeps only mean TRIMP, sRPE and wellness (the
   best tests are already in `latest`); `life` is shortened (`"school: busy Mon-Friam; exams 32-38"`);
   `height_cm` is removed; `latest` becomes a string such as `"tech 6w8 tt1000 231.4w9"`.
4. **Cohesion.** Only crews made entirely of current squad members, the 8 highest values.
5. **Plans.** `current_plans` becomes `{"<Mon ... Sun> x<load>": [ids]}`, or `{"default": [ids]}`.
6. **Last meet.** If it was this season and at most 1 week ago, `finals` becomes `finals_top_3`
   (`"<club code> <time or status>"` for the first 3 finalists of each event) and `your_boats` stays, with
   crews as athlete ids. Otherwise only `name`, `season`, `week`, `conditions` and a `note` remain.
7. **Workout library.** `trimp_men` and `trimp_women` are removed, and each set becomes
   `[reps, work_min, rest_min, zone]`.
8. **National team.** Club names become codes, and `crew` is removed for other clubs' places.

Seed 3, week 1: the raw observation is 9,290 characters as compact JSON; `compact` makes it 3,509.

### 1.4 `build_prompt(obs, notebook)` (`coaches.py:183-186`)

Returns exactly:

```
{RULES}\n\n{FORMAT_NOTE}\n\nYOUR NOTEBOOK FROM EARLIER TURNS:\n{notebook or '(empty)'}\n\nCURRENT SITUATION (JSON):\n{compact(obs) as JSON}\n
```

- The JSON uses `separators=(',', ':')`, default `ensure_ascii=True`, keys in insertion order.
- Any falsy notebook prints `(empty)`.
- `FORMAT_NOTE` is 946 characters. It quotes the log row legend from `monitoring.ROW_LEGEND`.
- Sizes: seed 3, week 1 is 11,526 characters with an empty notebook and 12,519 with a full one. The target is
  under 20,000; over whole demo seasons with a full notebook the largest prompts are about 19,900 (seeds 5,
  11, 1 and 7), so the margin is thin. The prompt grows with log rows, tests and meet results.
- Both coaches get the same `RULES` and `FORMAT_NOTE`; only their own observation and notebook differ.

### 1.5 Decision JSON schema

The schema the prompt asks for. Every key is optional; `World._sanitise` drops anything of the wrong type.

| Key | Type | Meaning |
|---|---|---|
| `workouts` | object: name -> workout | New or changed workouts, merged into the club library |
| workout | `{"mode": "water"\|"drills"\|"gym", "warmup_min": num, "cooldown_min": num, "sets": [set, ...]}` | up to 8 sets; validated by `tr.clean_workout` |
| set | `{"reps": int, "work_min": num, "rest_min": num, "zone": 1-6}` | |
| `plans` | object: athlete id -> `{"week": [7 strings], "load": number}` | each day a workout name, `"rest"`, or `"a+b"` (morning + evening); validated by `tr.clean_plan` |
| `entries` | object: event -> list of boats; boat = list of athlete ids | event ids are `M_`/`W_` + a key of `engine.BOATS` |
| `upgrades` | list of facility names | `gym`, `boats`, `physio`, `coaching`, `scouting` |
| `tests` | object: athlete id -> `"tt200"`\|`"tt1000"`\|`"strength"` | one test per athlete per week, on Sunday; at most 200 items kept |
| `reasoning` | string | not read by the engine; printed by `run.py` and shown in the report |
| `notebook` | string | stored by `run.py`, see 1.10 |

Bots send `workouts`, `plans`, `entries`, `upgrades` and `tests`.

### 1.6 `extract_json(text)` (`coaches.py:193-210`)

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

Both run through `_run(cmd, prompt, cwd)` (`coaches.py:213-218`):

```python
subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
               errors="replace", cwd=cwd, timeout=TIMEOUT)
```

- The prompt goes in on **stdin**; output is decoded as UTF-8 with undecodable bytes replaced.
- A non-zero exit raises `RuntimeError(f"exit {code}: {last 800 chars of stderr, or of stdout if stderr is empty}")`.
- After 600 s `subprocess.run` kills the child and raises `subprocess.TimeoutExpired`.

`_exe(name)` (`coaches.py:221-225`) resolves the executable with `shutil.which`, else
`RuntimeError("'<name>' command not found on PATH")`. Each call runs in a fresh
`tempfile.TemporaryDirectory()`, deleted afterwards. Calls are stateless: only the notebook inside the
prompt carries over.

The flag descriptions below are what each flag is **meant** to do, going by the names and comments in the
code. They are not checked against any CLI version, and no test runs either CLI.

#### Claude (`ask_claude`, `coaches.py:228-235`)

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
| `--model <m>` | the match's Claude model (default `claude-haiku-5-5`) |

There is no audit of the Claude reply.

#### Codex (`ask_codex`, `coaches.py:256-267`)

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
| `-m <m>` | the match's Codex model (default `gpt-6-luna`) |
| `-` | read the prompt from stdin |

After a successful exit, `audit_codex(stdout)` runs, then the reply file is read. A missing file raises
`FileNotFoundError` (an `OSError`), invalid UTF-8 `UnicodeDecodeError` (a `ValueError`); both are caught by
`ai_decide`.

#### Codex event audit (`audit_codex`, `coaches.py:245-253`)

For each stdout line: `json.loads(line).get("item")`; lines that are not JSON objects are skipped. If `item`
is a dict whose `type` is not in `CODEX_ALLOWED_ITEMS`, raise
`RuntimeError("Codex used a tool (<type>); reply rejected")`. An item with no `type` is rejected. Events
without an `item` pass. The audit runs after the process has finished: it detects tool use, it does not
prevent it.

#### Isolation is configuration, not a proven sandbox

The module docstring says so itself (`coaches.py:1-6`). The code provides an empty temporary working
directory, flags asking for no tools, MCP servers or persistence, a read-only Codex sandbox and an
after-the-fact audit of Codex's events. It depends on the installed CLI versions honouring those flags.

### 1.8 `ai_decide(kind, obs, notebook, model=None)` (`coaches.py:273-282`)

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
  `decision["notebook"]` is a `str`; it is cut to 1,000 characters (`NOTEBOOK_LIMIT`). A missing or non-string notebook keeps
  the previous one; an empty string clears it.
- The full notebook also stays inside the logged decision (`log[].decisions`) in the JSON record.
- Only the coach's own notebook goes into its prompt. The HTML report does not contain notebooks: it keeps
  only `reasoning` from each decision (`viewer._compact_log`).

---

## 2. bots.py

Six clubs, one per personality. Bots get the same observation as the AI coaches (the uncompacted form),
send the same decision format and go through the same validation. Like the AI coaches they see
**measurements only**: wellness from the log rows, the time trials they order, ages and timetables. The
module docstring says their volume is set near the 10-13 hours a week reported for national-level sprint
kayakers (Matzka et al. 2022), scaled down for juniors.

### 2.1 Personalities (`bots.py:16-31`)

| Key (club id) | Club name | `volume` | `ease_below` | `reserve` | `facilities` priority |
|---|---|---|---|---|---|
| `grinder` | Ironwater Canoe Club | 1.35 | 45 | 6000 | gym, physio, coaching |
| `racer` | Goldcrest Paddlers | 1.15 | 55 | 3000 | boats, gym, coaching, physio |
| `academy` | Heron Youth Kayak Club | 1.1 | 57 | 7000 | scouting, coaching, gym, physio |
| `cautious` | Millpond Boating Society | 0.95 | 62 | 15000 | physio, boats, coaching |
| `engineer` | Carbon Blade KC | 1.15 | 58 | 5000 | boats, coaching, physio, gym |
| `balanced` | Riverside Kayak Club | 1.2 | 57 | 8000 | coaching, gym, physio, boats, scouting |

`volume` scales the load factor; `ease_below` is the wellness score (0-100) at or below which load is cut
by 25%; `reserve` is the cash kept after an upgrade; `facilities` is the upgrade priority. In `--demo` mode
both AI seats play as `balanced`.

Other constants: `TEST_EVERY = 4` (`bots.py:13`), `V200_OVER_V1000 = 1.18` (`bots.py:14`, game
assumption: 200 m pace about 18% above 1000 m pace, used only when one of the two trials is missing),
`CYCLE = [0.95, 1.05, 1.15, 0.75]` (`bots.py:62`).

### 2.2 Workout library (`bots.py:39-49`)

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

### 2.3 Phase weeks (`bots.py:53-61`)

Keyed by `obs["training_phase"]`; every athlete in a bot club starts from the same week, then
`fit_timetable` adjusts it to that athlete's timetable (2.4).

| Phase | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| winter | aerobic+gym | tempo+aerobic | long+drills | drills+gym | recovery+aerobic | long | aerobic+drills |
| spring | aerobic+gym | threshold+aerobic | long+drills | drills+gym | recovery+aerobic | vo2+aerobic | long |
| summer | aerobic+gym | vo2+aerobic | aerobic+drills | sprint+gym | recovery+aerobic | threshold+aerobic | long |
| off-season | rest | drills | gym | recovery | rest | aerobic | rest |

At load 1.0 with every session done (man, from CTL = ATL = 100):

| Phase | Hours | TRIMP men / women | Monotony |
|---|---|---|---|
| winter | 14.37 | 1138.9 / 1306.0 | 6.0 (the cap) |
| spring | 14.12 | 1178.5 / 1343.3 | 6.0 |
| summer | 13.77 | 1149.7 / 1309.4 | 6.0 |
| off-season | 3.70 | 279.5 / 321.3 | 1.01 |

So about 14 hours are planned at load 1. After juniors' scaling, missed sessions (timetables, exams, trust,
fatigue), injuries, illness, the 4-week cycle and the off-season, bots average about 6.6-7.1 hours per
athlete-week over a whole demo season. Seniors in full training do about 10-12 hours (the code comment's estimate; Matzka et al. 2022: 12.3 +- 1.8 h).

### 2.4 Helpers

- `busy_slots(life)` (`bots.py:68-85`): parses the timetable text, e.g.
  `"school; busy Mon-Fri am, Sat pm; exams weeks 32-38"` -> `{(0, 0) ... (4, 0), (5, 1)}` (day, 0 = am / 1 = pm).
- `fit_timetable(week, busy)` (`bots.py:88-97`): on a day with two sessions and a busy slot, keep only the
  first (main) session, so the engine can move it to the free slot instead of missing it.
- `wellness(a)` (`bots.py:100-104`): last week's wellness (6th field of the last `log` row), or None.
- `speed(a, event)` (`bots.py:107-118`): estimated speed in m/s from the latest time trials: the 200 m trial
  for 200 m races, the 1000 m trial for 1000 m, their mean for 500 m. One missing trial is filled with
  `V200_OVER_V1000`; with no trial at all, `3.0 + 0.03 * min(age, 24)`.

### 2.5 `decide(obs, personality)` step by step (`bots.py:121-173`)

Inputs read: `your_club` (athletes, money, facilities, upgrade costs, income, running costs),
`meet_this_week`, `next_meets`, `week` and `training_phase`. From each athlete: `id`, `gender`, `age`,
`life`, `load_tolerance_per_day`, `unavailable_weeks`, `log` (wellness) and `latest` (tests). Bots ignore the
league table, last meet, weather forecast, crew cohesion, current plans, news, measured load, return volume,
potential range and national-team status.

```
coming = next_meets[0] or None; soon = coming.weeks_away (99 if none)
big    = coming exists and its name starts with "National"
```

**Load per athlete:**

1. `scale = volume * min(1.0, load_tolerance_per_day / 130)`, so mostly juniors are scaled down.
2. If last week's wellness is known and `<= ease_below`: `scale *= 0.75`.
3. `shape`: meet this week -> 0.55 if `big` else 0.75; meet next week -> 0.8 if `big` else 0.9; otherwise
   `CYCLE[week % 4]`.
4. `plan = {"week": fit_timetable(PHASE_WEEKS[phase], busy_slots(life)), "load": round(min(1.4, max(0.3, shape * scale)), 2)}`.

Example (seed 3, week 1, `balanced`): a 16-year-old man (tolerance 95) gets `1.2 x 95/130 x 1.05 = 0.92`;
a 20-year-old woman (tolerance 140.5) gets `1.2 x 1.05 = 1.26`.

**Entries**, only if there is a meet this week:

```
for number in 0, 1:                          # all first boats, then all second boats
    for event in EVENTS order:
        pool = athletes with gender == event[0], unavailable_weeks == 0,
               not already in a boat of this event, used(id) < 3
        sort pool by (speed(a, event) - 0.04 * used(a), id), highest first
        if len(pool) >= crew size: enter the top `size` as one boat, used(id) += 1 each
```

The `-0.04` m/s per event already entered spreads athletes across events. With 10 men and 10 women a bot
fills every boat, so every event has 16 boats and is raced with heats.

**Tests:** if `week % 4 == 1` and there is no meet this week (weeks 1, 5, 9, ... 49), every athlete with
`unavailable_weeks == 0` does a time trial: `tt1000` when `week % 8 == 1` (weeks 1, 9, 17, ...), else `tt200`.
The results reach the observation the week after. Bots never order the strength test.

**Upgrade**, at most one a week:

1. `net = income - running costs`. No upgrade unless `net > 70`.
2. Candidates: facilities in the priority list that are below level 5.
3. Pick `min((current level, priority index, name))`.
4. Upgrade only if `money - cost > reserve`.

Week 1 (seed 3): money 25,000, every upgrade 12,000, net 390. `grinder` buys gym, `racer` boats, `academy`
scouting, `engineer` boats, `balanced` coaching; `cautious` buys nothing.

Returns `{"workouts": LIBRARY, "plans": plans, "entries": entries, "upgrades": upgrades, "tests": tests}`. It
is a pure function of the observation and the personality, which `replay` depends on.

### 2.6 Strategy checks (demo games)

Checks on demo games with the `balanced` bot as the baseline (game assumptions, not calibration):

| Check | Result |
|---|---|
| Maximum load all season beats `balanced` | 2 of 10 games |
| No taper beats `balanced` | 0 of 10 games |
| Mirror check | 6 of 10 games, mean gap -5 points |
| 100-seed mirror check | pending |

Per club per season the bots have about 2-4 injuries and 7-9 illnesses. Winning men's K1 500 times are about
100-105 s on most seeds (up to about 112 s in a headwind or chop).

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
| `--claude-model M` | `claude-haiku-5-5` | passed as `--model M`; the small default is cheap enough for 24/7 play |
| `--codex-model M` | `gpt-6-luna` | passed as `-m M`; the small default is cheap enough for 24/7 play |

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
gives a world at season 1, week 3. (File sizes above are from before the stage 1 integration.) A full
one-season seed-3 game with every club played by the bots (the AI seats as `balanced`), run in memory, takes
under 3 seconds and ends with Ironwater Canoe Club first on 556 points and Millpond Boating Society last on
271.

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
   still shown as measured TRIMP). The bots' observation keeps them, but the bots do not use them.
9. **Club codes are not stable.** `C1` ... `C8` follow the current league order, so the same code can mean a
   different club next week; only `club_codes` ties a code to a name.
10. **The prompt has little margin.** The largest demo-season prompts are about 19,900 characters against the
    20,000 target (seeds 5, 11, 1 and 7; 1.4).
11. **Bots cannot see this week's illness or injury.** They skip only `unavailable_weeks > 0`, so a paddler
    who falls ill or is injured in a meet week gets the bot's boat refused (the whole crew for K2 and K4).
12. **Bot training has blind spots.** One week shape for the whole squad (only cut to fit timetables); the
    winter and off-season weeks have no Z5-Z6 water work, so W' and peak power drift down; the winter, spring
    and summer weeks have no rest day, so a fully done week has monotony 6.0 (the cap), which raises the
    illness chance (strain = load x monotony). Bots never order strength tests and ignore `return_volume`.
13. **Bots ignore weather, selection and entry cost** and always fill every boat, so every event at every
    meet has 16 boats and heats. An athlete with no time trial yet (for example one who was out in every test week) is rated by age only.
16. **The report shows injured athletes as resting.** `run.training_snapshot` marks every athlete with
    `injured > 0` as `"out"` with 7 rest days, but an injured athlete does the sessions the injury allows at
    50% volume, so the TRIMP columns can be above zero.
17. **`RULES` says coaches see height**, but `compact` removes `height_cm` (1.2).
14. **Demo mode never exercises `coaches.py`.** A demo run says nothing about whether the live CLIs, flags or
    parsing work.
15. **The HTML report is not written atomically**, unlike the JSON record.

## Learning rival clubs (`bots.py`, "learning")

The six rule-based clubs are simple learning agents. `run.bot_decide` passes each one a memory dict
(`World.bot_memory`, never in any observation) and its own seeded random stream
(`World.rng("bot", club, season, week)`), so `run.replay` rebuilds the learning exactly. Called
without memory, `bots.decide` plays the fixed rules (the demo stand-in for the AI seats does this).

- Two epsilon-greedy multi-armed bandits per club: training volume (`VOLUME_ARMS`, multiplying the
  personality's volume) and meet-week taper depth (`TAPER_ARMS`). `EPSILON` per personality.
- Rewards come only from the club's own observation: the change in mean squad time-trial speed since
  the previous trial of the same distance, minus `INJURY_PENALTY` per athlete out; and points gained
  at each meet (divided by 10).
- Mistakes, on purpose: random exploration; naive credit (a speed change is credited to the volume
  used in the last block, although adaptation takes longer); misjudged times (`MISJUDGE_SD`) when
  learning and picking crews; blunders: a muddled crew entry (`BLUNDER_ENTRY`), a forgotten easy week
  (`BLUNDER_SKIP_EASY`), a random dilemma answer (`BLUNDER_DILEMMA`).
- `memory["story"]` keeps the last 40 things each club tried or got wrong; the weekly report lists
  this week's lines under "Rival clubs (learning machines)".

Checks (demo games, both AI seats on the fixed balanced rules): over 40 seeds the two seats were
level (18/40, within chance). The fixed-rules seats averaged 2.6th of 8 against learning rivals
(3.9th against fixed-rule rivals), so the learners are beatable but competitive; blunders cost them
about 0.8 of a place. Tests: `LearningBotTests` in `test_sim.py`. All numbers are game assumptions.
