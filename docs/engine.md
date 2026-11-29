# engine.py reference

`engine.py` is the referee: it owns the whole game state (`World`), turns untrusted coach decisions into
state changes, runs training, racing, money and the calendar, and decides what each club may see.
Everything here describes the code as it is; nothing has been fixed. Line references are `engine.py:<line>`.

Related docs (not repeated here):

- [training.md](training.md): `training.py` (workout/plan validation, TRIMP, `simulate_block`, `tolerance`,
  `fatigue_index`, `injury_risk`, `DOSE`, `CTL_DAYS`/`ATL_DAYS`). The engine calls these as `tr.*`.
- [ai-and-bots.md](ai-and-bots.md): `coaches.py` (the rules prompt shown to the AI coaches) and `bots.py`
  (the six rule-based clubs).
- [report-and-tests.md](report-and-tests.md): `run.py` match loop/replay, `viewer.py` HTML report, `test_sim.py`.

Imports: `math`, `random`, and `training as tr`. No other dependencies, no wall-clock time, no global
`random` calls.

---

## 1. Module constants (code order)

| Constant | Line | Value / meaning | Used by |
|---|---|---|---|
| `CALENDAR` | 12 | `{turn: (month, phase, meet_name, meet_type)}` for turns 1-12. Oct-Feb `winter`, Mar-Apr `spring`, May-Aug `summer`, Sep `off-season`. Meets: 7 Apr "National Team Trials" (`trials`), 8 May "Spring Regatta", 9 Jun "Summer Sprint Regatta", 10 Jul "Inter-Club Regatta" (all `regatta`), 11 Aug "National Championships" (`championships`). Note April (trials) is phase `spring`. | `observation`, `step`, `_training` (phase), `_meet` (name/kind); imported by `run.py`, `viewer.py`, `coaches.py` |
| `TURNS_PER_SEASON` | 26 | `len(CALENDAR)` = 12 | `observation`, `_advance`; `run.py`, `test_sim.py` |
| `MEET_TURNS` | 27 | `[7, 8, 9, 10, 11]` | `observation` (`next_meet`); `run.py` |
| `SKILLS` | 29 | `("sprint", "endurance", "technique", "strength")` - this order matters: boat weights are zipped against it | everywhere; `bots.py`, `test_sim.py` |
| `PHASE_GAIN` | 30 | per phase, per skill multiplier on training gain (winter: sprint 0.7, endurance 1.25, technique 1.0, strength 1.3; spring: 1.05/1.05/1.15/0.95; summer: 1.25/0.85/1.05/0.75; off-season: 0.75/0.85/0.9/0.85) | `_adapt`; `coaches.py` prompt |
| `DETRAIN` | 36 | monthly fade with no stimulus: sprint 0.8, endurance 0.8, technique 0.2, strength 0.65 | `_adapt` |
| `GAIN_RATE` | 37 | 1.15 | `_adapt` |
| `INJURIES` | 38 | four injury names, flavour text only | `_training` news |
| `RACE_TRIMP` | 39 | TRIMP added per race round, keyed by boat class: K1_1000 16, K4_500/K1_500/K2_500 10, K1_200 6 | `_round` |
| `START_LOAD` | 40 | 55.0, starting CTL and ATL; starting `weeks` = `[55*7]*3` | `_athlete` |
| `DEFAULT_LIBRARY` | 42 | three workouts `steady` (water, 45 min Z2), `drills` (6x5 min Z1, 1 min rest), `gym` (5x6 min Z3, 3 min rest), each 10 min warm-up / 5 min cool-down. Passed through `tr.clean_workout` at setup | `__init__` |
| `DEFAULT_PLAN` | 50 | `week = ["gym","steady","rest","drills","gym","steady","rest"]`, `load = [1,1,1,0.8]` | `_training` (athletes with no plan), `_programme` (keeps its workouts in the library); `run.py` |
| `GENDERS` | 51 | `{"M": "Men's", "W": "Women's"}` | setup, `EVENTS`, `_entries` messages |
| `BOATS` | 53 | `class: (crew_size, (w_sprint, w_endurance, w_technique, w_strength), (elite_men_s, elite_women_s))`: K1_1000 `(1,(.10,.50,.25,.15),(207,232))`, K4_500 `(4,(.25,.25,.35,.15),(79.5,91))`, K1_500 `(1,(.25,.30,.25,.20),(97,109))`, K2_500 `(2,(.25,.25,.35,.15),(88,99))`, K1_200 `(1,(.45,.05,.20,.30),(34.5,39.5))` | `EVENTS`; `coaches.py` |
| `EVENTS` | 61 | `{f"{g}_{b}": BOATS[b]}`, insertion order = race-day order: `M_K1_1000, W_K1_1000, M_K4_500, W_K4_500, M_K1_500, W_K1_500, M_K2_500, W_K2_500, M_K1_200, W_K1_200`. `event[0]` is the gender, `event[2:]` the boat class | `_sanitise`, `_entries`, `_meet`, `_round`; `bots.py`, `test_sim.py` |
| `CONDITIONS` | 62 | `name: (time_factor, extra_skill_weights, capsize_mult)`: flat calm `(1.000,{},0.3)`, tailwind `(0.975,{sprint:+.08},0.6)`, headwind `(1.040,{strength:+.10,endurance:+.05},1.0)`, crosswind and chop `(1.022,{technique:+.15},3.0)` | `conditions`, `forecast`, `_round`; `coaches.py` |
| `LANES` | 68 | 9 | `_race_event`, `observation` (`finals` slice) |
| `POINTS` | 70 | `[12,10,8,7,5,4,3,2,1]` for places 1-9 | `_meet` |
| `PRIZES` | 71 | `[500,350,250,180,130,100,70,50,30]` | `_meet` |
| `ENTRY_FEE` | 72 | 30 per seat per event | `_meet` |
| `BOATS_PER_CLUB` | 73 | 2 | `_entries`; `bots.py` |
| `NATIONAL_PLACES` | 74 | 2 | `_select_national_team` |
| `NATIONAL_POINTS` | 75 | 8 | `_select_national_team` |
| `NATIONAL_GRANT` | 76 | 900 | `_select_national_team` |
| `MAX_EVENTS_PER_ATHLETE` | 77 | 3 | `_entries`; `bots.py` |
| `SQUAD_AGES` | 79 | `(16,17,18,19,20,21,23,24,26,30)`; one man and one woman per age, so 20 athletes per club | `__init__`; `test_sim.py` |
| `FACILITIES` | 80 | `gym, boats, physio, coaching, scouting` with description strings (descriptions only go to the prompt) | `__init__`, `_upgrades`; `coaches.py`, `test_sim.py` |
| `MAX_LEVEL` | 84 | 5 | `_upgrades`, `observation` |
| `MAX_UPGRADES_PER_TURN` | 85 | 2 | `_upgrades` |
| `START_MONEY` | 86 | 25000 | `__init__` |
| `FIRST`, `LAST` | 88, 90 | name pools: 16 first names per gender, 30 surnames | `_athlete` |

Module functions:

- `upgrade_cost(level)` (`engine.py:94`): `6000 * (level + 1)`, where `level` is the current level. So 1->2 costs 12000, 4->5 costs 30000.
- `clamp(v, lo, hi)` (`engine.py:98`): `max(lo, min(hi, v))`.

What each facility actually does in the engine (levels 1-5):

| Facility | Effects (all found in this file unless noted) |
|---|---|
| `gym` | `facility` term in `_adapt` for sprint and strength |
| `coaching` | `facility` term in `_adapt` for endurance and technique; cohesion gain per crew race `16 + 5 * coaching` |
| `boats` | race score `*= 1 + 0.01 * (boats - 1)` |
| `physio` | ATL time constant `tr.ATL_DAYS - 0.25 * (physio - 1)`; `tr.tolerance(age, physio)`; illness `guard = 1.12 - 0.12 * physio`; `tr.injury_risk(..., physio)`; injury length minus 1 if `physio >= 3` |
| `scouting` | potential-range width `30 - 5 * scouting`; junior potential `+ (scouting - 1) * 3` |
| all | running costs `+ 300 * (level - 1)` each |

---

## 2. World state

`World(seed, seasons, clubs)` (`engine.py:103`), `clubs` = list of `(club_id, name)`. `run.py` passes
`("claude", ...)`, `("codex", ...)` and then the six bot personalities, so dict order is claude, codex, bots.
That order is the tie-break order in several places (see Quirks).

### World-level fields

| Field | Meaning |
|---|---|
| `seed`, `seasons` | as passed |
| `season` (starts 1), `turn` (starts 1) | current position; `turn` indexes `CALENDAR` |
| `next_id` | next athlete number; IDs are `"A1"`, `"A2"`, ... allocated club by club in `clubs` order, so club 1 has A1-A20, club 2 A21-A40, ... Juniors continue the sequence |
| `clubs` | `{club_id: club dict}` |
| `results` | one meet report per meet (section 7) |
| `national_teams` | one team dict per trials: `{"season", "events": {event: [{"club","club_id","crew"}]}}` |
| `history` | one snapshot per turn: `{"season","turn","clubs": {cid: {"points","money","reputation"(1 dp)}}}` |
| `champions` | `[{"season","club"(name),"points"(season points)}]` |
| `finished` | set when the last season ends |

### Squad generation (`engine.py:110-121`)

One `rng("setup")` stream draws 20 templates (men ages in `SQUAD_AGES` order, then women), **once**, and every
club gets a copy (`dict(t)`) of the same templates. All clubs therefore have exactly the same skills,
potential, fragility and ages slot by slot; only names and IDs differ. Names come from `rng("name", cid, i)`;
names are unique within a club but can repeat across clubs (seed 1 gives 9 cross-club duplicates).

`_template(rng, age)` (`engine.py:132`):

```
base = 36 + min(age - 16, 9) * 2.3            # ages 25+ all have base 56.7
t[s] = clamp(base + rng.gauss(0, 6), 20, 75)  # for each skill in SKILLS order
t["potential"] = clamp(max(t[s] for s in SKILLS) + rng.uniform(6, 36) - max(0, age - 22) * 2, 40, 97)
t["fragility"] = rng.uniform(0.6, 1.5)
```

`_athlete(t, gender, rng, taken)` (`engine.py:141`) assigns `id`, draws `"{first} {last}"` until not in
`taken`, then sets the remaining fields below.

### Club dict (`engine.py:117`)

| Field | Start | Visible to the owning coach? |
|---|---|---|
| `id`, `name` | | name yes |
| `money` | 25000 | yes |
| `reputation` | 20.0, clamped 0-100 | yes (1 dp; league table rounds to integer for all clubs) |
| `facilities` | `{f: 1}` | yes |
| `athletes` | list of 20 athlete dicts; list position = "slot" used by retirement | via `_view_athlete` |
| `points` | 0, all-time championship points | yes (league table) |
| `season_points` | 0, reset each season | yes (league table) |
| `titles` | 0 | yes (league table) |
| `medals` | `[gold, silver, bronze]` counts | **hidden** (not in observation; the report shows it) |
| `national_places` | 0, all-time count | yes (league table) |
| `cohesion` | `{"Aid+Aid(+...)": 0-100}`; key is the sorted crew IDs (string sort, so `"A10+A2+..."`) | yes (`crew_cohesion`) |
| `news` | messages from the last `step` (cleared at the start of each step) | yes |
| `plans` | `{athlete_id: {"week": [[names] x7], "load": [4 floats]}}` | as a summary (`current_plans`) |
| `library` | `{name: cleaned workout}`, max `tr.MAX_WORKOUTS` = 14 | yes, with computed minutes/TRIMP |

### Athlete dict

| Field | Start | Visible? |
|---|---|---|
| `id`, `name`, `gender` (`"M"`/`"W"`), `age` | | yes |
| `sprint`, `endurance`, `technique`, `strength` | template | yes, exact to 1 dp (README notes `monitoring.py` is not wired in) |
| `potential` | template | **hidden**; only `potential_range` |
| `fragility` | 0.6-1.5 | **hidden** (multiplies injury risk) |
| `fatigue` | 18.0, 0-100 | rounded |
| `morale` | 70.0, 0-100 | rounded |
| `injured` | 0; months still unavailable | as `unavailable_turns` |
| `national` | False | as `in_national_team` |
| `ctl`, `atl` | 55.0 | rounded, plus `form_tsb = round(ctl - atl)` |
| `weeks` | `[385.0]*3`, the last 3 weekly TRIMP totals | **hidden** (used for the load-spike ratio) |
| `load_log` | None until first training; then `{"weekly_trimp": [4 ints], "peak_week_vs_prior_3", "monotony"}` | yes (`last_block`) |

Other clubs' squads, money, facilities, plans and libraries are never in an observation.

---

## 3. Named random streams and exact replay

`rng(*key)` (`engine.py:129`) returns `random.Random("|".join(str(k) for k in (seed,) + key))`, a fresh
generator every call. String seeds are hashed with SHA-512 by `random.Random`, so they do not depend on
`PYTHONHASHSEED`. The streams:

| Key | Where | Draws |
|---|---|---|
| `("setup",)` | `__init__` | all 20 shared templates |
| `("name", cid, i)` | `__init__` | founding athlete names |
| `("scout", cid, aid)` | `scouted_potential` | one `uniform(0, width)` |
| `("weather", season, turn)` | `conditions` | `choice(CONDITIONS)` |
| `("forecast", season, turn)` | `forecast` | `random()`, maybe `choice` |
| `("train", season, turn, cid, aid)` | `_training` | injury roll, illness roll, injury length, injury name |
| `("draw", season, turn, event)` | `_race_event` | heat shuffle |
| `("dayform", season, turn, aid)` | `_round` | one `gauss(0, 1.3)` |
| `("race", season, turn, event, stage, cid, number)` | `_round` | luck `gauss(0, 1.6)`, capsize `random()`, false-start `random()` |
| `("retire", season, cid, slot)` | `_end_season` | one `random()` (season = the new season) |
| `("junior", season, cid, slot)` | `_junior` | age choice, template, name |

Why replay is exact: every draw comes from a stream named by *what* it is for, not from a shared sequence,
and nothing else is nondeterministic (no clock, no global `random`; sets are only used for membership or are
sorted before use; dicts iterate in insertion order). So the same seed plus the same decisions gives the same
world. `run.py`'s `replay` rebuilds a match by re-running the deterministic bots and re-applying the logged AI
decisions (see [report-and-tests.md](report-and-tests.md)). A 3-season bot-only run with seed 5 played twice
gives identical `results`.

Because streams are keyed per club/athlete, one club's training choices cannot change another club's injury
or illness rolls. The isolation is not total for racing; see Quirks.

---

## 4. Read-only helpers

- `overall(a)` (`engine.py:153`, static): mean of the four skills. Not called anywhere.
- `scouted_potential(club, a)` (`engine.py:157`):
  ```
  width = 30 - club["facilities"]["scouting"] * 5        # 25 at level 1, 5 at level 5
  offset = rng("scout", cid, aid).uniform(0, width)
  lo = clamp(a["potential"] - offset, 20, 99)
  return [round(lo), round(clamp(lo + width, 20, 99))]
  ```
  The stream has no season, so the range is stable; upgrading scouting rescales the same draw. The range
  always contains the true potential (up to rounding).
- `_view_athlete(club, a)` (`engine.py:164`): the athlete fields in the table above.
  `load_tolerance_per_day = round(tr.tolerance(age, physio))`.
- `_plan_view(club, aid)` (`engine.py:174`): `"default"` if no plan, else
  `{"week": ["+".join(day) or "rest", ...], "load": plan["load"]}`.
- `conditions()` (`engine.py:180`): the real weather for `(season, turn)`, uniform over the 4 conditions.
  One weather for every event of a meet.
- `forecast()` (`engine.py:184`): with probability 0.7 the real weather, otherwise a uniform choice of all 4
  (which can also be right), so it is right about 77.5% of the time.
- `sponsor_income(club)` (`engine.py:188`): `int(2500 + reputation * 80)` (4100 at reputation 20).
- `running_costs(club)` (`engine.py:191`): `600 + 90 * len(athletes) + sum(300 * (level - 1))` (2400 at start).

---

## 5. `observation(cid)` (`engine.py:194`)

Everything one club may know, built fresh at the start of a turn (before `step`). Keys:

| Key | Content |
|---|---|
| `season`, `of_seasons`, `turn`, `turns_per_season` | position |
| `month`, `training_phase` | from `CALENDAR[turn]` |
| `meet_this_turn` | `{"name", "type", "weather_forecast": forecast()}` if this turn has a meet, else None |
| `next_meet` | `{"turn", "name"}` for the first meet turn `>= turn` (so on a meet turn it is this turn); None in September (it does not look into next season) |
| `your_club.name`, `.money`, `.reputation` (1 dp) | |
| `your_club.sponsor_and_membership_income_per_turn` | `sponsor_income` |
| `your_club.running_costs_per_turn` | `running_costs` (excludes entry fees) |
| `your_club.facilities` | copy |
| `your_club.upgrade_costs` | `{f: upgrade_cost(level)}` for facilities below level 5 |
| `your_club.athletes` | `_view_athlete` for each athlete, in slot order |
| `your_club.crew_cohesion` | copy of `cohesion` |
| `your_club.workout_library` | each workout plus `minutes = round(tr.duration(w))`, `trimp_men`, `trimp_women` (rounded `tr.trimp`) |
| `your_club.current_plans` | `{aid: _plan_view}` |
| `your_club.news` | copy of last step's news |
| `league_table` | all clubs sorted by `(-points, name)`: `club` (name), `total_points`, `season_points`, `season_titles`, `national_team_places_ever`, `reputation` (integer). Club IDs are not included |
| `national_team` | the latest `national_teams` entry (the same object, not a copy) or None |
| `last_meet` | from `results[-1]`: `name`, `season`, `conditions` (actual weather), `finals: {event: [[place, club_name, crew_names, time], ...]}` = the first `LANES` (9) entries of each event's full ranking. `time` is None for capsized/DQ boats; `status` is not included |

---

## 6. `step(decisions)` (`engine.py:233`)

`decisions` = `{club_id: decision}`; missing or falsy entries become `{}`, unknown club IDs are ignored.
Asserts `not finished`. Order, all clubs simultaneously:

1. Clear every club's `news`.
2. `_sanitise` each decision.
3. `_upgrades`.
4. `_training` (applies new workouts/plans, then 4 weeks of training, injuries, illness, morale).
5. If `CALENDAR[turn]` has a meet: `_entries` for every club (validated **after** training, so this turn's
   injuries/illnesses and recoveries count), then `_meet`.
6. `_finances`.
7. `_snapshot`.
8. `_advance` (may run `_end_season`).

### `_sanitise(d)` (`engine.py:250`)

Non-dict -> `{}`. Returns `{"workouts": dict or {}, "plans": dict or {}, "entries": {event: [list_of_str,
...]} for every event in EVENTS, "upgrades": [str, ...]}`. Non-list boats become `[]`; non-strings inside
boats/upgrades are dropped. Other keys (e.g. `reasoning`, `notebook`) are ignored by the engine.

### `_upgrades(clean)` (`engine.py:264`)

For each requested name, in order: unknown name -> news `Unknown facility '<f>'.`; if `done >= 2`, level is
already 5, or `money < upgrade_cost(level)` -> news `Upgrade of <f> refused ...`; else pay, `+1` level,
`done += 1`, news `Upgraded <f> to level <n>.` The same facility may be upgraded twice in one turn. Upgrades
cannot cause debt (money is checked) and take effect immediately for this turn's training and racing.

### `_programme(club, decision)` (`engine.py:280`)

Called from `_training` for each club.

1. Takes the first `tr.MAX_WORKOUTS` (14) items of `decision["workouts"]`. Name = `str(name).strip()[:30]`.
   Rejected (news `Workout '<name>' rejected (bad format or over 180 minutes).`) if `tr.clean_workout`
   returns None, the name is empty, is `"rest"`, or contains `"+"`. A new definition with an existing name
   replaces the old one.
2. `library = {**club["library"], **defined}`.
3. For each athlete whose ID is a key in `decision["plans"]`, `tr.clean_plan(plan, library)`; a valid plan
   replaces the stored one, an invalid one (None) keeps the old plan. Issues are collected as
   `"<athlete name>: <issue>"`; at most 8 (sorted) become news `Plan problem - <issue>.` Plan keys that are
   not athlete IDs are ignored silently.
4. Library cap: `in_use` = every workout name in current athletes' plans, plus the `DEFAULT_PLAN` workouts
   (if present) when any athlete has no plan. Keep the first 14 of
   `sorted(library, key=lambda n: (n not in in_use, n not in defined, n))`: in-use first, then newly defined,
   then alphabetical. If in-use workouts were dropped, they are removed from every stored plan (those days
   become rest or lose that session) and news `Library full: removed workouts still in use (...)`.

### `_training(clean)` (`engine.py:314`)

`phase = CALENDAR[turn][1]`. For each club: `_programme`, then
`default, _ = tr.clean_plan(DEFAULT_PLAN, club["library"])` (rebuilt each turn from the current library). For
each athlete:

1. `plan = club["plans"].get(id) or default`. If `a["injured"]` (value at the start of training):
   `plan = {"week": [[]]*7, "load": [1,1,1,1]}` (28 rest days).
2. `block = tr.simulate_block(plan, library, gender, ctl, atl, weeks, atl_days=tr.ATL_DAYS - 0.25 * (physio - 1))`;
   store `ctl`, `atl`, `weeks = block["history"]`.
3. `tol = tr.tolerance(age, physio)`; `fatigue = tr.fatigue_index(ctl, atl, tol)` (this overwrites any
   racing fatigue from last turn).
4. `load_log = {"weekly_trimp": rounded list, "peak_week_vs_prior_3": round(peak_ratio, 2), "monotony": round(monotony, 1)}`.
5. `_adapt(a, block, phase, fac, tol)` (injured athletes too, so they detrain).
6. If the athlete was injured: `injured -= 1`, `morale -= 3`, skip the rest (no new injury/illness roll).
7. Illness chance:
   ```
   guard = 1.12 - 0.12 * physio
   illness = 0.0
   if phase == "winter" or block["monotony"] > 2.0:
       illness = 0.012 * (1 + max(0.0, monotony - 2.0)) * (1 + fatigue / 50) * guard
   ```
8. Injury first: `if rng.random() < tr.injury_risk(block, tol, fragility, physio)`:
   `injured = max(1, rng.randint(1, 4) - (physio >= 3))`, news `<name>: <injury>, out for N month(s).`
   `elif rng.random() < illness`: `injured = 1`, news `<name> is ill and will miss next month.`
9. Morale (applies even if just injured/ill): `fatigue > 65` -> `-5`; elif `monotony > 2.5` -> `-2`; else
   `morale += (65 - morale) * 0.1` (drifts toward 65). All morale changes clamp to 0-100.

Injury timeline (verified): an athlete given `injured = N` in turn T cannot race in turn T (entries are
checked after training), trains a rest block in turns T+1 ... T+N, and is eligible to race again in turn T+N,
because the decrement happens before entries are checked. So an athlete showing `unavailable_turns: 1` in an
observation **can** be entered that turn; one showing 2 cannot. `_age` at season end takes one more month off.

### `_adapt(a, block, phase, fac, tol)` (`engine.py:356`)

```
youth     = clamp(1.6 - (age - 16) * 0.085, 0.2, 1.6)
freshness = clamp(1.2 - fatigue / 120, 0.4, 1.1)
overload  = 1 / (1 + 2.5 * max(0.0, block["mean_daily"] / tol - 1.1))
camp      = 1.08 if a["national"] else 1.0
for skill in SKILLS:
    dose     = block["stimulus"][skill] / tr.DOSE[skill]
    facility = fac["gym"] if skill in ("strength", "sprint") else fac["coaching"]
    room     = clamp((potential - a[skill]) / 30, 0.04, 1.0)
    gain = (GAIN_RATE * 1.7 * (1 - math.exp(-dose)) * (0.82 + 0.18 * facility) * PHASE_GAIN[phase][skill]
            * youth * room * freshness * overload * camp)
    fade = DETRAIN[skill] * max(0.0, 1 - dose / 0.35)
    a[skill] = clamp(a[skill] + gain - fade, 10, 99)
```

`fatigue` here is the value just computed for this block. `room` has a floor of 0.04, so skills can keep
creeping above potential. `fade` is zero once `dose >= 0.35`.

### `_entries(club, decision)` (`engine.py:371`)

Returns `{event: [crew_ids, ...]}`. Loops boat number 0 for every event (EVENTS order), then boat number 1,
so a clash always costs the later boat. Empty boats are skipped silently. The first failing check gives news
`<event> boat <n> rejected: <problem>.`, in this order:

1. `len(crew) != size` or duplicates -> `needs <size> different athletes`
2. unknown ID -> `includes someone not in your club`
3. wrong gender -> `is a Men's/Women's race`
4. overlaps the club's accepted first boat in this event -> `puts the same athlete in both boats`
5. any `injured > 0` (post-training value) -> `includes an injured or ill athlete`
6. any athlete already in 3 accepted boats -> `puts an athlete in more than 3 events`

Accepted boats increment each athlete's count. A rejected boat 1 means the club's boat 2 (if accepted) gets
`number` 0 in the meet. Trials entries are validated the same way.

---

## 7. Racing

### `_meet(entries)` (`engine.py:405`)

`weather = conditions()`; `weight = 2` for `championships`, else 1. Report:
`{"season","turn","name","type","conditions","points_multiplier","events": {}}`.

For each event in EVENTS order (so fatigue builds through the day):

1. Build the field in club order, then boat number. Per boat: `money -= ENTRY_FEE * size` (charged at
   every meet including trials, no money check, so this can cause debt). For crews (`size > 1`):
   `key = "+".join(sorted(ids))`, the boat races with the cohesion stored **before** this race, then
   `cohesion[key] = min(100, old + 16 + 5 * coaching)`. Cohesion never decays and is tied to the exact crew.
   All crew IDs go into `raced`.
2. No boats -> `events[event] = []`.
3. `ranking = _race_event(...)`; for each `place, boat` (1-based, over the whole ranking):
   - `finished = boat["status"] is None`.
   - If `kind != "trials"` and finished and `place <= 9`: `pts = POINTS[place-1] * weight`,
     `prize = PRIZES[place-1] * weight`; add pts to `points` and `season_points`, prize to `money`.
     Places 1-3 also add a medal and give each crew member `morale += 5 - place` (+4/+3/+2).
   - Lane dict: `place, club (name), club_id, crew (names), crew_ids, time (None if not finished), status,
     reached (last stage raced), points`.

   Capsized/DQ boats still occupy a place number (they are sorted after the finishers of their round) but get
   nothing. There are no shared places.
4. After all events:
   - Trials: `_select_national_team(report)`. No points, prizes, medals, reputation formula or non-racing
     morale penalty.
   - Otherwise: `share = sum(earned) / number_of_clubs`; each club
     `reputation = clamp(reputation + (earned - share) * 0.06, 0, 100)` (`earned` = this meet's placing
     points, already doubled at championships). Every athlete not in `raced` and with `injured == 0` loses 3
     morale.
5. `results.append(report)`.

### `_race_event(event, weather, field)` (`engine.py:466`)

- `len(field) <= 9`: one `"final"`; the ranking is the final.
- Otherwise (10-16 boats; the maximum is 8 clubs x 2 boats): shuffle with `rng("draw", season, turn, event)`,
  heats are `draw[0::2]` and `draw[1::2]` (`"heat 1"`, `"heat 2"`).
  ```
  direct     = finishers among each heat's top 3
  semi_field = finishers among each heat's places 4-7
  out        = every other heat boat (place 8+, and any capsized/DQ boat)
  semi       = _round("semi-final", semi_field)   (if non-empty)
  through    = semi finishers[:9 - len(direct)]
  final      = _round("final", direct + through)
  ranking    = final + sorted(semi losers) + sorted(out)   # sort key (status is not None, time or 0)
  ```
  Normally 6 direct + 3 through = 9 finalists. If heat boats in the top 3 capsize, more go through from the
  semi. If too few semi boats finish, the final is short and the best semi losers take places from 9
  upward, so a semi-final finisher can score (verified by forcing semi capsizes: an 8-boat final put a semi
  boat at place 9). Semi losers are ordered by semi time, `out` by heat time.

### `_round(event, weather, stage, boats)` (`engine.py:485`)

```
mix   = {s: w + extra.get(s, 0) for s, w in zip(SKILLS, weights)}; total = sum(mix.values())
base_time = elite[0 if event[0] == "M" else 1]
per athlete:
    day     = rng("dayform", season, turn, aid).gauss(0, 1.3)       # same value in every race that day
    skill   = sum(a[s] * mix[s] for s in SKILLS) / total + day
    fitness = 1 + 0.0006 * (clamp(ctl, 20, 130) - 65)
    form    = 1 + 0.0011 * clamp(ctl - atl, -30, 25)
    tired   = 1 - max(0.0, fatigue - 18) / 450
    score  += skill * fitness * form * tired * (0.93 + morale / 1000)
score /= size
if size > 1: score *= 0.94 + 0.09 * cohesion / 100
score *= 1 + 0.01 * (boats_level - 1)
rng = rng("race", season, turn, event, stage, cid, number)
score += rng.gauss(0, 1.6)
time = round(base_time * factor * (1 + (98 - score) * 0.0042), 2)
status = None; reached = stage
wobble = max(0, 70 - mean_crew_technique) / 70
if rng.random() < 0.006 * capsize_mult * wobble * (1.0 if size == 1 else 0.4): status = "capsized"
elif event.endswith("200") and rng.random() < 0.004: status = "disqualified (false start)"
effort = {"K1_1000": 3.2, "K1_200": 1.6}.get(event[2:], 2.4)
per athlete: fatigue = clamp(fatigue + effort, 0, 100)
             atl += RACE_TRIMP[class] * (1 - exp(-1 / tr.ATL_DAYS))
             ctl += RACE_TRIMP[class] * (1 - exp(-1 / tr.CTL_DAYS))
return sorted(boats, key=(status is not None, time))
```

Notes: a technique mean of 70+ means no capsize risk. Every round (heat, semi, final) adds fatigue and load,
and that fatigue lowers `tired` for later rounds and events the same day. Race fatigue is temporary (next
turn's training recomputes `fatigue`), but the CTL/ATL bumps carry into next turn's `simulate_block`. Time is
computed for capsized boats too but reported as None. Ties in time keep input order (stable sort).

### `_select_national_team(report)` (`engine.py:525`)

At every trials: first sets `national = False` for every athlete in every club. For each event, the first
`NATIONAL_PLACES` (2) lanes with `status is None and reached == "final"`: the club gets `+8 points`,
`+8 season_points`, `+900 money`, `reputation + 0.8`, `national_places + 1`; the lane's `points` is set to 8
in the report; each crew member gets `national = True` and `morale + 8`; news
`National team place won in <event>: <names>.` One club can take both places. The team is appended to
`national_teams`. `national` lasts until the next trials (across the season break) and gives the 1.08 `camp`
gain multiplier; selected athletes still race for their club as normal.

---

## 8. Money, snapshot, calendar

### `_finances()` (`engine.py:551`)

Every turn: `money += sponsor_income - running_costs` (reputation and facility levels after this turn's meet
and upgrades). Then if `money < 0`: every athlete `morale - 10`, `reputation - 2`, news
`You are in debt: morale and reputation are falling.` There is no other debt consequence.

### `_snapshot()` (`engine.py:560`)

Appends to `history` after finances, before `_advance`.

### `_advance()` and `_end_season()` (`engine.py:565`, `engine.py:570`)

`turn += 1`; when `turn > 12`, `_end_season`:

1. Champion = `max(clubs, key=(season_points, reputation))` (an exact tie on both goes to the earlier club in
   dict order). `titles + 1`, `money + 6000`, `reputation + 6`; append to `champions`; news
   `Season <n> champion: <name>.` to every club.
2. If `season >= seasons`: `finished = True` and return. `turn` stays 13; nothing ages.
3. Otherwise `season += 1`, `turn = 1`, and per club: `season_points = 0`; for each athlete slot:
   `_age(a)`, then retirement chance by the new age: 32 -> 0.2, 33 -> 0.4, 34 -> 0.65, 35+ -> 1.0, else 0.
   If `rng("retire", season, cid, slot).random() < chance`, the athlete is replaced in the same slot by
   `_junior(club, gender, slot)`, news `<old> retired. <new> joins from the youth academy.`

`_age(a)` (`engine.py:600`): `age + 1`; `injured = max(0, injured - 1)`; if `age >= 30`:
`loss = (age - 29) * 0.8`, `sprint -= loss * 1.4`, `strength -= loss * 1.0`, `endurance -= loss * 0.6`
(clamped 10-99). Technique and potential never change with age.

`_junior(club, gender, slot)` (`engine.py:593`): one `rng("junior", season, cid, slot)` stream draws the age
`choice([16, 16, 17])`, then a `_template`, then `potential = clamp(potential + (scouting - 1) * 3, 40, 97)`,
then the name (unique against the current squad, which still includes the retiree). A junior starts like a
founder: fatigue 18, morale 70, CTL/ATL 55, not injured, not national, no plan (so it trains the default plan).

The oldest founders are 30, so the first possible retirement is at the start of season 3. With the default
2-season match nobody ever retires and no junior is ever created.

### `standings()` (`engine.py:608`)

Clubs sorted by `(-points, -titles, -reputation, name)`. Used by `run.py` and the report. (The observation's
league table uses only `(-points, name)`.)

---

## 9. Quirks and known issues

All verified in the code; none fixed.

1. **Squads are identical, not "statistically identical".** The `__init__` docstring says statistically
   identical, but one set of templates is copied to every club, so every club's slot k has exactly the same
   numbers (checked: all 20 slots equal between two clubs).
2. **Forecast accuracy is about 77.5%, not 70%.** The 30% "wrong" branch is a uniform choice that includes
   the true weather (measured 77.4% over 2388 turns, seeds 1-199).
3. **Calling `observation` after the match ends raises `KeyError: 13`**, because `_end_season` sets
   `finished` without resetting `turn` from 13.
4. **`last_meet.finals` is not only finalists.** It is the first 9 places of the full ranking, so in a short
   final it contains semi-final boats, and it hides `status` (a capsized boat just shows `time: None`).
   `next_meet` is None in September and never points into the next season.
5. **Semi-final boats can score points** when the final has fewer than 9 boats (place number is taken over
   the whole ranking). The prompt in `coaches.py` says "top 3 go to the final" from the semi; the code
   takes `9 - len(direct)`, which is more than 3 when top-3 heat boats capsize or are disqualified.
6. **Illness/injury wording vs timing.** "is ill and will miss next month" and "out for N month(s)": the
   athlete actually misses this turn's meet (entries are checked after training) and N training turns, and
   can race again in the turn where `unavailable_turns` shows 1 at decision time. The season-end `_age`
   decrement shortens any injury spanning the break by an extra month.
7. **The random-stream isolation is incomplete for racing.** The heat draw shuffle (`"draw"` stream) is
   applied to a field whose size and order depend on every club's entries, and whether heats happen at all
   depends on total entries, so one club's entries change other clubs' heat assignments, rounds raced and
   therefore their `"race"` stream keys. Also a club's boat `number` is its index among *accepted* boats, so a
   rejected first boat changes the second boat's luck stream.
8. **Day form is the same draw for every race of the day.** `rng("dayform", season, turn, aid)` is a new
   generator each call, so its first `gauss` repeats across heats, semis, finals and events. This may be
   intended ("day form"), but it means an athlete's whole meet shares one luck value.
9. **The race ATL bump ignores physio.** Training uses `atl_days = 7 - 0.25 * (physio - 1)`, but racing
   adds `RACE_TRIMP * (1 - exp(-1 / tr.ATL_DAYS))` with the fixed 7 days. Race load is also added on top of
   the month's block (as an extra impulse), not as a day inside it.
10. **Cohesion builds even if the boat capsizes, at trials too, and never decays.** Keys of retired athletes
    stay in `cohesion` forever; retired athletes' plans also stay in `club["plans"]` (the library-full
    pruning loop still edits them).
11. **Overriding a default workout changes the default plan.** The default plan is rebuilt from the club's
    current library each turn, so a coach who redefines `steady`, `gym` or `drills` changes what every
    unplanned athlete trains; if those workouts leave the library, those days become rest.
12. **Entry fees can push a club into debt** (no money check), and upgrades are bought before income, so a
    club can upgrade, pay entry fees and then finish the turn below zero.
13. **History is one step behind the season bonus.** `_snapshot` runs before `_end_season`, so the
    champion's +6000 and +6 reputation show up only in the next turn's snapshot, and never for the final
    season.
14. **Tie-breaks favour dict order.** Equal race times keep input order (club order then boat number, or the
    heat draw order); an exact champion tie on season points and reputation goes to the earlier club, which
    in `run.py` is Claude, then Codex. The observation league table breaks ties by name only, unlike
    `standings()`.
15. **Observation shares mutable objects with the world.** `national_team` is the stored dict itself,
    `last_block` is the athlete's `load_log` dict, and `workout_library` copies only the top level (the
    `sets` lists are shared). An in-process consumer (the bots) that mutated its observation would change
    world state. Over JSON (the AI coaches) this does not matter.
16. **No retirements in a default 2-season match** (see section 8), so the youth academy and the scouting
    bonus to junior potential never come into play unless `--seasons` is 3 or more.
17. **Cross-club duplicate names.** Names are unique only within a club; the report and `last_meet` identify
    crews by name, so two clubs can field paddlers with the same name.
18. **April is labelled `spring`** in `CALENDAR`, so trials-month training uses spring phase gains;
    summer gains start only in May, after the trials.
19. `World.overall` is defined but not called anywhere in the repository.
