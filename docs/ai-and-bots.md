# AI coaches, bots and the match runner

Exact reference for `coaches.py` (the Claude and Codex coaches), `bots.py` (the six rule-based clubs)
and `run.py` (playing, saving, resuming and replaying a match). It describes what the code does, not
what it should do. Line references are `file.py:<line>` and may drift; search for the function name.

Related pages (not repeated here):

- [engine.md](engine.md): `World.observation`, `World.step`, `_sanitise`, `_programme`, `_entries`,
  racing, money and seasons.
- [training.md](training.md): `clean_workout`, `clean_plan`, TRIMP, `simulate_block`, injury risk.
- [report-and-tests.md](report-and-tests.md): `viewer.write_report` and `test_sim.py`.
- [review-findings.md](review-findings.md): open problems from an earlier review.

---

## 1. coaches.py

### 1.1 Constants

| Name | Value | Where | Used for |
|---|---|---|---|
| `TIMEOUT` | `600` (seconds) | `coaches.py:18` | per CLI call, passed to `subprocess.run` |
| `NOTEBOOK_LIMIT` | `1500` (characters) | `coaches.py:19` | stated in the prompt; `run.py:72` truncates to it |
| `CODEX_OFF` | 21 feature names | `coaches.py:147` | each becomes `--disable <name>` for Codex |
| `CODEX_ALLOWED_ITEMS` | `{"agent_message", "reasoning", "error", "todo_list"}` | `coaches.py:151` | Codex event audit |
| `AI` | `{"claude": ask_claude, "codex": ask_codex}` | `coaches.py:179` | dispatch by club id |

### 1.2 How `RULES` is built

`RULES` (`coaches.py:26-95`) is one f-string evaluated **once, at import time**. Changing an engine or
training constant changes the prompt automatically on the next run. It pulls in:

| Placeholder source | Constant |
|---|---|
| `CALENDAR_TEXT` (`coaches.py:21`) | `engine.CALENDAR`: `turn N Month (phase)` plus `: Meet name` if the month has a meet, joined with `; ` |
| `BOAT_TEXT` (`coaches.py:22`) | `engine.BOATS`: crew size and the four skill weights as integer percentages (`int(w * 100)`) |
| race order | `", ".join(BOATS)` (dictionary order of `engine.BOATS`) |
| `PHASE_TEXT` (`coaches.py:24`) | `engine.PHASE_GAIN` |
| entry rules | `BOATS_PER_CLUB`, `MAX_EVENTS_PER_ATHLETE`, `ENTRY_FEE`, `LANES` |
| weather | the keys of `engine.CONDITIONS` |
| trials | `NATIONAL_PLACES`, `NATIONAL_POINTS`, `NATIONAL_GRANT` |
| meets | `len(POINTS)`, `POINTS`, `PRIZES` (printed as Python lists) |
| training | `tr.MODES`, `tr.ZONES`, `tr.ZONE_NAMES`, `tr.MAX_REP_MIN`, `tr.MAX_SESSION_MIN`, `tr.MAX_WORKOUTS`, `tr.WEEK_FACTOR_RANGE`, `tr.REST_HRR`, `tr.CTL_DAYS`, `tr.ATL_DAYS`, `tr.DOSE` |
| facilities | `MAX_LEVEL`, `MAX_UPGRADES_PER_TURN`, `engine.FACILITIES` (name: description) |
| reply format | `NOTEBOOK_LIMIT` |

Some numbers are written into the text by hand and do **not** follow the constants: the Banister
coefficients (`a=0.64 b=1.92`, `a=0.86 b=1.67`; the real values are `tr.BANISTER`), the 1.25x/1.5x
injury spike levels, the monotony threshold 2, "10 men and 10 women", "up to 8 sets", and "a Z6 minute
counts 1.6 toward sprint, a drills minute 1.6 toward technique". If you change those in
`training.py`/`engine.py`, edit `RULES` by hand too.

The rendered text is 7,062 characters. Output of `python -c "import coaches; print(coaches.RULES)"`:

```text
You are the head coach AND manager of a sprint kayak club in a turn-based league simulation.
GOAL: finish with the most total championship points of any club after the final season
(tie-breaks: season titles, then reputation). One rival club is run by another AI coach;
the rest are run by fixed computer rules.

CALENDAR: one turn is one month. turn 1 October (winter); turn 2 November (winter); turn 3 December (winter); turn 4 January (winter); turn 5 February (winter); turn 6 March (spring); turn 7 April (spring): National Team Trials; turn 8 May (summer): Spring Regatta; turn 9 June (summer): Summer Sprint Regatta; turn 10 July (summer): Inter-Club Regatta; turn 11 August (summer): National Championships; turn 12 September (off-season).
All clubs act at the same time. Each turn: facility upgrades, training, the meet (if any), then money.
SQUADS: 10 men (gender M) and 10 women (gender W). There are NO transfers: you cannot sign or release
anyone. Between seasons, older paddlers may retire and are replaced by a youth academy junior.

EVENTS: each boat class is raced by men (prefix M_) and women (prefix W_), e.g. M_K1_200.
Boat classes, with skill weighting sprint/endurance/technique/strength: K1_1000: 1 paddler(s), 10/50/25/15; K4_500: 4 paddler(s), 25/25/35/15; K1_500: 1 paddler(s), 25/30/25/20; K2_500: 2 paddler(s), 25/25/35/15; K1_200: 1 paddler(s), 45/5/20/30.
A day's races run in this order: K1_1000, K4_500, K1_500, K2_500, K1_200, so paddlers tire as the day goes on.
You may enter up to 2 boats per event and at most 3 events per athlete per meet.
Each seat costs an entry fee of 30. With more than 9 boats there are two heats (top 3 go to the
final), a semi-final (places 4-7 of each heat; top 3 go to the final) and the final. Every round adds fatigue.
Weather (flat calm, tailwind, headwind, crosswind and chop) changes times and which skills matter; you get an imperfect forecast.
Crosswind raises capsize risk for weak technique. 200 m races carry a small false-start risk.
K2 and K4 are faster the more often that exact crew has raced together.

NATIONAL TEAM TRIALS (April): a separate selection meet, enter it like any other. Each event has
2 national team places, won by the first 2 boats in its final (both can be yours).
Each place gives your club 8 championship points, a 900 grant and reputation.
Selected paddlers gain morale and train a little better until the next trials. Trials give no other points or prizes.
OTHER MEETS: points for places 1-9: [12, 10, 8, 7, 5, 4, 3, 2, 1]. Prize money: [500, 350, 250, 180, 130, 100, 70, 50, 30]. The August National
Championships pay DOUBLE. The season's top scorer wins a cash and reputation bonus.

TRAINING: you are the coach and must write structured workouts and a weekly plan for EACH athlete.
A workout has a mode (water, drills, gym), warmup_min, cooldown_min and up to 8 sets. A set is
reps x work_min at a zone, with rest_min between reps. Zones are %heart-rate-reserve bands (mid value used):
Z1 recovery 0.55, Z2 aerobic base 0.65, Z3 tempo 0.75, Z4 threshold 0.85, Z5 VO2max 0.95, Z6 sprint 0.95. Z6 is sprint work (counted as 0.95 HRR).
Longest single rep in minutes by zone: {1: 150, 2: 120, 3: 60, 4: 30, 5: 8, 6: 2}. Gym is limited to Z4, drills to Z3.
A session is at most 180 minutes and your library holds at most 14 workouts.
Each athlete plan is a 7-day week (each day a workout name, "rest", or two joined with "+") and 4 weekly
load factors (0.3-1.4) that scale that week. One turn = those 4 weeks, and any meet comes after week 4.
LOAD AND FATIGUE:
TRIMP (Banister) per block of work = minutes x HRR x a x e^(b x HRR); men a=0.64 b=1.92, women a=0.86 b=1.67.
Warm-up and cool-down count at Z1, rests between reps at 0.50 HRR. Racing adds TRIMP too.
Fitness CTL and fatigue ATL are exponential averages of DAILY TRIMP over about 42 and 7 days.
Form TSB = CTL - ATL. The 0-100 fatigue score rises when ATL exceeds CTL or exceeds the athlete's daily load
tolerance (given per athlete; lower for juniors). Race speed improves with fitness and positive form and drops
with fatigue, so taper (reduce load in the last 1-2 weeks) before important meets without detraining too long.
INJURY risk rises when a week is more than 1.25x (much more above 1.5x) the average of the 3 weeks before it,
when mean daily TRIMP exceeds tolerance, and with very high gym or sprint minutes (which TRIMP understates).
MONOTONY (mean/SD of daily load in a week) above 2 raises illness risk: vary hard and easy days.
SKILL GAINS come from the work itself, with diminishing returns each month, and slowed by overload and fatigue:
easy to threshold water work builds endurance; Z5-Z6 builds sprint; drills build technique; gym builds strength.
A skill that gets very little work fades. Rough monthly work minutes for one strong dose: {'endurance': 520, 'sprint': 40, 'technique': 330, 'strength': 230}
(zones and modes are weighted, e.g. a Z6 minute counts 1.6 toward sprint, a drills minute 1.6 toward technique).
How well each skill responds by time of year: winter: sprint x0.7, endurance x1.25, technique x1.0, strength x1.3; spring: sprint x1.05, endurance x1.05, technique x1.15, strength x0.95; summer: sprint x1.25, endurance x0.85, technique x1.05, strength x0.75; off-season: sprint x0.75, endurance x0.85, technique x0.9, strength x0.85.
Winter brings some illness. Young athletes improve fastest. Gains slow near an athlete's hidden potential
(you only see a scouted range). From age 30 athletes decline each season.
FACILITIES (levels 1-5, at most 2 upgrades per turn, higher levels cost upkeep):
gym: better strength and sprint training; boats: faster boats and paddles; physio: fewer injuries and illnesses, faster recovery; coaching: better technique, endurance and crew training; scouting: stronger youth academy juniors and more accurate talent reports.
MONEY: monthly sponsor and membership income grows with reputation. You pay running costs, facility
upkeep and entry fees. Debt damages morale and reputation.

REPLY with ONE JSON object and nothing else:
{"workouts": {"name": {"mode": "water", "warmup_min": 15, "cooldown_min": 10,
                        "sets": [{"reps": 5, "work_min": 4, "rest_min": 2, "zone": 4}]}},
 "plans": {"<athlete_id>": {"week": ["name","name+name","rest","name","rest","name","name"],
                            "load": [1.0, 1.1, 1.2, 0.7]}},
 "entries": {"M_K1_200": [["id"], ["id"]], "W_K2_500": [["id","id"], ["id","id"]]},
 "upgrades": ["facility_name"],
 "reasoning": "2-3 sentences explaining this turn's strategy",
 "notebook": "private notes to your future self, max 1500 characters"}
Each event holds a list of boats and each boat is a list of athlete ids. Entries only count on meet turns.
Workouts stay in your library, so only send new or changed ones. Athletes you leave out of "plans" repeat their
last plan INCLUDING its load factors, so remember to change plans after a taper. Tailor plans to each athlete.
You have no memory between turns except the notebook. Use no tools; decide from the information given.
```

Whether each claim in this text matches the engine is covered in [engine.md](engine.md),
[training.md](training.md) and items 10-13 of [review-findings.md](review-findings.md).

### 1.3 `build_prompt(obs, notebook)` (`coaches.py:98`)

Returns exactly:

```
{RULES}\n\nYOUR NOTEBOOK FROM EARLIER TURNS:\n{notebook or '(empty)'}\n\nCURRENT SITUATION (JSON):\n{obs as JSON}\n
```

- `obs` is `World.observation(club_id)` (`engine.py:194`, see [engine.md](engine.md)), serialised with
  `json.dumps(obs, separators=(',', ':'))`: compact, default `ensure_ascii=True` (non-ASCII is
  `\uXXXX`-escaped), keys in insertion order.
- Any falsy notebook (`""`, `None`) prints `(empty)`. A whitespace-only notebook is printed as is.
- A turn-1 prompt for seed 3 is about 15,800 characters (7,062 rules + about 8,700 observation).
- Both coaches get the same `RULES`; only their own observation and notebook differ.

### 1.4 Decision JSON schema

This is the schema the prompt asks for. Every key is optional to the engine; `World._sanitise`
(`engine.py:250`) drops anything of the wrong type (details in [engine.md](engine.md)).

| Key | Type | Meaning |
|---|---|---|
| `workouts` | object: name -> workout | New or changed workouts, merged into the club library |
| workout | `{"mode": "water"\|"drills"\|"gym", "warmup_min": num, "cooldown_min": num, "sets": [set, ...]}` | up to 8 sets; validated by `tr.clean_workout` |
| set | `{"reps": int, "work_min": num, "rest_min": num, "zone": 1-6}` | |
| `plans` | object: athlete id -> `{"week": [7 strings], "load": [4 numbers]}` | each day is a workout name, `"rest"`, or `"a+b"`; validated by `tr.clean_plan` |
| `entries` | object: event -> list of boats; boat = list of athlete ids | event ids are `M_`/`W_` + a key of `engine.BOATS`, e.g. `W_K4_500` |
| `upgrades` | list of facility names | `gym`, `boats`, `physio`, `coaching`, `scouting` |
| `reasoning` | string | not read by the engine; printed by `run.py:147` and shown in the report |
| `notebook` | string | stored by `run.py:70-72`, see 1.9 |

`extract_json` additionally requires the top-level object to contain `plans` or `workouts`
(see 1.5). Bots send `workouts`, `plans`, `entries`, `upgrades` only.

### 1.5 `extract_json(text)` (`coaches.py:103`)

1. Builds `json.JSONDecoder(parse_constant=lambda _: None, parse_float=finite)` (`coaches.py:109`).
   - `NaN`, `Infinity`, `-Infinity` (the only tokens `parse_constant` sees) become `None`.
   - Every JSON number with a fraction or exponent goes through `finite`: `float(...)`, and if that is
     `inf` (e.g. `1e999`) it becomes `None`.
   - JSON integers do **not** go through `parse_float`. A huge integer such as `10**28` stays a Python
     `int`; `tr._number` handles ints too big for a float (see [training.md](training.md)).
2. Scans every `{` in the text from left to right (`text.find("{")`, then `start + 1`). At each one it
   tries `decoder.raw_decode(text, start)`, which parses one JSON value starting there and ignores
   whatever follows.
3. Returns the **first** successfully decoded value that is a `dict` with a top-level key `plans` or
   `workouts` (`coaches.py:114`). The values of those keys are not checked.
4. `JSONDecodeError` at a position is ignored and the scan moves on. Any other exception propagates.
5. If nothing qualifies: `ValueError("no decision JSON in reply: " + text[:300])`.

Consequences, all checked with small snippets:

| Reply | Result |
|---|---|
| `Sure {not json} ```json {"plans": {}, "reasoning": "ok"} ``` done` | the fenced object (also `test_sim.py:128`) |
| `{"workouts": 1} {"plans": 2}` | `{"workouts": 1}` (first match wins; a later "corrected" object is ignored) |
| `{"answer": {"plans": {}}, "x": 1}` | `{"plans": {}}`: the outer object fails the key test, so the scan reaches the nested one |
| `{"plans": [1, {"workouts": 2}]` (truncated) | `{"workouts": 2}`: an inner object of a broken outer one |
| `{"plans": "s"}` | accepted; the engine later ignores the non-dict `plans` |
| `{"entries": {...}, "upgrades": [...]}` with no `plans`/`workouts` | `ValueError` |
| `{"training": {}}` | `ValueError` (`test_sim.py:135`) |
| an object nested 100,000 levels deep | `RecursionError`. It is a subclass of `RuntimeError`, so `ai_decide` catches it and retries |

### 1.6 The CLI calls

Both run through `_run(cmd, prompt, cwd)` (`coaches.py:122`):

```python
subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
               errors="replace", cwd=cwd, timeout=TIMEOUT)
```

- The prompt goes in on **stdin**. stdout and stderr are captured and decoded as UTF-8 with undecodable
  bytes replaced, so decoding never raises.
- A non-zero exit raises `RuntimeError(f"exit {code}: {last 800 chars of stderr, or of stdout if stderr is empty}")`.
- After `TIMEOUT` seconds `subprocess.run` kills the child and raises `subprocess.TimeoutExpired`.
- Returns stdout.

`_exe(name)` (`coaches.py:130`) resolves the executable with `shutil.which`; if missing it raises
`RuntimeError("'<name>' command not found on PATH")`.

Each call creates a fresh `tempfile.TemporaryDirectory()` that is the child's working directory and is
deleted when the call returns. The calls are stateless: nothing from a previous turn is passed except
the notebook inside the prompt.

The flag descriptions below are what each flag is **meant** to do, going by the flag names and the
comments in the code. This page does not verify them against any CLI version, and no test runs either
CLI (`test_sim.py` only tests `extract_json` and `audit_codex`).

#### Claude (`ask_claude`, `coaches.py:137`)

```
<path to claude> -p --tools "" --safe-mode --strict-mcp-config --no-session-persistence --output-format text [--model <model>]
```

| Flag | Intended effect |
|---|---|
| `-p` | non-interactive print mode: read the prompt (from stdin here), print the answer, exit |
| `--tools ""` | an empty tool list, so no built-in tools (file read, shell, web) are available |
| `--safe-mode` | a restricted start-up mode (the code relies on its name only) |
| `--strict-mcp-config` | use only MCP servers given by `--mcp-config`; none are given, so no MCP servers |
| `--no-session-persistence` | do not save the conversation to disk |
| `--output-format text` | stdout is just the reply text, which goes straight to `extract_json` |
| `--model <m>` | only if `--claude-model` was given to `run.py` |

There is no flag here equivalent to Codex's `--ignore-user-config`, and there is **no audit** of the
Claude reply: with text output there is no event stream to check, so "Use no tools" in `RULES` and the
flags above are the only controls.

#### Codex (`ask_codex`, `coaches.py:165`)

```
<path to codex> exec --skip-git-repo-check --ephemeral --ignore-user-config --sandbox read-only
  -c web_search="disabled" --json -C <tempdir> -o <tempdir>/reply.txt
  --disable shell_tool --disable unified_exec ... (one --disable per CODEX_OFF entry)
  [-m <model>] -
```

| Flag | Intended effect |
|---|---|
| `exec` | non-interactive run |
| `--skip-git-repo-check` | allow running in the temp folder, which is not a git repository |
| `--ephemeral` | do not persist the session |
| `--ignore-user-config` | do not load the user's Codex configuration |
| `--sandbox read-only` | commands may not write files. It does not by itself stop reading files; that relies on the shell tools being disabled |
| `-c web_search="disabled"` | config override turning web search off |
| `--json` | print a JSON-lines event log to stdout (used only for the audit) |
| `-C <tempdir>` | working directory |
| `-o <file>` | write the final agent message to this file; this file, not stdout, is the reply |
| `--disable <feature>` | for each of: `shell_tool`, `unified_exec`, `apps`, `plugins`, `remote_plugin`, `multi_agent`, `hooks`, `memories`, `goals`, `image_generation`, `browser_use`, `browser_use_external`, `browser_use_full_cdp_access`, `in_app_browser`, `computer_use`, `view_image`, `sleep_tool`, `tool_suggest`, `skill_search`, `skill_mcp_dependency_install`, `workspace_dependencies` |
| `-m <m>` | only if `--codex-model` was given |
| `-` | read the prompt from stdin |

After the process exits successfully, `audit_codex(stdout)` runs, then the reply file is read with
`read_text(encoding="utf-8")`. A missing file raises `FileNotFoundError` and invalid UTF-8 raises
`UnicodeDecodeError`; both are caught by `ai_decide` (as `OSError` and `ValueError`).

#### Codex event audit (`audit_codex`, `coaches.py:154`)

For each line of stdout:

1. `json.loads(line).get("item")`. Lines that are not JSON, or JSON that is not an object (e.g. `[1,2]`),
   are skipped.
2. If `item` is a dict and `item.get("type")` is not in `CODEX_ALLOWED_ITEMS`, raise
   `RuntimeError("Codex used a tool (<type>); reply rejected")`.
3. Events without `item` (e.g. `{"type":"turn.started"}`) or with a non-dict `item` pass. An item with
   no `type` is rejected (`type` is `None`).

So `command_execution`, `file_change`, `mcp_tool_call`, `web_search` or any other item type rejects the
whole reply. The audit runs **after** the process has finished, so it detects tool use, it does not
prevent it. If the event format changes so that items are no longer under `item`, every line passes.

#### Isolation is configuration, not a proven sandbox

The `coaches.py` docstring says each coach runs "with tools switched off so it cannot read the referee's
code". What the code actually does is: an empty temporary working directory, CLI flags that ask for no
tools/MCP/persistence, a read-only Codex sandbox, and an after-the-fact audit of Codex's event log. It
depends on the installed CLI versions honouring those flags. Nothing tests it, and the Claude call has
no audit. Treat it as configuration, not a guarantee.

### 1.7 `ai_decide(kind, obs, notebook, model=None)` (`coaches.py:182`)

1. `prompt = build_prompt(obs, notebook)`.
2. Up to **2 attempts** (one retry): `extract_json(AI[kind](prompt, model))`. The same prompt is sent
   both times.
3. On success returns `(decision_dict, None)`.
4. Catches `RuntimeError` (includes `RecursionError`, CLI not found, non-zero exit, Codex audit
   failure), `ValueError` (includes no decision JSON, `UnicodeDecodeError`), `OSError` and
   `subprocess.TimeoutExpired`. The error string is `f"{type(e).__name__}: {e}"` cut to 900 characters.
   Only the last attempt's error is kept.
5. After two failures returns `(None, error_string)`.
6. Any other exception (e.g. `KeyError` for an unknown `kind`) propagates to the caller.

Worst case per coach per turn: 2 x 600 s = 20 minutes. The two coaches run in parallel (see 3.3).

### 1.8 Retries and failure, end to end

A failed attempt is retried once inside `ai_decide`. If both fail, `run.py` does not apply a fallback
decision: it stops the match without saving that turn (see 3.7). The `ai_decide` docstring's "on failure
the club keeps its previous training plan" describes what `World.step` would do with an empty decision,
but `run.py` never commits such a turn.

### 1.9 Notebooks

- Stored in `record["notebooks"][club_id]`, initially `""` (`run.py:121`).
- Updated in `play_turn` (`run.py:70-72`) only when that coach's call succeeded **and**
  `decision["notebook"]` is a `str`; it is cut to `NOTEBOOK_LIMIT` (1500) characters. A missing or
  non-string notebook keeps the previous one; an empty string clears it.
- The full, untruncated notebook also stays inside the logged decision (`entry["decisions"]`).
- Only the coach's own notebook goes into its prompt. `record["notebooks"]` is not in the HTML report
  data, but each turn's notebook text is, inside the logged decisions (`log[].decisions`).

---

## 2. bots.py

Six clubs, one per personality. Bots get exactly the same observation as the AI coaches:
`run.py:55` passes `world.observation(cid)`, the same function the AI prompt is built from. They send
the same decision format and go through the same `World._sanitise` and validation.

### 2.1 Personalities (`bots.py:7`)

| Key (club id) | Club name | `volume` | `ease_above` | `reserve` | `facilities` priority |
|---|---|---|---|---|---|
| `grinder` | Ironwater Canoe Club | 1.15 | 60 | 6000 | gym, physio, coaching |
| `racer` | Goldcrest Paddlers | 1.0 | 45 | 3000 | boats, gym, coaching, physio |
| `academy` | Heron Youth Kayak Club | 0.95 | 42 | 7000 | scouting, coaching, gym, physio |
| `cautious` | Millpond Boating Society | 0.78 | 35 | 15000 | physio, boats, coaching |
| `engineer` | Carbon Blade KC | 1.0 | 40 | 5000 | boats, coaching, physio, gym |
| `balanced` | Riverside Kayak Club | 1.05 | 42 | 8000 | coaching, gym, physio, boats, scouting |

`volume` scales all load factors; `ease_above` is the fatigue score above which load is cut by 30%;
`reserve` is the cash the club keeps after an upgrade; `facilities` is the upgrade priority. In `--demo`
mode both AI seats also play as `balanced`.

### 2.2 Workout library (`bots.py:30`)

Built with `_w(mode, warmup, cooldown, *sets)` (`bots.py:25`), each set `(reps, work_min, rest_min, zone)`.
Minutes and TRIMP are from `tr.duration` and `tr.trimp`.

| Name | Mode | Warm/cool | Sets | Minutes | TRIMP men/women |
|---|---|---|---|---|---|
| `recovery` | water | 5/5 | 1 x 25 min Z1 | 35 | 35 / 41 |
| `aerobic` | water | 10/5 | 1 x 50 min Z2 | 65 | 88 / 101 |
| `tempo` | water | 15/10 | 3 x 12 min Z3, rest 3 | 67 | 103 / 117 |
| `threshold` | water | 15/10 | 4 x 6 min Z4, rest 2 | 55 | 97 / 108 |
| `vo2` | water | 15/10 | 6 x 3 min Z5, rest 2 | 53 | 101 / 111 |
| `sprint` | water | 20/10 | 10 x 0.25 min Z6, rest 2.5; 4 x 0.75 min Z6, rest 4 | 70 | 80 / 92 |
| `drills` | drills | 10/5 | 6 x 6 min Z1, rest 1 | 56 | 56 / 65 |
| `gym` | gym | 10/5 | 6 x 6 min Z3, rest 3 | 66 | 101 / 114 |

The whole `LIBRARY` is sent as `workouts` every turn. `drills` and `gym` replace the engine's default
workouts of the same name, so a bot club's library is these 8 plus the default `steady` (9 of 14).

### 2.3 Phase weeks (`bots.py:41`)

Keyed by `obs["training_phase"]`. Every athlete in a bot club gets the same week.

| Phase | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| winter | gym | aerobic+drills | tempo | gym | rest | aerobic+gym | aerobic |
| spring | gym | threshold | aerobic+drills | vo2 | rest | gym+sprint | aerobic |
| summer | gym | vo2 | aerobic+drills | sprint | rest | threshold+sprint | aerobic |
| off-season | rest | drills | gym | recovery | rest | aerobic | rest |

(Days are positions 1-7; the engine has no weekday names.)

### 2.4 `decide(obs, personality)` step by step (`bots.py:49`)

Inputs read: `obs["your_club"]` (athletes, money, facilities, upgrade costs, income, running costs),
`obs["meet_this_turn"]` and `obs["training_phase"]`. Bots ignore the league table, last meet, weather
forecast, crew cohesion, current plans, news, morale, form, potential range and national-team status.

`big = meet is not None and meet["type"] in ("trials", "championships")` (`bots.py:54`).

**Load per athlete** (`bots.py:57-67`):

1. `scale = volume * min(1.0, load_tolerance_per_day / 100)`. Tolerance rises with age (68 at 16,
   110 from 23 for physio level 1), so only athletes under 100 tolerance (juniors) are scaled down.
2. If `fatigue > ease_above`: `scale *= 0.7`.
3. Shape of the 4 weekly factors:
   - meet this turn and `big`: `[1.0, 1.05, 0.8, 0.5]` (sharp taper)
   - meet this turn, regatta: `[1.0, 1.05, 0.9, 0.7]` (light taper)
   - no meet: `[0.95, 1.05, 1.15, 0.75]` (build then recovery week)
4. `load = [round(f * scale, 2) for f in shape]`; `week = PHASE_WEEKS[phase]`.

The largest possible factor is grinder 1.15 x 1.15 = 1.32, inside the 0.3-1.4 range. Small values can
fall below 0.3 (e.g. a fatigued 16-year-old at `cautious`: 0.78 x 0.68 x 0.7 x 0.5 = 0.19); `tr.clean_plan`
then clamps them to 0.3.

**Entries** (`bots.py:69-86`), only if there is a meet this turn:

```
for number in 0 .. BOATS_PER_CLUB-1:          # all first boats, then all second boats
    for event in EVENTS order:                # M_K1_1000, W_K1_1000, M_K4_500, W_K4_500, M_K1_500,
                                              # W_K1_500, M_K2_500, W_K2_500, M_K1_200, W_K1_200
        pool = athletes with gender == event[0],
               unavailable_turns == 0,
               not already in a boat of this event,
               used(id) < MAX_EVENTS_PER_ATHLETE (3)
        sort pool by score, highest first (stable, so ties keep squad order)
        if len(pool) >= crew size: enter the top `size` athletes as one boat, used(id) += 1 each
```

`score(a) = sum(a[skill] * weight) * (1 - fatigue / 450) - 4 * used(a)`, with the event's
sprint/endurance/technique/strength weights from `engine.BOATS`. The `-4` per event already entered
spreads athletes across events. Weather is ignored. The engine re-validates the entries
(`engine.py:371`) in the same first-boats-then-second-boats order.

**Upgrade** (`bots.py:88-94`), at most one per turn:

1. `net = income_per_turn - running_costs_per_turn`. No upgrade if `net <= 0`.
2. Candidates: facilities in the personality's priority list that appear in `upgrade_costs` (that is,
   below level 5).
3. Pick `min((current level, priority index, name))`: the lowest current level, ties broken by priority.
4. Upgrade only if `money - cost > reserve` (strictly greater).

Turn 1 example (seed 3): money 25,000, every upgrade costs 12,000, income 4,100, running costs 2,400, so
`grinder` buys `gym` (25,000 - 12,000 = 13,000 > 6,000).

Returns `{"workouts": LIBRARY, "plans": plans, "entries": entries, "upgrades": upgrades}`. It is a pure
function of the observation and the personality (no randomness), which `replay` depends on.

---

## 3. run.py

### 3.1 CLI (`run.py:100-108`)

| Option | Default | Meaning |
|---|---|---|
| `--seasons N` | 2 | seasons in a new match; stored as `max(1, N)` |
| `--seed N` | random in 1..999,999 | world seed for a new match |
| `--demo` | off | no AI calls; both AI seats play the `balanced` bot |
| `--resume PATH` | none | load a saved record and continue |
| `--turns N` | none | stop after N turns **played in this invocation** |
| `--claude-model M` | none | passed as `--model M` |
| `--codex-model M` | none | passed as `-m M` |

On `--resume`, only `--turns` has an effect. `seasons`, `seed`, `demo` and the models come from the
saved record; the other options are silently ignored. stdout is reconfigured to UTF-8 with replacement
(`run.py:110`).

The two AI seats are `AI_CLUBS = {"claude": "Claude's Otters", "codex": "Codex Kingfishers"}`
(`run.py:22`).

### 3.2 `new_world(seed, seasons)` (`run.py:25`)

`World(seed, seasons, clubs)` with clubs in this order: `claude`, `codex`, then the six bots in
`PERSONALITIES` order (`grinder`, `racer`, `academy`, `cautious`, `engineer`, `balanced`), each with its
display name. The order matters for athlete ids and dictionary-order tie-breaks (see
[engine.md](engine.md) and review finding 5).

### 3.3 `play_turn(world, record, demo, models)` (`run.py:52`)

1. `observations = {cid: world.observation(cid) for cid in world.clubs}`: all eight, before anything
   changes.
2. Bot decisions: `bots.decide(observations[cid], cid)` for the six bots.
3. AI decisions:
   - **demo**: `bots.decide(observations[cid], "balanced")` for `claude` and `codex`. No notebooks, no
     reasoning.
   - **live**: a `ThreadPoolExecutor(max_workers=2)` submits `coaches.ai_decide(cid, obs, notebook, model)`
     for both seats at once. The `with` block waits for **both** to finish before any result is read.
     For each seat: `decisions[cid] = decision or {}`; an error goes into `errors[cid]`; otherwise the
     notebook is updated (1.9). An exception other than those `ai_decide` catches is re-raised by
     `job.result()` and ends the program.
4. `entry = {"season", "turn", "decisions": {claude, codex}, "errors": errors}`. Only the AI seats'
   decisions are logged: the full parsed reply (including `reasoning` and `notebook`), or the bot dict in
   demo mode.
5. Before stepping: `squads = {cid: list(athletes)}` for the AI clubs (a shallow copy of the list, the
   athlete dicts are shared) and `rested = ids of athletes with injured > 0`. Taken first because a
   season end replaces retirees, and the injury status at the start decides who trains.
6. `world.step(decisions)`: all eight clubs at once (see [engine.md](engine.md)).
7. `entry["news"] = {cid: list(club["news"])}` for the AI clubs.
8. `entry["training"] = {cid: training_snapshot(...)}` for the AI clubs.
9. Returns `entry`. It does not append it to the log; `main` does.

### 3.4 Training snapshot (`training_snapshot`, `run.py:30`)

For the report. For each athlete in the pre-step squad list:

- `source`: `"out"` if in `rested` (plan shown as 7 empty days, load `[1, 1, 1, 1]`, matching the
  engine's injured plan, `engine.py:323-324`); `"coach"` if the club has a stored plan for the id (the
  cleaned plan the engine used); otherwise `"default"` (`DEFAULT_PLAN` cleaned against the club's
  library, as the engine does at `engine.py:319`).
- `week` as strings (`"a+b"`, empty day -> `"rest"`), `load`.
- From the athlete after the step: `weekly_trimp`, `ratio` (`peak_week_vs_prior_3`), `monotony`,
  `ctl`, `atl`, `tsb` (1 decimal), `fatigue` (integer).

Because the athlete dicts are shared, values are post-step even for athletes who retired at a season
end during that step. Plus `library`: every workout in the club's library after the step, with
`minutes`, `trimp_men`, `trimp_women` added.

Example athlete row (demo, seed 3, turn 1, a 16-year-old):

```json
{"id": "A1", "name": "...", "gender": "M", "source": "coach",
 "week": ["gym", "aerobic+drills", "tempo", "gym", "rest", "aerobic+gym", "aerobic"],
 "load": [0.68, 0.75, 0.82, 0.54], "weekly_trimp": [492, 543, 594, 391], "ratio": 1.29,
 "monotony": 1.9, "ctl": 62.9, "atl": 64.4, "tsb": -1.6, "fatigue": 19}
```

### 3.5 Saved record format

`runs/<demo|match>-<seed>.json` under the folder that holds `run.py` (not the current directory). If the
name exists, `-2`, `-3`, ... is appended to the stem. The report is the same path with `.html`.
Written with `json.dumps(record, indent=1)`.

```json
{
 "seed": 3,
 "seasons": 2,
 "demo": true,
 "models": {"claude": null, "codex": null},
 "notebooks": {"claude": "", "codex": ""},
 "log": [
  {
   "season": 1, "turn": 1,
   "decisions": {"claude": {"workouts": {}, "plans": {}, "entries": {}, "upgrades": []},
                 "codex":  {}},
   "errors": {},
   "news": {"claude": ["Upgraded coaching to level 2.", "..."], "codex": []},
   "training": {"claude": {"athletes": [], "library": {}}, "codex": {}}
  }
 ]
}
```

(Values shortened.) `notebooks` holds the latest notebook of each coach, not a history. `errors` is
always `{}` in a saved log, because a turn with an error is never saved.

### 3.6 Saving and replay

**`save(path, record)`** (`run.py:94`) writes `path.with_suffix(".tmp")` (e.g. `match-123.tmp`) and then
`os.replace`s it over the real file, so the JSON on disk is either the old or the new complete record,
never half written. The HTML report (`viewer.write_report`) is written directly with `write_text`, not
atomically.

**`replay(record)`** (`run.py:84`) rebuilds the world: `new_world(seed, seasons)`, then for each log entry
compute the six bot decisions from the current observation, overlay `entry["decisions"]` (the two AI
seats) and `world.step`. It never calls an AI. `news`, `training`, `season`, `turn` in the log are not
read.

Why the result is exactly the world that was saved (checked by `test_sim.py:63` and `test_sim.py:533`):

- All randomness comes from `World.rng(*key)` (`engine.py:129`), a new `random.Random` seeded from the
  match seed plus a key. `observation()` only creates such fresh generators, so calling it (8 times in
  `play_turn`, 6 in `replay`) changes nothing.
- Bots are deterministic functions of the observation.
- The logged AI decisions are plain JSON values (parsed from JSON, or bot dicts of lists, dicts, strings
  and numbers), so saving and reloading gives equal values; `NaN`/`Infinity` were already turned into
  `None` by `extract_json`.
- `World.step` builds new structures from the decision and does not change it.

This only holds while the code is unchanged. Resuming after editing `engine.py`, `training.py` or
`bots.py` gives a different world from the one the coaches saw, with no warning.

### 3.7 `main` loop and coach failure (`run.py:136-161`)

Each turn: print the month header, `entry = play_turn(world, record, record["demo"], record["models"])`,
then for each AI seat print either `!! <name> FAILED to answer: <error>` or (live only) the first 300
characters of `reasoning`.

If `entry["errors"]` is not empty (either coach failed after its retry):

1. A message says the match stopped "so neither coach loses a turn to a technical fault" and prints a
   resume command (`run.py:150-151`).
2. The in-memory world has already been stepped (with `{}` for the failed seat), so it is thrown away:
   `world = replay(record)` rebuilds the last saved state.
3. The report is rewritten from that state, and the process exits with code 1.
4. The record is **not** saved. **Both** coaches' answers for that turn are discarded, including the one
   that succeeded, and so is the successful coach's notebook update (it was only changed in memory).
5. On `--resume`, the same turn is played again from the same state with the same notebooks, and
   **both** coaches are asked again. The coach that had answered may now answer differently (review
   finding 6).

Otherwise: append the entry, `save`, rewrite the report, `played += 1`, and after a meet turn print both
AI clubs' total points. The loop ends when `world.finished` or `played == --turns`; then the standings
(`world.standings()`) are printed as "FINAL STANDINGS" or "STANDINGS SO FAR", followed by the report
path.

### 3.8 Report writing

`viewer.write_report(world, record, AI_CLUBS, report_path)` is called after every saved turn and once
when stopping on a failure. It embeds the log and the AI squads' full athlete records, including hidden
values. Details in [report-and-tests.md](report-and-tests.md).

### 3.9 Demo check

`python run.py --demo --seed 3 --turns 2` plays October and November of season 1, writes
`runs/demo-3.json` and `runs/demo-3.html`, prints "STANDINGS SO FAR" with every club on 0 points, and
`replay` of that file gives a world at season 1, turn 3.

---

## 4. Quirks and known issues

Each item can be checked in the code or with a short snippet.

1. **Docstrings that disagree with behaviour.**
   - `ai_decide` (`coaches.py:183`): "on failure the club keeps its previous training plan". In practice
     `run.py:149-154` stops the match and saves nothing for that turn.
   - `coaches.py:1-4`: "tools switched off so it cannot read the referee's code" overstates it; see 1.6.
2. **`failures` is never used.** `run.py:135` creates it and `run.py:144` increments it, but nothing reads
   it, and the run exits on the first failure anyway. `total` (`run.py:132`) is only printed.
3. **`entry["errors"]` is always empty on disk**, so the report's error display (`viewer.py:109`) cannot
   show anything for a saved run.
4. **`RecursionError` is caught.** `docs/review-findings.md` item 1 says deeply nested JSON crashes the
   run. It does not: `RecursionError` is a subclass of `RuntimeError`, which `ai_decide` catches, so it
   counts as a failed attempt and is retried (checked with a fake CLI returning 100,000 nested brackets).
   The rest of that item (replies with only `entries`/`upgrades`/`reasoning` are rejected) is correct.
5. **`extract_json` takes nested or partial objects** whose top level has `plans` or `workouts` (1.5), and
   the first match wins even if the reply later sends a corrected object.
6. **Asymmetric enforcement.** Codex replies are audited for tool use; Claude replies are not, and
   Claude has no flag matching Codex's `--ignore-user-config`.
7. **The Codex audit is after the fact and format-dependent** (1.6).
8. **Pointless retries.** A missing CLI (`_exe`) or a reply the model will repeat is retried with the
   identical prompt.
9. **Uncaught exceptions end the program.** Anything `ai_decide` does not catch (e.g. `KeyError`,
   `KeyboardInterrupt`) propagates from `job.result()`; the current turn is lost, earlier saved turns
   are safe.
10. **Resume ignores most options** (3.1), and the printed resume command is always
    `runs/<file name>` even if the record was loaded from somewhere else.
11. **Resume after a code change silently diverges** (3.6).
12. **Prompt text uses Python reprs**: `{1: 150, 2: 120, ...}` for `MAX_REP_MIN` and
    `{'endurance': 520, ...}` for `DOSE`. Some numbers in `RULES` are typed by hand (1.2) and will not
    follow a constant change.
13. **Bots are more cautious about injuries than the engine.** They skip any athlete with
    `unavailable_turns > 0`, but the engine decrements `injured` during training before checking entries,
    so an athlete showing 1 could race (review finding 2). Conversely an athlete injured during this
    turn's training makes the whole boat be rejected.
14. **Bot upgrade check ignores the extra upkeep** an upgrade adds (300 per level above 1 per turn,
    `engine.py:192`), and bots buy at most one upgrade per turn although two are allowed.
15. **Bot load factors below 0.3** are possible and get clamped by `tr.clean_plan` (2.4).
16. **Demo mode never exercises `coaches.py`.** A demo run says nothing about whether the live CLIs,
    flags or parsing work.
17. **The HTML report is not written atomically**, unlike the JSON record.
