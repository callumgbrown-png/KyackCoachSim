# engine.py reference

`engine.py` is the referee: it owns the whole game state (`World`), turns untrusted coach decisions into
state changes, runs training, racing, money and the calendar, and decides what each club may see.
One turn is one week; a season is 52 weeks. This page describes the code as it is. Line references are
`engine.py:<line>`; every number in an example was produced by running the code.

Related docs (not repeated here):

- [training.md](training.md): `training.py` (workout and plan validation, TRIMP, `simulate_week`,
  `tolerance`, `fatigue_index`, `injury_risk`, `DOSE`, `CTL_DAYS`/`ATL_DAYS`). The engine calls these as `tr.*`.
- [ai-and-bots.md](ai-and-bots.md): `coaches.py` (the rules prompt and how the observation is shrunk for
  it), `bots.py` (the six rule-based clubs) and `run.py` (playing, saving, resuming, replaying).
- [report-and-tests.md](report-and-tests.md): `viewer.py` HTML report and `test_sim.py`.

Imports: `json`, `math`, `random`, `datetime.date`/`timedelta` and `training as tr`. No wall-clock time and
no calls to the global `random` functions.

---

## 1. Module constants (code order)

| Constant | Line | Value / meaning | Used by |
|---|---|---|---|
| `TURNS_PER_SEASON` | 14 | 52 | `observation`, `_advance`, `CALENDAR`; `run.py`, `coaches.py`, `test_sim.py` |
| `SEASON_START` | 15 | `date(2026, 10, 5)`, the first Monday of October 2026; season *s* starts on the first Monday of October of 2026 + s - 1 | `week_info`; `viewer.py` (`season_start`) |
| `MEETS` | 18-25 | `{week: (name, type, selecting boat classes)}`: 27 "National Regatta and K1 selection" (`selection`, K1_200/K1_500/K1_1000), 31 "Regional Regatta" (`regatta`), 34 "National Regatta and crew selection" (`selection`, K2_500/K4_500), 39 "Inter-Club Regatta" (`regatta`), 44 "Regional Regatta" (`regatta`), 48 "National Championships" (`championships`) | `observation`, `step`, `_meet`; `run.py`, `coaches.py`, `test_sim.py` |
| `CALENDAR_SOURCES` | 26-31 | text saying where the calendar comes from (Paddle UK 2025 junior selection policy for the selection pattern; the rest are game assumptions). Not used by any code | documentation only |
| `MEET_TURNS` | 32 | `[27, 31, 34, 39, 44, 48]` | `week_info` (off-season test), `observation` (`next_meets`) |
| `RACE_WEEKDAY` | 33 | 5 (Saturday, counted from Monday = 0) | `week_info` |
| `CALENDAR` | 46-48 | `{week: (label, phase, meet name or None, meet type or None)}` for weeks 1-52 **of season 1 only**; label is e.g. `"week 27 (05 Apr)"` | `viewer.py` only |
| `SKILLS` | 50 | `("sprint", "endurance", "technique", "strength")`. The order matters: boat weights are zipped against it | everywhere; `bots.py`, `viewer.py`, `test_sim.py` |
| `PHASE_GAIN` | 51-56 | per phase, per skill multiplier on training gain. winter: sprint 0.7, endurance 1.25, technique 1.0, strength 1.3; spring 1.05/1.05/1.15/0.95; summer 1.25/0.85/1.05/0.75; off-season 0.75/0.85/0.9/0.85 | `_adapt`; `coaches.py` prompt |
| `WEEK_GAIN` | 57 | 0.5, the largest weekly gain in skill points before multipliers | `_adapt` |
| `DETRAIN` | 58 | weekly fade with no stimulus: sprint 0.25, endurance 0.25, technique 0.05, strength 0.2 | `_adapt` |
| `RACE_TRIMP` | 60 | TRIMP per race round, by boat class: K1_1000 45, K4_500/K1_500/K2_500 35, K1_200 28 | `_round` |
| `START_LOAD` | 61 | 100.0: starting CTL and ATL; starting `weeks` history = `[700.0] * 3` | `_athlete` |
| `DEFAULT_LIBRARY` | 63-70 | `steady` (water, 10 warm-up, 1 x 45 min Z2, 5 cool-down), `drills` (drills, 10 / 6 x 5 min Z1, 1 min rest / 5), `gym` (gym, 10 / 5 x 6 min Z3, 3 min rest / 5). Cleaned with `tr.clean_workout` for every club | `__init__` |
| `DEFAULT_PLAN` | 71 | `{"week": ["gym", "steady", "rest", "drills", "gym", "steady", "rest"], "load": 1.0}` | `_training` (athletes with no plan), `_programme` (keeps its workouts in the library); `run.py` |
| `GENDERS` | 72 | `{"M": "Men's", "W": "Women's"}` | setup, `EVENTS`, `_entries` messages |
| `BOATS` | 74-80 | `class: (crew size, (w_sprint, w_endurance, w_technique, w_strength), (elite men s, elite women s))`: K1_1000 `(1, (.10,.50,.25,.15), (207, 232))`, K4_500 `(4, (.25,.25,.35,.15), (79.5, 91))`, K1_500 `(1, (.25,.30,.25,.20), (97, 109))`, K2_500 `(2, (.25,.25,.35,.15), (88, 99))`, K1_200 `(1, (.45,.05,.20,.30), (34.5, 39.5))` | `EVENTS`; `coaches.py` |
| `SPREAD` | 83 | seconds-per-score-point factor by boat class: K1_1000 0.0051, K4_500 0.0058, K1_500 0.0071, K2_500 0.0062, K1_200 0.0060. The comment says a skill-60 man matches the Wang & Zhao 2023 club means for K1 500 and K1 1000 | `_round` |
| `EVENTS` | 85 | `{f"{g}_{b}": BOATS[b]}`; insertion order is race-day order: `M_K1_1000, W_K1_1000, M_K4_500, W_K4_500, M_K1_500, W_K1_500, M_K2_500, W_K2_500, M_K1_200, W_K1_200`. `event[0]` is the gender, `event[2:]` the boat class | `_sanitise`, `_entries`, `_meet`, `_round`, `_select_national_team`; `bots.py`, `test_sim.py` |
| `CONDITIONS` | 86-91 | `name: (time factor, extra skill weights, capsize multiplier)`: flat calm `(1.000, {}, 0.3)`, tailwind `(0.975, {sprint: +.08}, 0.6)`, headwind `(1.040, {strength: +.10, endurance: +.05}, 1.0)`, crosswind and chop `(1.022, {technique: +.15}, 3.0)` | `conditions`, `forecast`, `_round`, `_select_national_team`; `coaches.py` |
| `FORECAST_ACCURACY` | 92 | 0.7 | `forecast`; `coaches.py` |
| `LANES` | 93 | 9 | `_race_event`; `coaches.py` |
| `POINTS` | 95 | `[12, 10, 8, 7, 5, 4, 3, 2, 1]` for final places 1-9 | `_meet` |
| `PRIZES` | 96 | `[500, 350, 250, 180, 130, 100, 70, 50, 30]` | `_meet` |
| `ENTRY_FEE` | 97 | 30 per seat per event | `_meet` |
| `BOATS_PER_CLUB` | 98 | 2 | `_entries`; `bots.py` |
| `MAX_EVENTS_PER_ATHLETE` | 99 | 3 | `_entries`; `bots.py` |
| `NATIONAL_PLACES` | 101 | 2 senior and 2 junior places per selecting event | `_select_national_team`; `viewer.py` |
| `JUNIOR_MAX_AGE` | 102 | 18 | `_select_national_team`; `viewer.py` |
| `STANDARD` | 105 | `{"senior": 0.24, "junior": 0.32}`: a time within this share above the (weather-adjusted) elite time | `_select_national_team`; `viewer.py`, `coaches.py` |
| `NATIONAL_POINTS` | 106 | `{"senior": 8, "junior": 5}` | `_select_national_team` |
| `NATIONAL_GRANT` | 107 | `{"senior": 900, "junior": 500}` | `_select_national_team` |
| `SQUAD_AGES` | 109 | `(16, 17, 18, 19, 20, 21, 23, 24, 26, 30)`; one man and one woman per age, so 20 athletes per club | `__init__`; `test_sim.py` |
| `FACILITIES` | 110-113 | `gym, boats, physio, coaching, scouting` with description strings (descriptions only go to the prompt) | `__init__`, `_upgrades`; `coaches.py`, `test_sim.py` |
| `MAX_LEVEL` | 114 | 5 | `_upgrades`, `observation` |
| `MAX_UPGRADES_PER_TURN` | 115 | 1 | `_upgrades` |
| `START_MONEY` | 116 | 25000 | `__init__` |
| `MAX_NEWS` | 117 | 30 news lines kept per club per step | `step` |
| `FIRST`, `LAST` | 119-122 | name pools: 16 first names per gender, 30 surnames | `_athlete` |

Module functions:

- `week_info(season, week)` (`engine.py:36-42`): returns `(monday, race_day, phase)`.
  `monday` = the first Monday of October of year `2026 + season - 1`, plus `7 * (week - 1)` days;
  `race_day = monday + 5` days. The phase comes from the **week number**, so every season has the same
  shape: weeks 1-21 `winter`, 22-30 `spring`, 31-48 `summer` (48 is the last meet), 49-52 `off-season`.
- `upgrade_cost(level)` (`engine.py:125`): `6000 * (level + 1)`, `level` being the current level:
  12000, 18000, 24000, 30000 for 1->2 ... 4->5.
- `clamp(v, lo, hi)` (`engine.py:129`): `max(lo, min(hi, v))`.

What each facility does (levels 1-5):

| Facility | Effects |
|---|---|
| `gym` | `facility` term `0.82 + 0.18 * level` in `_adapt` for sprint and strength (1.00 at level 1, 1.72 at 5) |
| `coaching` | the same term for endurance and technique; cohesion gain per crew race `16 + 5 * coaching` |
| `boats` | race score `*= 1 + 0.004 * (boats - 1)` (up to +1.6%) |
| `physio` | training ATL time constant `tr.ATL_DAYS - 0.25 * (physio - 1)`; `tr.tolerance(age, physio, gender)`; illness `guard = 1.12 - 0.12 * physio`; `tr.injury_risk(..., physio, ...)` (same factor); injury length minus 1 week if `physio >= 3` (`tr.injury_length`) |
| `scouting` | potential-range width `30 - 5 * scouting`; youth-academy junior potential `+ (scouting - 1) * 3` |
| all | running costs `+ 70 * (level - 1)` per facility per week |

---

## 2. World state

`World(seed, seasons, clubs)` (`engine.py:134`), `clubs` = list of `(club_id, name)`. `run.py` passes
`("claude", "Otterburn Kayak Club")`, `("codex", "Kingfisher Paddlers")` and then the six bot personalities,
so dict order is claude, codex, then the bots. Club ids never reach an observation (a test checks this).

### World-level fields

| Field | Meaning |
|---|---|
| `seed`, `seasons` | as passed |
| `season` (starts 1), `turn` (starts 1) | current position; `turn` is the week number 1-52 (53 after the final season ends) |
| `next_id` | next athlete number; ids are `"A1"`, `"A2"`, ... allocated club by club, so club 1 has A1-A20, club 2 A21-A40, ...; juniors continue the sequence |
| `clubs` | `{club_id: club dict}` |
| `results` | one meet report per meet (section 7) |
| `national_teams` | one dict per season that held a selection meet: `{"season", "events": {event: {"senior": [place], "junior": [place]}}}`, place = `{"club", "club_id", "crew" (names), "crew_ids", "time"}` |
| `history` | one snapshot per week: `{"season", "turn", "clubs": {cid: {"points", "money", "reputation" (1 dp)}}}` |
| `champions` | `[{"season", "club" (name), "points" (season points)}]` |
| `finished` | set when the last season ends |

### Squad generation (`engine.py:141-153`)

One `rng("setup")` stream draws 20 templates **once** (the 10 men in `SQUAD_AGES` order, then the 10 women),
and every club gets a copy (`dict(t)`) of the same templates. All clubs therefore have exactly the same
skills, potential, fragility, heart rates and ages slot by slot; only names and ids differ. Names come from
`rng("name", cid, i)` and are unique across **all** clubs (one shared `names` set).

`_template(rng, age, gender)` (`engine.py:165-175`), draws in this order:

```
base = 36 + min(age - 16, 9) * 2.3                 # ages 25+ all have base 56.7
t[s] = clamp(base + rng.gauss(0, 6), 20, 75)       # for each skill in SKILLS order
t["potential"] = clamp(max(t[s]) + rng.uniform(6, 36) - max(0, age - 22) * 2, 40, 97)
t["fragility"] = rng.uniform(0.6, 1.5)
t["max_hr"]  = round(208 - 0.7 * age + rng.gauss(0, 8.5))      # Tanaka 2001 formula, SD from the Zenodo data
t["rest_hr"] = round(rng.uniform(48, 62) + (4 if gender == "W" else 0))
```

`_athlete(t, gender, rng, taken)` (`engine.py:177-186`) assigns `id`, draws `"{first} {last}"` until it is
not in `taken`, then sets the remaining fields below.

### Club dict (`engine.py:149-153`)

| Field | Start | Visible to the owning coach? |
|---|---|---|
| `id`, `name` | | name yes |
| `money` | 25000 | yes |
| `reputation` | 20.0, clamped 0-100 | yes (1 dp; the league table rounds it to an integer for all clubs) |
| `facilities` | `{f: 1}` | yes |
| `athletes` | 20 athlete dicts; list position = "slot" used by retirement | via `_view_athlete` |
| `points` | 0, all-time championship points | yes (league table) |
| `season_points` | 0, reset each season | yes (league table) |
| `titles` | 0 | yes (league table) |
| `medals` | `[gold, silver, bronze]` counts | **hidden** (not in the observation; the report shows it) |
| `national_places` | 0, all-time count | yes (league table) |
| `cohesion` | `{"Aid+Aid(+...)": 0-100}`; key is the sorted crew ids (string sort, so `"A10+A5+A7+A8"`) | yes (`crew_cohesion`) |
| `news` | messages from the last `step` (cleared at its start, cut to 30) | yes |
| `plans` | `{athlete_id: {"week": [[names] x 7], "load": float}}` | as a summary (`current_plans`) |
| `library` | `{name: cleaned workout}`, at most `tr.MAX_WORKOUTS` = 16 | yes, with computed minutes and TRIMP |

### Athlete dict

| Field | Start | Visible? |
|---|---|---|
| `id`, `name`, `gender` (`"M"`/`"W"`), `age` | | yes |
| `sprint`, `endurance`, `technique`, `strength` | template | yes, exact to 1 dp (`monitoring.py` is not connected) |
| `potential` | template | **hidden**; only `potential_range` |
| `fragility` | 0.6-1.5 | **hidden** (multiplies injury risk) |
| `max_hr`, `rest_hr` | template | yes. Not used by any engine formula (TRIMP uses zone fractions) |
| `fatigue` | 18.0, 0-100 | rounded |
| `morale` | 70.0, 0-100 | rounded |
| `injured` | 0; weeks still unavailable, counting the current week | as `unavailable_weeks` |
| `injury` | None; site name of the current injury | only while `injured > 0` |
| `national` | None, or `"senior"` / `"junior"` | as `national_team` |
| `ctl`, `atl` | 100.0 | rounded as `fitness_ctl`, `fatigue_atl`, plus `form_tsb = round(ctl - atl)` |
| `weeks` | `[700.0] * 3`, the last 3 weekly TRIMP totals | **hidden** (used for the load-trend ratio) |
| `load_log` | None until the first week; then the dict in section 6 | yes (`last_week`) |
| `out`, `hurt` | set at the start of each `step` (section 6) | no |

Other clubs' squads, money, facilities, plans and libraries are never in an observation.

---

## 3. Named random streams and exact replay

`rng(*key)` (`engine.py:162`) returns `random.Random("|".join(str(k) for k in (seed,) + key))`, a fresh
generator every call. String seeds are hashed with SHA-512 by `random.Random`, so they do not depend on
`PYTHONHASHSEED`.

| Key | Where | Draws |
|---|---|---|
| `("setup",)` | `__init__` | all 20 shared templates |
| `("name", cid, i)` | `__init__` | founding athlete names |
| `("scout", cid, aid, level)` | `scouted_potential` | one `uniform(0, width)`, a separate reading per scouting level |
| `("weather", season, turn)` | `conditions` | `choice(CONDITIONS)` |
| `("forecast", season, turn)` | `forecast` | `random()`, then maybe `choice` |
| `("train", season, turn, cid, aid)` | `_training` | illness roll, illness start day, injury roll, injury length, injury site |
| `("draw", season, turn, event)` | `_race_event` | heat shuffle |
| `("dayform", season, turn, aid)` | `_round` | one `gauss(0, 1.3)` |
| `("race", season, turn, event, stage, cid, number)` | `_round` | luck `gauss(0, 1.6)`, tie-break `random()`, capsize `random()`, false-start `random()` (200 m only) |
| `("champion", season)` | `_end_season` | one `random()` per club, in sorted club-id order |
| `("retire", season, cid, slot)` | `_end_season` | one `random()` (season = the new season) |
| `("junior", season, cid, slot)` | `_junior` | age choice, template, name |

Why replay is exact: every draw comes from a stream named by what it is for, and nothing else is
nondeterministic (no clock, no global `random`; sets are only used for membership or sorted before use;
dicts iterate in insertion order). The same seed plus the same decisions gives the same world;
`run.replay` relies on this (tested by `test_replay_is_exact` and `test_replay_with_coach_written_programmes_is_exact`).

Because streams are keyed per club and athlete, one club's training choices cannot change another club's
illness or injury rolls. Racing is not fully isolated; see Quirks.

---

## 4. Read-only helpers

- `scouted_potential(club, a)` (`engine.py:189-196`):
  ```
  width  = 30 - scouting * 5                           # 25 at level 1, 5 at level 5
  offset = rng("scout", cid, aid, scouting).uniform(0, width)
  lo = clamp(potential - offset, 20, 99)
  return [round(lo), round(clamp(lo + width, 20, 99))]
  ```
  The range always contains the true potential (up to rounding). Each level has its own reading, so
  comparing ranges from two levels narrows the range but does not reveal the value
  (`test_scouting_levels_are_independent_readings`).
- `_view_athlete(club, a)` (`engine.py:198-206`): the visible athlete fields in the table above.
  `load_tolerance_per_day = round(tr.tolerance(age, physio, gender))`.
- `_plan_view(club, aid)` (`engine.py:209-213`): `"default"` if no plan, else
  `{"week": ["+".join(day) or "rest", ...], "load": plan["load"]}`.
- `conditions(turn=None)` (`engine.py:215`): the real weather for `(season, turn)`, uniform over the 4
  conditions. One weather for every event of a meet.
- `forecast()` (`engine.py:218-224`): with probability 0.7 the real weather, otherwise a uniform choice
  among the **other** three, so it is right exactly 70% of the time (measured 69.3% over 10,348 weeks).
- `sponsor_income(club)` (`engine.py:226`): `int(580 + reputation * 18.5)`: 950 at reputation 20.
- `running_costs(club)` (`engine.py:229`): `140 + 21 * len(athletes) + sum(70 * (level - 1))`: 560 at start.

---

## 5. `observation(cid)` (`engine.py:232-284`)

Everything one club may know, built fresh before `step`. The result goes through
`json.loads(json.dumps(...))`, so it is a deep copy that shares nothing with the world
(`test_observation_is_a_copy`). `turn = min(self.turn, 52)`, so it also works after the match ends.

| Key | Content |
|---|---|
| `season`, `of_seasons`, `week`, `weeks_per_season` | position |
| `week_starting`, `training_phase` | Monday's ISO date and phase from `week_info` |
| `meet_this_week` | if this week has a meet: `{"name", "type", "date" (Saturday, ISO), "selects_national_team_in" (boat classes), "weather_forecast": forecast()}`; else None |
| `next_meets` | up to 3 meets this season with week `>= week`: `{"week", "name", "weeks_away"}`; on a meet week the first is this week (`weeks_away: 0`); empty in weeks 49-52 (it does not look into next season) |
| `your_club.name`, `.money`, `.reputation` (1 dp) | |
| `your_club.sponsor_and_membership_income_per_week` | `sponsor_income` |
| `your_club.running_costs_per_week` | `running_costs` (entry fees not included) |
| `your_club.facilities` | levels |
| `your_club.upgrade_costs` | `{f: upgrade_cost(level)}` for facilities below level 5 |
| `your_club.athletes` | `_view_athlete` for each athlete, in slot order |
| `your_club.crew_cohesion` | all stored cohesion values, including crews with retired athletes |
| `your_club.workout_library` | each workout plus `minutes = round(tr.duration(w))`, `trimp_men`, `trimp_women` (rounded `tr.trimp`) |
| `your_club.current_plans` | `{aid: _plan_view}` |
| `your_club.news` | last step's news |
| `league_table` | all clubs sorted by `(-points, name)`: `club` (name), `total_points`, `season_points`, `season_titles`, `national_team_places_ever`, `reputation` (integer) |
| `national_team` | the latest `national_teams` entry, places shown as `{"club", "crew", "time"}` (no ids), or None. It stays the previous season's team until the next season's first selection meet |
| `last_meet` | from `results[-1]`: `name`, `season`, `week`, `conditions` (the real weather), `finals: {event: [[place, club name, time or status], ...]}` for lanes that reached the final only, and `your_boats: [[event, place, reached, crew names, time or status], ...]` for every round result of this club |

`coaches.compact` shrinks this further for the AI prompt (see [ai-and-bots.md](ai-and-bots.md)); the
bots read it as is.

---

## 6. `step(decisions)` (`engine.py:287-308`)

`decisions` = `{club_id: decision}`; missing or falsy entries become `{}`, unknown club ids are ignored.
Asserts `not finished`. Order, all clubs simultaneously:

1. Clear every club's `news`. For every athlete set `out = injured > 0` (unavailable for this whole week,
   as the coach was told) and `hurt = None` (set if something happens this week).
2. `_sanitise` each decision.
3. `_upgrades`.
4. `_training` (new workouts and plans, then 7 days of training, illness, injury, morale).
5. If the week has a meet: `_entries` for every club, then `_meet`.
6. `_finances`.
7. For every athlete with `out` set: `injured = max(0, injured - 1)`. Then cut each club's news to
   `MAX_NEWS` (30) lines.
8. `_snapshot`.
9. `_advance` (may run `_end_season`, which adds more news after the cut).

### Availability timeline (verified)

- An athlete with `injured = N > 0` at the start of a week is `out`: no session is done that week, the
  athlete cannot race, and `injured` drops by 1 at the end of the week. The observation before that week
  showed `unavailable_weeks: N`, which counts the current week.
- An injury in this week's training sets `injured = N` (1-8) with `out` still False, so there is no
  decrement this week; the athlete misses the next N weeks. The same-week meet entry is refused
  ("fell ill or was injured this week").
- An illness this week (`hurt = "ill"`) cancels the sessions from a random day to Sunday and blocks this
  week's meet, but sets no `injured` count: the athlete is available again next week.

### `_sanitise(d)` (`engine.py:311-323`)

Non-dict -> `{}`. Returns `{"workouts": dict or {}, "plans": dict or {}, "entries": {event: [list of str, ...]}
for every event in EVENTS, "upgrades": [str, ...]}`. A non-list boat becomes `[]`; non-strings inside boats
and upgrades are dropped. Other keys (`reasoning`, `notebook`, anything else) are ignored by the engine.

### `_upgrades(clean)` (`engine.py:325-339`)

Only the first 5 requested names are looked at. For each, in order: unknown name -> news
`Unknown facility '<f[:30]>'.`; if one upgrade was already bought this week, the level is 5, or
`money < upgrade_cost(level)` -> news `Upgrade of <f> refused (limit, max level or not enough money).`;
else pay, `+1` level, news `Upgraded <f> to level <n>.` Upgrades cannot cause debt and take effect at once
for this week's training and racing.

### `_programme(club, decision)` (`engine.py:341-373`)

Called from `_training` for each club.

1. Takes the first `tr.MAX_WORKOUTS` (16) items of `decision["workouts"]`. Name = `str(name)[:30].strip()`.
   Rejected (news `Workout '<name>' rejected (bad format or over 180 minutes).`) if `tr.clean_workout`
   returns None, the name is empty, is `"rest"`, or contains `"+"`. A new definition with an existing name
   replaces the old one.
2. `library = {**club["library"], **defined}`.
3. For each athlete whose id is a key in `decision["plans"]`, `tr.clean_plan(plan, library)`; a valid plan
   replaces the stored one, an invalid one (None) keeps the old plan. Issues are collected as
   `"<athlete name>: <issue>"` in a set; at most 8 (sorted) become news `Plan problem - <issue>.` Plan keys
   that are not this club's athlete ids are ignored silently.
4. Library cap: `in_use` = every workout name in current athletes' plans, plus the `DEFAULT_PLAN` workouts
   (if present) when any athlete has no plan. Keep the first 16 of
   `sorted(library, key=lambda n: (n not in in_use, n not in defined, n))`: in use first, then newly
   defined, then alphabetical. If in-use workouts were dropped (more than 16 in use), they are removed from
   every stored plan (those days lose that session) and news
   `Library full: removed workouts still in use (...). Those sessions are now rest.`

### `_training(clean)` (`engine.py:375-426`)

`phase = week_info(season, turn)[2]`. For each club: `_programme`, then
`default, _ = tr.clean_plan(DEFAULT_PLAN, club["library"])` (rebuilt each week from the current library) and
`atl_days = tr.ATL_DAYS - 0.25 * (physio - 1)` (7.0, 6.75, 6.5, 6.25, 6.0 days). For each athlete, with
`rng = rng("train", season, turn, cid, aid)`:

1. `plan = club["plans"].get(id) or default`. `done[d][i] = not out` for every planned session.
2. `tol = tr.tolerance(age, physio, gender)`; `guard = 1.12 - 0.12 * physio`.
3. **Illness** (only if not `out`), rolled from last week's state:
   ```
   mono   = (load_log or {}).get("monotony", 1.5)        # last week's monotony, rounded to 1 dp
   chance = 0.004 * (1.6 if phase == "winter" else 1.0) * (1 + max(0, mono - 2.0))
            * (1 + fatigue / 50) * guard                 # fatigue = last week's value, after racing
   if rng.random() < chance:
       first = rng.randint(0, 6); sessions on days first..6 are not done; hurt = "ill"
       news "<name> fell ill on <Mon..Sun> and missed the rest of the week."
   ```
   At the start (fatigue 18, no log, physio 1) the chance is 0.008704 in winter and 0.00544 otherwise.
4. `week = tr.simulate_week(plan, library, gender, ctl, atl, weeks, done, atl_days=atl_days)`; store `ctl`,
   `atl`, `weeks = week["history"]`.
5. `fatigue = tr.fatigue_index(ctl, atl, tol)` (this replaces last week's value, including any race fatigue).
6. `load_log = {"trimp_by_day": [7 rounded], "weekly_trimp", "minutes" (rounded), "sessions_missed"
   (planned sessions not done), "load_vs_prior_3_weeks" (2 dp), "monotony" (1 dp)}`.
7. `_adapt(a, week, phase, fac, tol)`, for `out` athletes too, so they detrain.
8. If `out`: `morale -= 1` and stop here (no injury roll, no other morale change).
9. **Injury** (only if `hurt` is still None, so not on an illness week): if
   `rng.random() < tr.injury_risk(week, tol, fragility, physio, gender, False)`:
   `injured = tr.injury_length(rng, physio)`, `injury = tr.injury_site(rng, gender)`, `hurt = "injured"`,
   news `<name>: <site> injury in training, out for N week(s) from next week.`
10. **Morale**: `fatigue > 65` -> `-1.5`; elif `week["monotony"] > 2.5` -> `-0.5`; else
    `morale += (65 - morale) * 0.05` (drifts toward 65). Applies to athletes who fell ill or were just
    injured too. All morale changes clamp to 0-100.

### Worked example: one simulated week

Seed 3, `world.step({})` in week 1 (winter), so every athlete trains the default plan. Athlete A5 is a man
aged 20, physio 1; A15 is a woman aged 20. Both start with CTL = ATL = 100, history `[700, 700, 700]`,
fatigue 18, morale 70. `k_ctl = 1 - e^(-1/42) = 0.023528`, `k_atl = 1 - e^(-1/7) = 0.133122`.

| Day | Session | Man TRIMP | Man CTL / ATL | Woman TRIMP | Woman CTL / ATL |
|---|---|---|---|---|---|
| Mon | gym | 85.986 | 99.670 / 98.134 | 97.377 | 99.938 / 99.651 |
| Tue | steady | 80.388 | 99.217 / 95.772 | 92.259 | 99.758 / 98.667 |
| Wed | rest | 0 | 96.882 / 83.023 | 0 | 97.410 / 85.532 |
| Thu | drills | 49.716 | 95.772 / 78.589 | 58.286 | 96.490 / 81.905 |
| Fri | gym | 85.986 | 95.542 / 79.574 | 97.377 | 96.511 / 83.965 |
| Sat | steady | 80.388 | 95.186 / 79.682 | 92.259 | 96.411 / 85.069 |
| Sun | rest | 0 | 92.946 / 69.075 | 0 | 94.142 / 73.744 |

Results stored by the engine:

| | Man (A5) | Woman (A15) |
|---|---|---|
| `load_log` | `trimp_by_day [86, 80, 0, 50, 86, 80, 0]`, weekly 382, 284 min, ratio 0.55, monotony 1.5 | `[97, 92, 0, 58, 97, 92, 0]`, weekly 438, 284 min, ratio 0.63, monotony 1.5 |
| tolerance | 123.0 | 140.49 |
| fatigue | 0 (`18 + (69.07 - 92.95) * 0.9` is negative, clamped) | 0 |
| injury risk (fragility 1.0) | 0.003503 (284 min x 0.74 per 1000 h; no spike) | 0.004828 |
| morale | 69.75 (`70 + (65 - 70) * 0.05`) | 69.75 |
| skill change | sprint -0.25, endurance +0.261, technique +0.182, strength +0.429 | sprint -0.25, endurance +0.143, technique +0.208, strength +0.324 |

The man's gains, from `_adapt` with stimulus endurance 117, sprint 0, technique 111, strength 64.5 minutes:
`youth = 1.26`, `freshness = 1.1`, `overload = 1.0`, facility 1.0, phase winter.

| Skill | dose | room | gain | fade | net |
|---|---|---|---|---|---|
| sprint | 0 | 0.821 | 0 | 0.25 | -0.25 |
| endurance | 0.900 | 0.508 | 0.2609 | 0 | +0.2609 |
| technique | 1.354 | 0.353 | 0.1817 | 0 | +0.1817 |
| strength | 1.112 | 0.710 | 0.4292 | 0 | +0.4292 |

The club's money after the week: 25000 + 950 - 560 = 25390. Also that week, athlete "Ben Thorne" in the
same club fell ill on Wednesday.

### `_adapt(a, week, phase, fac, tol)` (`engine.py:429-442`)

```
youth     = clamp(1.6 - (age - 16) * 0.085, 0.2, 1.6)
freshness = clamp(1.2 - fatigue / 120, 0.4, 1.1)                   # fatigue just computed this week
overload  = 1 / (1 + 2.5 * max(0, week["mean_daily"] / tol - 1.1))
camp      = 1.08 if a["national"] else 1.0                         # senior or junior
for skill in SKILLS:
    dose     = week["stimulus"][skill] / tr.DOSE[skill]
    facility = fac["gym"] if skill in ("strength", "sprint") else fac["coaching"]
    room     = clamp((potential - a[skill]) / 30, 0.04, 1.0)
    gain = (WEEK_GAIN * (1 - exp(-dose)) * (0.82 + 0.18 * facility) * PHASE_GAIN[phase][skill]
            * youth * room * freshness * overload * camp)
    fade = DETRAIN[skill] * max(0, 1 - dose / 0.35)
    a[skill] = clamp(a[skill] + gain - fade, 10, 99)
```

`room` has a floor of 0.04, so skills keep creeping above potential. `fade` is zero once `dose >= 0.35`
(endurance 45.5, sprint 3.5, technique 28.7, strength 20.3 stimulus minutes a week). The largest possible
gain is about 2.1 points a week (dose large, level-5 facility, phase factor 1.3, age 16, fresh, selected).

### `_entries(club, decision)` (`engine.py:444-477`)

Returns `{event: [crew_ids, ...]}`. Loops boat number 0 for every event (EVENTS order), then boat number 1,
so a clash always costs the later boat. Empty boats are skipped silently. The first failing check gives news
`<event> boat <n> not raced: <problem>.`, in this order:

1. wrong size or duplicates -> `needs <size> different athletes`
2. unknown id -> `includes someone not in your club`
3. wrong gender -> `is a Men's race` / `is a Women's race`
4. overlaps the club's accepted boat in this event -> `puts the same athlete in both boats`
5. any athlete `out` -> `includes an athlete who was already unavailable this week`
6. any athlete `hurt` (ill or injured this week) -> `includes an athlete who fell ill or was injured this week`
7. any athlete already in 3 accepted boats -> `puts an athlete in more than 3 events`

Accepted boats count toward each athlete's 3 events. If boat 1 is refused, the club's boat 2 (if accepted)
gets `number` 0 in the meet. Selection-meet entries are validated the same way.

---

## 7. Racing

### `_meet(entries)` (`engine.py:480-540`)

`weather = conditions()`; `weight = 2` for `championships`, else 1. Report:
`{"season", "turn", "name", "type", "date" (Saturday, ISO), "conditions", "points_multiplier", "events": {}}`.

For each event in EVENTS order (so fatigue builds through the day):

1. `selecting = event[2:] in selection` (the meet's selecting boat classes).
2. Build the field in club order, then boat number. Per boat: `money -= ENTRY_FEE * size` (no money check,
   so this can cause debt). For crews: `key = "+".join(sorted(ids))`; the boat races with the cohesion stored
   **before** this meet, then `cohesion[key] = min(100, old + 16 + 5 * coaching)`. All crew ids go into `raced`.
3. No boats -> `events[event] = []`.
4. `ranking = _race_event(...)`; for each `place, boat` (1-based over the whole ranking):
   - If not `selecting`, the boat finished (`status is None`), reached the final and `place <= 9`:
     `pts = POINTS[place-1] * weight`, `prize = PRIZES[place-1] * weight`; add pts to `points`,
     `season_points` and this meet's `earned`, prize to `money`. Places 1-3 also add a medal and give each
     crew member `morale += 5 - place` (+4/+3/+2).
   - Lane dict: `place, club (name), club_id, crew (names), crew_ids, ages, time (None if not finished),
     status, reached (last stage raced), points`.

   Capsized or disqualified boats still take a place number (sorted after the finishers of their round) but
   get nothing. Equal times are ordered by a seeded `tie` draw, so there are no shared places.
5. After all events: if the meet selects, `_select_national_team(report, selection, weather)`.
6. Reputation: `share = sum(earned) / number of clubs`; each club
   `reputation = clamp(reputation + (earned - share) * 0.06, 0, 100)`. `earned` counts placing points only
   (doubled at the championships), not national-team points.
7. Every athlete not in `raced`, not `out` and not `hurt` loses 3 morale.
8. `results.append(report)`.

### `_race_event(event, weather, field)` (`engine.py:542-560`)

- `len(field) <= 9`: one `"final"`; the ranking is the final.
- Otherwise (10-16 boats; the maximum is 8 clubs x 2 boats): shuffle with `rng("draw", season, turn, event)`;
  heats are `draw[0::2]` and `draw[1::2]` (`"heat 1"`, `"heat 2"`).
  ```
  direct     = finishers among each heat's top 3
  semi_field = finishers among each heat's places 4-7
  out        = every other heat boat (8th and below, and any capsized or disqualified boat)
  semi       = _round("semi-final", semi_field)      (if non-empty)
  through    = semi finishers[:9 - len(direct)]
  final      = _round("final", direct + through)
  ranking    = final + sorted(semi losers) + sorted(out)   # key (status is not None, time or 0, tie)
  ```
  Normally 6 direct + 3 through = 9 finalists. If a top-3 heat boat capsizes, an extra semi boat goes
  through. If too few semi boats finish, the final is short and semi losers take places from 9 upward, but
  they score nothing because only `reached == "final"` scores. Semi losers are ordered by semi time, `out`
  by heat time.

Example (seed 3 demo, week 27, M_K1_500, flat calm): 16 boats, 9 in the final, 5 semi-final losers and one
boat out in each heat. Places 2 and 3 both had 123.42 s, split by the tie draw.

### `_round(event, weather, stage, boats)` (`engine.py:562-602`)

```
mix   = {s: w + extra.get(s, 0) for s, w in zip(SKILLS, weights)}; total = sum(mix.values())
base_time = elite[0 if event[0] == "M" else 1]; spread = SPREAD[event[2:]]
per athlete:
    day     = rng("dayform", season, turn, aid).gauss(0, 1.3)       # same value in every race that day
    skill   = sum(a[s] * mix[s] for s in SKILLS) / total + day
    fitness = 1 + 0.0006 * (clamp(ctl, 20, 160) - 90)
    form    = 1 + 0.0011 * clamp(ctl - atl, -30, 25)
    tired   = 1 - max(0, fatigue - 18) / 450
    score  += skill * fitness * form * tired * (0.93 + morale / 1000)
score /= size
if size > 1: score *= 0.94 + 0.09 * cohesion / 100
score *= 1 + 0.004 * (boats_level - 1)
rng = rng("race", season, turn, event, stage, cid, number)
score += rng.gauss(0, 1.6)
time = round(base_time * factor * (1 + (98 - score) * spread), 2)
tie = rng.random(); status = None; reached = stage
wobble = max(0, 70 - mean crew technique) / 70
if rng.random() < 0.006 * capsize_mult * wobble * (1.0 if size == 1 else 0.4): status = "capsized"
elif event.endswith("200") and rng.random() < 0.004: status = "disqualified (false start)"
effort = {"K1_1000": 3.2, "K1_200": 1.6}.get(event[2:], 2.4)
per athlete: fatigue = clamp(fatigue + effort, 0, 100)
             ctl += RACE_TRIMP[class] * (1 - exp(-1 / tr.CTL_DAYS))
             atl += RACE_TRIMP[class] * (1 - exp(-1 / tr.ATL_DAYS))
return sorted(boats, key=(status is not None, time, tie))
```

Worked example (seed 3, week 1 start state, athlete A5 alone in a flat-calm M_K1_500 final): weighted skill
54.142, day form +0.596, fitness 1.006 (CTL 100), form 1.0, tired 1.0, morale factor 1.0, score 55.066,
luck -1.852, time `97 * (1 + (98 - 53.214) * 0.0071) = 127.84` s. Afterwards fatigue 18 -> 20.4, CTL
100 -> 100.82, ATL 100 -> 104.66. One K1 1000 round adds 1.06 to CTL and 5.99 to ATL.

Notes: a crew technique mean of 70+ means no capsize risk; at technique 40 a K1 capsizes with chance 0.08% in
flat calm and 0.77% in crosswind. Every round (heat, semi, final) adds fatigue and load, and that fatigue
lowers `tired` for later rounds and events the same day. Time is computed for capsized boats too but
reported as None.

What score a time needs: with `fitness`, `form`, `tired`, morale and luck all neutral, a time within the
senior standard needs a score of at least 50.9 (K1 1000), 56.6 (K4 500), 64.2 (K1 500), 59.3 (K2 500) or
58.0 (K1 200); the junior standard needs 35.3, 42.8, 52.9, 46.4 or 44.7. A score of 60 gives a man
247.12 s (K1 1000) and 123.17 s (K1 500).

### `_select_national_team(report, selection, weather)` (`engine.py:604-646`)

At the season's first selection meet (week 27) a new team dict is appended and every athlete in every club
gets `national = None`. Week 34 adds its events to the same team. For each selecting event:

```
elite  = BOATS[class][2][gender] * CONDITIONS[weather][0]
finals = lanes with status None and reached == "final", in place order
for squad in ("senior", "junior"):
    for lane in finals, until 2 places are filled:
        junior squad: skip if any crew member is older than 18
        skip if lane.time > elite * (1 + STANDARD[squad])
        skip if this exact crew already holds a senior place in this event
        club: points + 8 / 5, season_points + 8 / 5, money + 900 / 500, reputation + 0.8, national_places + 1
        lane.points += 8 / 5; each crew member: national = squad, morale + 8
        news "<Senior|Junior> national team place in <event>: <names>."
```

One club can take both places of a squad. Places can stay empty if no boat is inside the standard.
`national` lasts until the next season's week-27 reset (so through the season break and weeks 1-26) and
gives the 1.08 `camp` gain multiplier; selected athletes still race for their club as normal.

---

## 8. Money, snapshot, calendar

### `_finances()` (`engine.py:649-656`)

Every week: `money += sponsor_income - running_costs` (reputation and facility levels after this week's
meet and upgrades). Then if `money < 0`: every athlete `morale - 3`, `reputation - 0.5`, news
`You are in debt: morale and reputation are falling.` There is no other debt consequence.

### `_snapshot()` (`engine.py:658-661`)

Appends to `history` after finances and the injury countdown, before `_advance`.

### `_advance()` and `_end_season()` (`engine.py:663-692`)

`turn += 1`; when `turn > 52`, `_end_season`:

1. Champion = `max(clubs, key=(season_points, reputation, seeded random key))`. `titles + 1`,
   `money + 6000`, `reputation + 6`; append to `champions`; news `Season <n> champion: <name>.` to every club.
2. If `season >= seasons`: `finished = True` and return. `turn` stays 53; nothing ages.
3. Otherwise `season += 1`, `turn = 1`, and per club: `season_points = 0`; for each athlete slot:
   `_age(a)`, then retirement chance by the new age: 32 -> 0.2, 33 -> 0.4, 34 -> 0.65, 35+ -> 1.0, else 0.
   If `rng("retire", season, cid, slot).random() < chance`, the athlete is replaced in the same slot by
   `_junior(club, gender, slot)`, its plan is removed, news `<old> retired. <new> joins from the youth academy.`

`_age(a)` (`engine.py:702-707`): `age + 1`; if `age >= 30`: `loss = (age - 29) * 0.8`,
`sprint -= loss * 1.4`, `strength -= loss * 1.0`, `endurance -= loss * 0.6` (clamped 10-99). Technique and
potential never change with age. Injuries are not shortened by the season break.

`_junior(club, gender, slot)` (`engine.py:694-699`): one `rng("junior", season, cid, slot)` stream draws the
age `choice([16, 16, 17])`, then a `_template`, then
`potential = clamp(potential + (scouting - 1) * 3, 40, 97)`, then a name unique across all clubs. A junior
starts like a founder: fatigue 18, morale 70, CTL/ATL 100, history `[700] * 3`, not injured, not national,
no plan (so it trains the default plan).

The oldest founders are 30, so the first possible retirement is at the start of season 3. With the default
1-season match (and with 2 seasons) nobody retires and no junior is created.

### `standings()` (`engine.py:709-711`)

Clubs sorted by `(-points, -titles, -reputation, name)`. Used by `run.py` and the report. (The observation's
league table uses only `(-points, name)`.)

---

## 9. Quirks and known issues

All verified in the code or by running it; none fixed.

1. **Squads are identical.** One set of templates is copied to every club, so every club's slot *k* has
   exactly the same numbers (`test_equal_start`).
2. **Dates differ slightly between seasons (fixed drift).** Each season starts on its own first Monday of
   October, so a meet's date can move by up to 6 days between seasons; week numbers and phases do not.
   `CALENDAR` and the rules text show season 1's dates; the report uses each season's real start.
3. **The starting load does not match any plan.** CTL = ATL = 100 and a history of 700 a week, but the
   default plan is 382 TRIMP a week for a man (438 for a woman). On the default plan fatigue falls to 0 in
   week 1 and CTL decays. Women start with the same numbers as men although the same work gives them about
   14% more TRIMP, so a woman on a bot's winter week at load 1.0 reads ratio 1.33 against 1.17 for a man.
4. **Skills fade under the default plan and the bots' winter week.** Neither has any Z4-Z6 water work, so
   sprint stimulus is 0 and sprint drops 0.25 every week (13 points over a season on the default plan).
5. **The illness roll uses last week's numbers.** Fatigue includes last Saturday's race effort, and
   monotony is the value rounded to 1 decimal place; the first week uses monotony 1.5.
6. **Race load and fatigue are added after Sunday.** Race rounds add CTL/ATL impulses and fatigue after the
   7 simulated days, not on Saturday, and the week's Saturday and Sunday sessions are trained as planned
   (a race does not cancel them). Next week's `fatigue_index` then replaces the race fatigue.
7. **The race ATL impulse ignores physio.** Training uses `atl_days = 7 - 0.25 * (physio - 1)`, but racing
   uses `1 - exp(-1 / tr.ATL_DAYS)` with the fixed 7 days (`engine.py:569`).
8. **The random-stream isolation is incomplete for racing.** The heat shuffle (`"draw"` stream) is applied to
   a field whose size and order depend on every club's entries, and whether heats happen at all depends on
   total entries, so one club's entries change other clubs' heats, rounds raced and therefore their `"race"`
   stream keys. A club's boat `number` is its index among *accepted* boats, so a refused first boat changes
   the second boat's luck stream.
9. **Day form is one draw per athlete per meet.** `rng("dayform", season, turn, aid)` is a new generator each
   call, so its first `gauss` repeats across heats, semi-finals, finals and events. It may be intended
   ("day form"), but it means an athlete's whole meet shares one luck value.
10. **The national standard is not equally hard in every boat.** Because `SPREAD` differs by class, a senior
    place needs a score of about 51 in K1 1000 but 64 in K1 500 (section 7).
11. **National selection lasts until the next season's first selection meet** (as the rules now say):
    `national` (and its 1.08 gain bonus) is cleared there. A K1 senior later selected as a junior at week 34
    becomes `"junior"`.
12. **Cohesion builds even if the boat capsizes, at selection meets too, and never decays.** Keys with
    retired athletes stay in `cohesion` forever (the observation includes them; `coaches.compact` filters
    them out of the prompt).
13. **Overriding a default workout changes the default plan.** The default plan is rebuilt from the club's
    current library each week, so a coach who redefines `steady`, `gym` or `drills` changes what every
    unplanned athlete trains. The bots do this with `drills` and `gym`.
14. **Entry fees can push a club into debt** (no money check), and upgrades are bought before income.
15. **News is capped after the season end (fixed).** The 30-line cut now runs after `_advance`, so the
    champion and retirement lines are included in the limit.
16. **History is one step behind the season bonus.** `_snapshot` runs before `_end_season`, so the
    champion's +6000 and +6 reputation show up only in the next week's snapshot, and never for the final
    season.
17. **The observation's league table breaks ties by name only**, unlike `standings()`; with every club on
    0 points the table is alphabetical.
18. **No retirements in 1- or 2-season matches** (section 8), so the youth academy and the scouting bonus to
    junior potential only matter with `--seasons 3` or more.
19. **`max_hr` and `rest_hr` are shown but unused.** No engine formula reads them; TRIMP uses fixed zone
    fractions of heart-rate reserve.
20. **`CALENDAR_SOURCES` is not used by any code**; it only documents the calendar.
