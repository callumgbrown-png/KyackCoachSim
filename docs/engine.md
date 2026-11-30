# engine.py reference

`engine.py` is the referee: it owns the whole game state (`World`), turns untrusted coach decisions into
state changes, runs training, health, measurement, racing, money and the calendar, and decides what each
club may see. One turn is one week; a season is 52 weeks. This page describes the code as it is. Line
references are `engine.py:<line>`; every number in an example was produced by running the code.

Since the stage 1 integration the engine no longer has its own body model. It calls the realism modules:

| Module | What the engine uses it for |
|---|---|
| `athletes.py` | hidden physiology of each new athlete (`generate_physiology`), `capacities(a)` |
| `adaptation.py` | starting capacities (`initial_capacities`), the weekly update (`adapt_week`), the race-day fitness-fatigue offset (`performance_multiplier`) |
| `physiology.py` | race times (`race_time`) and weather factors (`CONDITION_FACTORS`) |
| `life.py` | timetables and exam weeks (`make_life`), which sessions happen (`done_matrix`), winter (`winter_factor`) |
| `health.py` | niggles, injuries, illness, site restrictions and return ramps (`health_week`, `restricted_done`) |
| `monitoring.py` | the week's measurements (`weekly_observation`) and the coach's view of them (`observation_view`) |
| `training.py` | workouts, plans, TRIMP, `simulate_week`, `tolerance`, `fatigue_index` |

Related docs (not repeated here):

- [training.md](training.md): `training.py`. The engine calls it as `tr.*`.
- [physiology.md](physiology.md), [adaptation.md](adaptation.md), [health-and-life.md](health-and-life.md),
  [measurement.md](measurement.md): the realism modules.
- [ai-and-bots.md](ai-and-bots.md): `coaches.py` (the rules prompt and how the observation is shrunk for
  it), `bots.py` (the six rule-based clubs) and `run.py` (playing, saving, resuming, replaying).
- [report-and-tests.md](report-and-tests.md): `viewer.py` HTML report and `test_sim.py`.

Imports: `json`, `math`, `random`, `datetime.date`/`timedelta`, and `adaptation as ad`, `athletes as ath`,
`health`, `life as lf`, `monitoring as mon`, `physiology as ph`, `training as tr`. No wall-clock time and no
calls to the global `random` functions.

---

## 1. Module constants (code order)

| Constant | Line | Value / meaning | Used by |
|---|---|---|---|
| `TURNS_PER_SEASON` | 20 | 52 | `observation`, `_advance`, `CALENDAR`; `run.py`, `coaches.py`, `test_sim.py` |
| `SEASON_START` | 21 | `date(2026, 10, 5)`, the first Monday of October 2026; season *s* starts on the first Monday of October of 2026 + s - 1 | `week_info`; `viewer.py` (`season_start`) |
| `MEETS` | 24-31 | `{week: (name, type, selecting boat classes)}`: 27 "National Regatta and K1 selection" (`selection`, K1_200/K1_500/K1_1000), 31 "Regional Regatta" (`regatta`), 34 "National Regatta and crew selection" (`selection`, K2_500/K4_500), 39 "Inter-Club Regatta" (`regatta`), 44 "Regional Regatta" (`regatta`), 48 "National Championships" (`championships`) | `observation`, `step`, `_meet`; `run.py`, `coaches.py`, `test_sim.py` |
| `CALENDAR_SOURCES` | 32-37 | text saying where the calendar comes from. Not used by any code | documentation only |
| `MEET_TURNS` | 38 | `[27, 31, 34, 39, 44, 48]` | `week_info` (off-season test), `observation` (`next_meets`) |
| `RACE_WEEKDAY` | 39 | 5 (Saturday, counted from Monday = 0) | `week_info`, `_measure` (race load day) |
| `CALENDAR` | 55-57 | `{week: (label, phase, meet name or None, meet type or None)}` for weeks 1-52 **of season 1 only** | `viewer.py` only |
| `RACE_TRIMP` | 64 | TRIMP per race round, by boat class: K1_1000 45, K4_500/K1_500/K2_500 35, K1_200 28 | `_round` |
| `START_LOAD` | 65 | 100.0: starting CTL and ATL; starting `weeks` history = `[700.0] * 3`; also the measured-load start | `_athlete`, `_measure` |
| `DEFAULT_LIBRARY` | 67-74 | `steady` (water, 10 warm-up, 1 x 45 min Z2, 5 cool-down), `drills` (drills, 10 / 6 x 5 min Z1, 1 min rest / 5), `gym` (gym, 10 / 5 x 6 min Z3, 3 min rest / 5) | `__init__` |
| `DEFAULT_PLAN` | 75 | `{"week": ["gym", "steady", "rest", "drills", "gym", "steady", "rest"], "load": 1.0}` | `_training` (athletes with no plan), `_programme`; `run.py` |
| `GENDERS` | 76 | `{"M": "Men's", "W": "Women's"}` | setup, `EVENTS`, `_entries` messages |
| `BOATS` | 79-85 | `class: (crew size, (elite men s, elite women s))`: K1_1000 `(1, (207, 232))`, K4_500 `(4, (79.5, 91))`, K1_500 `(1, (97, 109))`, K2_500 `(2, (88, 99))`, K1_200 `(1, (34.5, 39.5))`. The race model's drag constants are fitted to these times (`physiology.DRAG`); they are also the base of the national standard | `EVENTS`; `coaches.py` |
| `EVENTS` | 87 | `{f"{g}_{b}": BOATS[b]}`; insertion order is race-day order: `M_K1_1000, W_K1_1000, M_K4_500, W_K4_500, M_K1_500, W_K1_500, M_K2_500, W_K2_500, M_K1_200, W_K1_200` | `_sanitise`, `_entries`, `_meet`, `_round`, `_select_national_team`; `bots.py`, `test_sim.py` |
| `CONDITIONS` | 90 | capsize multiplier only: flat calm 0.3, tailwind 0.6, headwind 1.0, crosswind and chop 3.0. The time effect is `physiology.CONDITION_DRAG` | `conditions`, `forecast`, `_round`; `coaches.py` |
| `DAY_FORM_SD` | 94 | 0.02: each paddler's power on a meet day x `exp(N(0, 0.02))` | `race_caps` |
| `BOAT_TIME_SD` | 95 | 0.006: each boat's time x `(1 + N(0, 0.006))` per round | `_round` |
| `MORALE_POWER` | 96 | 0.02: power x `1 + 0.02 * clamp((morale - 70) / 30, -1, 1)` | `race_caps` |
| `BOATS_FACILITY` | 97 | 0.00125: time / `(1 + 0.00125 * (boats - 1))`, at most 0.5% at level 5 | `_round` |
| `TRAINING_FACILITY` | 98 | 0.05: each gym or coaching level above 1 adds 5% to the matching dose | `_adapt` |
| `NATIONAL_CAMP` | 99 | 1.05: selected paddlers' doses x1.05 | `_adapt` |
| `TECH_RANGE` | 100 | `(0.80, 0.20)`: eff 0.80-1.00 shown as technique 0-100 | `technique` (capsize) |
| `HABITUAL_START` | 101 | `adaptation.PREV_HABITUAL` = 0.6: new athletes start at equilibrium with 60% of the reference week | `_template` |
| `PHYSIO_POTENTIAL` | 106 | `(22.0, 60/57)`: engine potential 40-97 maps to 22-82 on the 0-100 scale of `athletes.py` and `adaptation.py` | `physio_potential` |
| `TESTS` | 107 | `monitoring.TESTS`: `tt200`, `tt1000`, `strength` | `_sanitise`; `coaches.py` |
| `LOG_WEEKS` | 108 | 3 weeks of measurement rows shown to the coach; older weeks are summarised | `_view_athlete` |
| `MEASURE_KEEP` | 109 | 16 weekly measurement records kept per athlete | `_measure` |
| `FORECAST_ACCURACY` | 110 | 0.7 | `forecast`; `coaches.py` |
| `LANES` | 111 | 9 | `_race_event`; `coaches.py` |
| `POINTS` | 113 | `[12, 10, 8, 7, 5, 4, 3, 2, 1]` for final places 1-9 | `_meet` |
| `PRIZES` | 114 | `[500, 350, 250, 180, 130, 100, 70, 50, 30]` | `_meet` |
| `ENTRY_FEE` | 115 | 30 per seat per event | `_meet` |
| `BOATS_PER_CLUB` | 116 | 2 | `_entries`; `bots.py` |
| `MAX_EVENTS_PER_ATHLETE` | 117 | 3 | `_entries`; `bots.py` |
| `NATIONAL_PLACES` | 119 | 2 senior and 2 junior places per selecting event | `_select_national_team`; `viewer.py` |
| `JUNIOR_MAX_AGE` | 120 | 18 | `_select_national_team`; `viewer.py` |
| `STANDARD` | 124 | `{"senior": 0.10, "junior": 0.18}`: a time within this share above the (weather-adjusted) elite time. Set by eye with the race model | `_select_national_team`; `viewer.py`, `coaches.py` |
| `NATIONAL_POINTS` | 125 | `{"senior": 8, "junior": 5}` | `_select_national_team` |
| `NATIONAL_GRANT` | 126 | `{"senior": 900, "junior": 500}` | `_select_national_team` |
| `SQUAD_AGES` | 128 | `(16, 17, 18, 19, 20, 21, 23, 24, 26, 30)`; one man and one woman per age, so 20 athletes per club | `__init__`; `test_sim.py` |
| `FACILITIES` | 129-132 | `gym, boats, physio, coaching, scouting` with description strings (descriptions only go to the prompt) | `__init__`, `_upgrades`; `coaches.py`, `test_sim.py` |
| `MAX_LEVEL` | 133 | 5 | `_upgrades`, `observation` |
| `MAX_UPGRADES_PER_TURN` | 134 | 1 | `_upgrades` |
| `START_MONEY` | 135 | 25000 | `__init__` |
| `MAX_NEWS` | 136 | 30 news lines kept per club per step | `step` |
| `FIRST`, `LAST` | 138-141 | name pools: 16 first names per gender, 30 surnames | `_athlete` |

Removed in stage 1: `SKILLS`, `PHASE_GAIN`, `WEEK_GAIN`, `DETRAIN`, `SPREAD`, the skill weights in `BOATS`
and the time factors and skill weights in `CONDITIONS`.

Module functions:

- `week_info(season, week)` (`engine.py:42-51`): returns `(monday, race_day, phase)`.
  `monday` = the first Monday of October of year `2026 + season - 1`, plus `7 * (week - 1)` days;
  `race_day = monday + 5` days. The phase comes from the **week number**: weeks 1-21 `winter`, 22-30
  `spring`, 31-48 `summer`, 49-52 `off-season`. The phase is a calendar label only: it no longer changes
  how the body adapts. Bots use it to pick their week shape.
- `physio_potential(potential)` (`engine.py:144`): `22 + (60/57) * (potential - 40)`.
- `upgrade_cost(level)` (`engine.py:148`): `6000 * (level + 1)`: 12000, 18000, 24000, 30000 for 1->2 ... 4->5.
- `clamp(v, lo, hi)` (`engine.py:152`).

What each facility does (levels 1-5):

| Facility | Effects |
|---|---|
| `gym` | W' and peak-power (fmax) dose x `1 + 0.05 * (gym - 1)` in `_adapt` |
| `coaching` | CP and technique (eff) dose x `1 + 0.05 * (coaching - 1)`; cohesion gain per crew race `16 + 5 * coaching`; less noisy technique ratings (`monitoring.technique_view`) |
| `boats` | race time / `(1 + 0.00125 * (boats - 1))` (at most 0.5% faster) |
| `physio` | training ATL time constant `(tr.ATL_DAYS - 0.25 * (physio - 1)) / recovery`; `tr.tolerance(age, physio, gender)`; injury and niggle hazard x `1.12 - 0.12 * physio` (`health.individual_factor`); injury length minus 1 week if `physio >= 3`. Illness is **not** affected by physio |
| `scouting` | potential-range width `30 - 5 * scouting`; youth-academy junior potential `+ (scouting - 1) * 3` |
| all | running costs `+ 70 * (level - 1)` per facility per week |

---

## 2. World state

`World(seed, seasons, clubs)` (`engine.py:157`), `clubs` = list of `(club_id, name)`. `run.py` passes
`("claude", "Otterburn Kayak Club")`, `("codex", "Kingfisher Paddlers")` and then the six bot personalities,
so dict order is claude, codex, then the bots. Club ids never reach an observation (a test checks this).

### World-level fields

| Field | Meaning |
|---|---|
| `seed`, `seasons` | as passed |
| `season` (starts 1), `turn` (starts 1) | current position; `turn` is the week number 1-52 (53 after the final season ends) |
| `next_id` | next athlete number; ids are `"A1"`, `"A2"`, ... allocated club by club, so club 1 has A1-A20, club 2 A21-A40, ...; juniors continue the sequence |
| `clubs` | `{club_id: club dict}` |
| `results` | one meet report per meet (section 8) |
| `national_teams` | one dict per season that held a selection meet: `{"season", "events": {event: {"senior": [place], "junior": [place]}}}`, place = `{"club", "club_id", "crew" (names), "crew_ids", "time"}` |
| `history` | one snapshot per week: `{"season", "turn", "clubs": {cid: {"points", "money", "reputation" (1 dp)}}}` |
| `champions` | `[{"season", "club" (name), "points" (season points)}]` |
| `finished` | set when the last season ends |

### Squad generation (`engine.py:164-174`)

One `rng("setup")` stream draws 20 templates **once** (the 10 men in `SQUAD_AGES` order, then the 10
women), each with its own physiology stream `rng("physio", gender, i)`. Every club gets a deep copy of the
same templates, and slot *i* gets the same timetable in every club (`rng("life", 1, "template", i)`). All
clubs therefore start with exactly the same bodies, traits, potential, fragility, ages and timetables slot
by slot; only names and ids differ. Names come from `rng("name", cid, i)` and are unique across **all**
clubs.

`_template(rng, age, gender, physio_rng, bonus=0)` (`engine.py:192-207`):

```
base = 36 + min(age - 16, 9) * 2.3
best = max(clamp(base + rng.gauss(0, 6), 20, 75) for 4 draws)
potential = clamp(best + rng.uniform(6, 36) - max(0, age - 22) * 2, 40, 97)
potential = clamp(potential + bonus, 40, 97)                    # youth-academy scouting bonus
fragility = rng.uniform(0.6, 1.5)
t.update(athletes.generate_physiology(physio_rng, gender, age, physio_potential(potential)))
caps = adaptation.initial_capacities(traits, age, HABITUAL_START, mass_kg)
t.update(cp, wprime, fmax, eff = caps)                          # start at equilibrium
```

`generate_physiology` draws, in a fixed order: body (height, sitting height, mass, PHV age), heart rate
(max, rest, zone offsets), capacities, then hidden traits (trust, reticence, RPE bias, press ratio,
lever, adaptation traits `k` / `adapt_traits`, recovery). See [measurement.md](measurement.md). The
capacities it draws are then replaced by `initial_capacities`, so a new athlete starts at equilibrium with
60% of the reference week (their previous year), not with a jump or slump in the first weeks.

`_life(rng, age, season)` (`engine.py:209-212`): `life.make_life(rng, age, week_info(season, 1)[0])`, so
life.py uses the engine's first-Monday-of-October season start. Exam weeks are stored sorted.

`_athlete(t, gender, rng, taken)` (`engine.py:214-225`) assigns `id`, draws `"{first} {last}"` until it is
not in `taken`, then sets the remaining fields below.

### Club dict (`engine.py:175-179`)

| Field | Start | Visible to the owning coach? |
|---|---|---|
| `id`, `name` | | name yes |
| `money` | 25000 | yes |
| `reputation` | 20.0, clamped 0-100 | yes (1 dp; the league table rounds it to an integer for all clubs) |
| `facilities` | `{f: 1}` | yes |
| `athletes` | 20 athlete dicts; list position = "slot" used by retirement and timetables | via `_view_athlete` |
| `points` | 0, all-time championship points | yes (league table) |
| `season_points` | 0, reset each season | yes (league table) |
| `titles` | 0 | yes (league table) |
| `medals` | `[gold, silver, bronze]` counts | **hidden** (the report shows it) |
| `national_places` | 0, all-time count | yes (league table) |
| `cohesion` | `{"Aid+Aid(+...)": 0-100}`; key is the sorted crew ids | yes (`crew_cohesion`) |
| `news` | messages from the last `step` (cleared at its start, cut to 30) | yes |
| `plans` | `{athlete_id: {"week": [[names] x 7], "load": float}}` | as a summary (`current_plans`) |
| `library` | `{name: cleaned workout}`, at most `tr.MAX_WORKOUTS` = 16 | yes, with computed minutes and TRIMP |

### Athlete dict

| Field | Start | Visible? |
|---|---|---|
| `id`, `name`, `gender` (`"M"`/`"W"`), `age` | | yes |
| `height_cm` | from `generate_physiology`; never changes | yes |
| `sitting_height_cm` | never changes | no (used for the maturity offset, which is shown) |
| `cp`, `wprime`, `fmax`, `eff`, `mass_kg` | capacities; `mass_kg` never changes | **hidden** |
| `potential` | template | **hidden**; only `potential_range` |
| `fragility` | 0.6-1.5 | **hidden** (multiplies injury and niggle hazard) |
| `max_hr`, `rest_hr`, `hr_offset`, `hr_offset_thr`, `phv_age` | | **hidden**; used by `monitoring.py` for measured HR, TRIMP and maturity |
| `trust`, `reticence`, `rpe_bias`, `press_ratio`, `lever`, `k`, `adapt_traits`, `recovery` | hidden traits | **hidden**. `trust` never changes |
| `life` | `{"role", "slots" (7 x [am, pm] open?), "exam_weeks"}` | as text, e.g. `"school; busy Mon-Fri am; exams weeks 32-38"` |
| `fatigue` | 18.0, 0-100 (`tr.fatigue_index`) | **hidden** |
| `morale` | 70.0, 0-100 | **hidden** |
| `health` | `health.new_state(gender, fragility)`: niggle, injury, ill, ramp, guard, usual, recent | partly: `injury` site, `unavailable_weeks`, `return_volume` |
| `injured` | 0; weeks still unavailable (injury or illness), counting the current week | as `unavailable_weeks` |
| `injury` | None; site name, or `"illness"` | yes |
| `niggle`, `ill` | copies of the health state | **hidden** (a niggle shows only as soreness in wellness) |
| `national` | None, or `"senior"` / `"junior"` | as `national_team` |
| `ctl`, `atl` | 100.0 (true daily-TRIMP averages) | **hidden**; the coach sees `measured_load` |
| `weeks` | `[700.0] * 3`, the last 3 weekly TRIMP totals | **hidden** |
| `load_log` | None until the first week; then last week's true load summary | no (report and `run.py` only) |
| `measured` | weekly measurement records, last 16 | as `log`, `older`, `latest`, `measured_load`, `maturity_offset` |
| `tests`, `race_trimp`, `week_result`, `week_load` | per-week scratch fields | no |
| `out`, `hurt` | set at the start of each `step` (section 6) | no |

Other clubs' squads, money, facilities, plans and libraries are never in an observation.

---

## 3. Named random streams and exact replay

`rng(*key)` (`engine.py:188`) returns `random.Random("|".join(str(k) for k in (seed,) + key))`, a fresh
generator every call. String seeds are hashed with SHA-512, so they do not depend on `PYTHONHASHSEED`.

| Key | Where | Draws |
|---|---|---|
| `("setup",)` | `__init__` | potential and fragility of the 20 shared templates |
| `("physio", gender, i)` | `__init__` | one template's body, heart rate, capacities and traits |
| `("name", cid, i)` | `__init__` | founding athlete names |
| `("life", 1, "template", i)` | `__init__` | founding timetable of slot *i* (same in every club) |
| `("scout", cid, aid, level)` | `scouted_potential` | one `uniform(0, width)` per scouting level |
| `("weather", season, turn)` | `conditions` | `choice(CONDITIONS)` |
| `("forecast", season, turn)` | `forecast` | `random()`, then maybe `choice` |
| `("attend", season, turn, cid, aid)` | `_training` | `life.done_matrix`: one draw per planned session |
| `("health", season, turn, cid, aid)` | `_training` | `health.health_week`: 3 draws per available week, plus site and length |
| `("measure", season, turn, cid, aid)` | `_measure` | sessions, check-in, morning HR, tests, technique rating |
| `("draw", season, turn, event)` | `_race_event` | heat shuffle |
| `("dayform", season, turn, aid)` | `race_caps` | one `gauss(0, DAY_FORM_SD)` |
| `("race", season, turn, event, stage, cid, number)` | `_round` | time noise `gauss(0, BOAT_TIME_SD)`, tie-break, capsize, false start (200 m only) |
| `("champion", season)` | `_end_season` | one `random()` per club, in sorted club-id order |
| `("retire", season, cid, slot)` | `_end_season` | one `random()` (season = the new season) |
| `("life", season, "template", slot)` | `_end_season` | the new year's timetable for slot *slot* (same in every club) |
| `("junior", season, cid, slot)` | `_junior` | age choice, template potential and fragility, name |
| `("junior-physio", season, cid, slot)` | `_junior` | the junior's physiology |
| `("life", season, cid, slot)` | `_junior` | the junior's timetable |

Why replay is exact: every draw comes from a stream named by what it is for, and nothing else is
nondeterministic. The same seed plus the same decisions gives the same world; `run.replay` relies on this.

Because training, attendance, health and measurement streams are keyed per club and athlete, one club's
choices cannot change another club's luck there. Racing is not fully isolated; see Quirks.

---

## 4. Read-only helpers

- `scouted_potential(club, a)` (`engine.py:228-235`):
  ```
  width  = 30 - scouting * 5                           # 25 at level 1, 5 at level 5
  offset = rng("scout", cid, aid, scouting).uniform(0, width)
  lo = clamp(potential - offset, 20, 99)
  return [round(lo), round(clamp(lo + width, 20, 99))]
  ```
  The range is on the engine's 40-97 potential scale, not the physiology scale.
- `_life_text(life, week)` (`engine.py:238-249`): role, then `busy` and the closed slots (all five weekday
  mornings shortened to `Mon-Fri am`), then the exam weeks from this week on, e.g.
  `"work; busy Mon-Fri am, Thu pm, Sat pm"`.
- `_latest(history)` (`engine.py:252-263`): the most recent result of each test and technique rating as
  `[value, week]`: `tt200`, `tt1000` (seconds), `bench_pull_kg`, `tech` (1-10).
- `_view_athlete(club, a)` (`engine.py:265-279`): what a real coach knows (section 5).
- `_plan_view(club, aid)` (`engine.py:282-286`): `"default"` if no plan, else
  `{"week": ["+".join(day) or "rest", ...], "load": plan["load"]}`.
- `conditions(turn=None)` (`engine.py:288`): the real weather for `(season, turn)`, uniform over the 4
  conditions. One weather for every event of a meet.
- `forecast()` (`engine.py:291-297`): right 70% of the time, otherwise one of the other three.
- `technique(a)` (`engine.py:684-687`): `clamp((eff - 0.80) / 0.20 * 100, 0, 100)`. Hidden; used for capsize.
- `sponsor_income(club)` (`engine.py:299`): `int(580 + reputation * 18.5)`: 950 at reputation 20.
- `running_costs(club)` (`engine.py:302`): `140 + 21 * len(athletes) + sum(70 * (level - 1))`: 560 at start.

---

## 5. `observation(cid)` (`engine.py:305-357`)

Everything one club may know, built fresh before `step`. The result goes through
`json.loads(json.dumps(...))`, so it shares nothing with the world. `turn = min(self.turn, 52)`.

| Key | Content |
|---|---|
| `season`, `of_seasons`, `week`, `weeks_per_season` | position |
| `week_starting`, `training_phase` | Monday's ISO date and phase label from `week_info` |
| `meet_this_week` | if this week has a meet: `{"name", "type", "date", "selects_national_team_in", "weather_forecast"}`; else None |
| `next_meets` | up to 3 meets this season with week `>= week` |
| `your_club.name`, `.money`, `.reputation` (1 dp), `.sponsor_and_membership_income_per_week`, `.running_costs_per_week`, `.facilities`, `.upgrade_costs` | |
| `your_club.athletes` | `_view_athlete` for each athlete, in slot order (below) |
| `your_club.crew_cohesion` | all stored cohesion values |
| `your_club.workout_library` | each workout plus `minutes`, `trimp_men`, `trimp_women` |
| `your_club.current_plans` | `{aid: _plan_view}` |
| `your_club.news` | last step's news |
| `league_table` | all clubs sorted by `(-points, name)` |
| `national_team` | the latest `national_teams` entry, without ids |
| `last_meet` | from `results[-1]`: finals for every club, every round for this club's boats |

Each athlete in `your_club.athletes` (seed 3, A5 after week 1):

```json
{"id": "A5", "name": "...", "gender": "M", "age": 20, "height_cm": 176.8, "potential_range": [74, 99],
 "unavailable_weeks": 0, "injury": null, "return_volume": null, "national_team": null,
 "life": "work; busy Mon-Fri am, Thu pm, Sat pm", "load_tolerance_per_day": 123,
 "measured_load": "91/62", "maturity_offset": null, "log": ["1,4/5,234,884,296,95,64"],
 "older": null, "latest": {}}
```

| Field | Meaning |
|---|---|
| `potential_range` | scouted range (section 4) |
| `unavailable_weeks` | weeks still to miss, counting this one (injury or illness) |
| `injury` | injury site, or `"illness"`, or None |
| `return_volume` | the planned volume factor (0.5 or 0.75) while on a return ramp, else None |
| `life` | timetable text (section 4) |
| `load_tolerance_per_day` | `round(tr.tolerance(age, physio, gender))` |
| `measured_load` | `"CTL/ATL"` from **measured** TRIMP (`monitoring.measured_load`) |
| `maturity_offset` | Mirwald maturity offset in years, under-18s only |
| `log` | the last `LOG_WEEKS` = 3 weekly rows: `week,sessions done(/planned),minutes,sRPE,measured TRIMP,wellness,morning HR[,tests]` (`monitoring.ROW_LEGEND`) |
| `older` | summary of older kept weeks: range, mean TRIMP, mean sRPE, mean and lowest wellness, best tests |
| `latest` | `_latest` |

No capacities, skills, fatigue, morale, true CTL/ATL, heart-rate limits, niggles or traits.
`monitoring.HIDDEN_KEYS` lists the hidden athlete keys, and the tests check that none of them leak.

`coaches.compact` shrinks this further for the AI prompt (see [ai-and-bots.md](ai-and-bots.md)); the bots
read it as is.

---

## 6. `step(decisions)` (`engine.py:360-379`)

`decisions` = `{club_id: decision}`; missing or falsy entries become `{}`, unknown club ids are ignored.
Asserts `not finished`. Order, all clubs simultaneously:

1. Clear every club's `news`. For every athlete set `out = injured > 0` (unavailable for this whole week,
   as the coach was told) and `hurt = None`.
2. `_sanitise` each decision.
3. `_upgrades`.
4. `_training` (new workouts and plans; then per athlete: attendance, 7 days of training, any test, adaptation,
   health, morale).
5. If the week has a meet: `_entries` for every club, then `_meet`.
6. `_measure` (the week's measurements, race load included).
7. `_finances`.
8. `_snapshot`.
9. `_advance` (may run `_end_season`). Then cut each club's news to `MAX_NEWS` (30) lines.

There is no separate injury countdown any more: `health.health_week` counts injury and illness weeks
down inside `_training`.

### Availability timeline

- An injury rolled in this week's training: news `<name>: <site> injury in training, out for N week(s)
  from next week, then a gradual return.`, `injured = N`, `hurt = "injured"`, so this week's meet entry
  is refused. The next N weeks the athlete is `out` (cannot race) and does only the sessions the injury
  site allows, at 50% volume (`health.restricted_done`, `health.INJURED_LOAD`). Then a return ramp: 75%
  for a 1-week injury; 50% then 75% for 2-4 weeks; each step held 2 weeks for 5-8 weeks
  (`health.return_plan`). The athlete may race while on the ramp.
- An illness rolled this week: news `<name> is ill and will miss N week(s) from next week.` (N = 1, or 2
  with chance 0.2). The next N weeks no session is done; then one week at 75%.
- A niggle is not announced. It shows only as higher soreness in the wellness check-in. Training through
  it at full load (90% or more of planned volume) raises the injury chance (`health.NIGGLE_FULL`).

### `_sanitise(d)` (`engine.py:382-397`)

Non-dict -> `{}`. Returns `{"workouts": dict, "plans": dict, "entries": {event: [list of str, ...]} for every
event, "upgrades": [str, ...], "tests": {str(id): kind}}`. `tests` keeps at most 200 items whose value is
a key of `TESTS`. Other keys (`reasoning`, `notebook`, anything else) are ignored by the engine.

### `_upgrades(clean)` (`engine.py:399-413`)

Only the first 5 requested names are looked at. For each, in order: unknown name -> news
`Unknown facility '<f[:30]>'.`; if one upgrade was already bought this week, the level is 5, or
`money < upgrade_cost(level)` -> news `Upgrade of <f> refused (limit, max level or not enough money).`;
else pay, `+1` level, news `Upgraded <f> to level <n>.` Upgrades take effect at once.

### `_programme(club, decision)` (`engine.py:415-447`)

Called from `_training` for each club.

1. Takes the first 16 items of `decision["workouts"]`. Name = `str(name)[:30].strip()`. Rejected (news
   `Workout '<name>' rejected (bad format or over 180 minutes).`) if `tr.clean_workout` returns None, the
   name is empty, is `"rest"`, or contains `"+"`.
2. `library = {**club["library"], **defined}`.
3. For each athlete whose id is a key in `decision["plans"]`, `tr.clean_plan(plan, library)`; a valid plan
   replaces the stored one, an invalid one keeps the old plan. At most 8 issues become news
   `Plan problem - <issue>.`
4. Library cap: keep the first 16 of `sorted(library, key=(not in use, not newly defined, name))`. In-use
   workouts that are dropped are removed from every stored plan, with news `Library full: ...`.

### `_training(clean)` (`engine.py:449-508`)

`winter = life.winter_factor(turn, season start)` (1.0 in Dec-Feb, 0.5 in Nov and Mar, else 0). For each
club: `_programme`, then `default = tr.clean_plan(DEFAULT_PLAN, library)` and
`atl_base = tr.ATL_DAYS - 0.25 * (physio - 1)`. For each athlete:

1. `plan = club["plans"].get(id) or default`; `planned_min` = planned minutes x `plan["load"]`;
   `exam = turn in life["exam_weeks"]`.
2. **Which sessions happen:**
   - ill: none (`tr.NONE_DONE`);
   - injured: `health.restricted_done(plan, library, injury)`, run at `load x 0.5`;
   - otherwise `life.done_matrix(rng("attend", ...), life, turn, plan, trust, fatigue)` at
     `load x return-ramp factor` (1.0 with no ramp). A session in a closed slot moves to the other slot that
     day only if that slot is open and no other session is planned there; otherwise it is missed. Each
     remaining session is done with chance `0.90 + 0.06 (trust - 60) / 40 - 0.20 max(0, fatigue - 40) / 60`,
     x0.8 in an exam week (`life.compliance`).
3. `tol = tr.tolerance(age, physio, gender)`.
4. `week = tr.simulate_week(run, library, gender, ctl, atl, weeks, done, atl_days = atl_base / recovery)`;
   store `ctl`, `atl`, `weeks`; `fatigue = tr.fatigue_index(ctl, atl, tol)`; keep `week_result`,
   `week_load` for `_measure`; write `load_log`.
5. **Test:** if the club ordered one for this athlete and the athlete is not injured or ill, record
   `(6, kind)` (Sunday) and add `monitoring.TEST_TRIMP[kind]` (tt200 12, tt1000 22, strength 20) with
   `_add_load`. The test does not replace a planned session.
6. `_adapt(a, week, fac, tol)`.
7. **Health:** `volume = week minutes / planned_min`;
   `health.health_week(rng("health", ...), state, week, tol, physio, volume, winter, exam)`; then
   `_health_news` copies the new state to `injured`, `injury`, `niggle`, `ill` and writes the news above.
   Injury and niggle chances rise with hours, load spikes (judged against the usual week during a return),
   daily load over tolerance, very high Z6 or gym minutes, fragility and a niggle; physio lowers them.
   Illness chance is `0.004 x (1 + strain / ref) x (1 + winter) x (1 + exam)` with strain = weekly TRIMP x
   monotony. Details in [health-and-life.md](health-and-life.md).
8. **Morale:** `out` -> `-1`; elif `fatigue > 65` -> `-1.5`; elif monotony `> 2.5` -> `-0.5`; else drifts
   toward 65 by 5% a week. Clamped 0-100.

`_add_load(a, trimp)` (`engine.py:528-532`): one-off load on top of the week, `ctl += trimp (1 - e^(-1/42))`,
`atl += trimp (1 - e^(-1/7))`. Used by tests and races.

### `_adapt(a, week, fac, tol)` (`engine.py:535-546`)

```
dose  = adaptation.dose_from_week(week)                      # {cp, wprime, fmax, eff}, 1.0 = reference week
gym   = 1 + 0.05 * (gym - 1);  coach = 1 + 0.05 * (coaching - 1)
camp  = 1.05 if national else 1.0
dose  = {cp: cp * coach * camp, wprime: wprime * gym * camp, fmax: fmax * gym * camp, eff: eff * coach * camp}
fresh = adaptation.freshness_from_load(ctl, atl, tol)
caps  = adaptation.adapt_week(capacities, traits, dose, fresh, age)
```

Each capacity moves towards the level the dose supports (floor to ceiling, scaled by the athlete's
responder factor `k`): up at a rate scaled by `k`, youth and freshness; down with the athlete's own
detraining time constant. Ceilings and floors depend on age (maturation below 21, ageing above 30).
`mass_kg` never changes. See [adaptation.md](adaptation.md).

### `_measure()` (`engine.py:548-563`)

After the meet, for every athlete (including those out):
`monitoring.weekly_observation(rng("measure", ...), a, turn, week_result, prev, exam_week, tests, coaching,
rate_technique = turn % 4 == 0, library, load, START_LOAD, extra_load = {5: race TRIMP} if raced)`. The record
holds the session log (minutes, RPE, measured heart rate and TRIMP), the wellness check-in, morning HR, test
results, a technique rating every 4th week, and the measured CTL/ATL. It is appended to `measured`
(last 16 kept); `race_trimp` is reset. See [measurement.md](measurement.md).

### Worked example: one simulated week

Seed 3, `world.step({})` in week 1, so every athlete trains the default plan. A5 is a man aged 20 who works
(busy every weekday morning, Thursday evening and Saturday evening), trust 35, recovery 0.918, physio 1.
Capacities at the start: CP 212.5 W, W' 12,027 J, fmax 540 W, eff 0.949 (technique 74.5), mass 59.0 kg.

- Sessions: Mon gym, Tue steady and Fri gym move to the evening; Thu drills is missed (both slots busy);
  Sat steady stays in the open morning. 4 of 5 done, 234 minutes, true TRIMP `[86, 80, 0, 0, 86, 80, 0]` = 333.
- CTL 100 -> 91.86, ATL 100 -> 66.66 (ATL time constant 7 / 0.918 = 7.6 days); fatigue 0.
- Capacities after the week: CP 211.5, W' 11,856, fmax 538.7, eff 0.949. The default plan has no Z5-Z6 water
  work and less volume than the athlete's habitual week, so the power capacities drift down.
- Measured: row `1,4/5,234,884,296,95,64` (sRPE 884, measured TRIMP 296, wellness 95, morning HR 64),
  measured load `91/62`.

---

## 7. Entries

### `_entries(club, decision)` (`engine.py:565-598`)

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

Athletes on a return ramp and athletes with a (hidden) niggle may race.

---

## 8. Racing

### `_meet(entries)` (`engine.py:601-661`)

`weather = conditions()`; `weight = 2` for `championships`, else 1. For each event in EVENTS order (so
fatigue builds through the day):

1. `selecting = event[2:] in selection`.
2. Build the field in club order, then boat number. Per boat: `money -= ENTRY_FEE * size` (no money check).
   For crews: the boat races with the cohesion stored **before** this meet, then
   `cohesion[key] = min(100, old + 16 + 5 * coaching)`.
3. `ranking = _race_event(...)`; for each place: if not `selecting`, the boat finished, reached the final and
   `place <= 9`: points and prize (x weight); places 1-3 add a medal and `morale += 5 - place` per crew member.
4. After all events: if the meet selects, `_select_national_team`.
5. Reputation: each club `reputation += (earned - mean earned) * 0.06`.
6. Every athlete not raced, not `out` and not `hurt` loses 3 morale.

### `_race_event(event, weather, field)` (`engine.py:663-681`)

- `len(field) <= 9`: one `"final"`.
- Otherwise: shuffle with `rng("draw", ...)`; two heats; each heat's top 3 finishers go to the final, places
  4-7 to a semi-final, the rest are out; the semi fills the remaining final lanes. All rounds are on the same
  day with no rest beyond the race order (`competition.py` with ICF progression and rest is not wired in).

### `race_caps(a)` (`engine.py:689-695`)

```
day    = exp(rng("dayform", season, turn, aid).gauss(0, 0.02))        # same value all meet day
morale = 1 + 0.02 * clamp((morale - 70) / 30, -1, 1)
mult   = adaptation.performance_multiplier(ctl, atl) * day * morale
caps   = adaptation.race_day_capacities(capacities, mult)               # scales cp, wprime, fmax
```

`performance_multiplier` is the fitness-fatigue offset: `1 - 0.0854 * clamp((ATL/CTL - 0.6) / 0.4, 0, 2)`.
Steady training (ATL = CTL) costs 8.5% power; a taper that brings ATL/CTL to 0.6 or below removes it.
Earlier rounds the same day raise ATL, so they count too.

### `_round(event, weather, stage, boats)` (`engine.py:697-722`)

```
t = physiology.race_time([race_caps(a) for a in crew], boat_class, distance, gender,
                         cohesion=boat.cohesion, condition=weather)
t /= 1 + 0.00125 * (boats_level - 1)
rng = rng("race", season, turn, event, stage, cid, number)
time = round(t * (1 + rng.gauss(0, 0.006)), 2); tie = rng.random()
wobble = max(0, 70 - mean crew technique(a)) / 70
if rng.random() < 0.006 * CONDITIONS[weather] * wobble * (1.0 if K1 else 0.4): status = "capsized"
elif 200 m and rng.random() < 0.004: status = "disqualified (false start)"
per athlete: fatigue += {K1_1000: 3.2, K1_200: 1.6, else 2.4}; _add_load(RACE_TRIMP); race_trimp += RACE_TRIMP
return sorted(boats, key=(status is not None, time, tie))
```

`race_time` solves for the speed a crew can hold over the distance from CP, W', fmax, eff, crew mass,
cohesion and weather drag (see [physiology.md](physiology.md)).

Worked example (seed 3, start state, A5 alone, flat calm M_K1_500): 103.12 s with true capacities; 106.17 s
with the start-state fatigue mask (ATL = CTL, multiplier 0.9146), before day form and boat noise. The best
starting senior man in seeds 1, 3, 5, 7 and 11 does 99.3-102.7 s fully rested and 102.2-106.2 s at the start
state. Winning men's K1 500 times in demo seasons are about 100-112 s depending on seed and weather.

Capsize: technique below 70 is needed for any risk. At technique 40 a K1 capsizes with chance 0.08% in flat
calm and 0.77% in crosswind. Seed 3 squads range from technique 64 to 85, so capsizes are rare.

### `_select_national_team(report, selection, weather)` (`engine.py:724-766`)

At the season's first selection meet (week 27) a new team dict is appended and every athlete's `national`
is reset to None. Week 34 adds its events to the same team. For each selecting event:

```
elite  = BOATS[class][1][gender] * physiology.CONDITION_FACTORS[weather]
finals = lanes with status None and reached == "final", in place order
for squad in ("senior", "junior"):
    for lane in finals, until 2 places are filled:
        junior squad: skip if any crew member is older than 18
        skip if lane.time > elite * (1 + STANDARD[squad])          # 10% senior, 18% junior
        skip if this exact crew already holds a senior place in this event
        club: points + 8 / 5, money + 900 / 500, reputation + 0.8, national_places + 1
        each crew member: national = squad, morale + 8
```

`national` lasts until the next season's week-27 reset and gives the `NATIONAL_CAMP` dose bonus. With the
bots, places are rare: 0-7 a season across all clubs in demo seeds 1, 2, 3, 5, 7 and 11.

---

## 9. Money, snapshot, calendar

### `_finances()` (`engine.py:769-776`)

Every week: `money += sponsor_income - running_costs`. If `money < 0`: every athlete `morale - 3`,
`reputation - 0.5`, news `You are in debt: morale and reputation are falling.`

### `_snapshot()` (`engine.py:778-781`)

Appends to `history` after finances, before `_advance`.

### `_advance()` and `_end_season()` (`engine.py:783-816`)

`turn += 1`; when `turn > 52`, `_end_season`:

1. Champion = `max(clubs, key=(season_points, reputation, seeded random key))`. `titles + 1`,
   `money + 6000`, `reputation + 6`; news `Season <n> champion: <name>.` to every club.
2. If `season >= seasons`: `finished = True` and return.
3. Otherwise `season += 1`, `turn = 1`, and per club: `season_points = 0`; for each athlete slot: `_age(a)`,
   then retirement chance by the new age: 32 -> 0.2, 33 -> 0.4, 34 -> 0.65, 35+ -> 1.0. A retiring athlete is
   replaced in the same slot by `_junior`, with news `<old> retired. <new> joins from the youth academy.`
   Everyone else gets a new timetable for the new school, university or work year from
   `rng("life", season, "template", slot)`, so the same slot draws the same timetable in every club.

`_age(a)` (`engine.py:830-833`): `age + 1` only. Capacities follow on their own: the weekly update clamps
them to `adaptation.ceiling_at`, which rises with maturation below 21 and falls above 30. Height, sitting
height, mass and trust never change. Health state, measurements and injuries carry over the season break.

`_junior(club, gender, slot)` (`engine.py:818-827`): age `choice([16, 16, 17])`, a `_template` with the
scouting bonus `(scouting - 1) * 3` on potential and its own physiology stream, a name unique across all
clubs, and its own timetable. A junior starts like a founder: fatigue 18, morale 70, CTL/ATL 100, no plan.

The oldest founders are 30, so the first possible retirement is at the start of season 3.

### `standings()` (`engine.py:835-837`)

Clubs sorted by `(-points, -titles, -reputation, name)`. Used by `run.py` and the report.

---

## 10. Quirks and known issues

All verified in the code or by running it; none fixed.

1. **Squads are identical.** Every club's slot *k* has exactly the same body, traits and timetable
   (`test_equal_start`).
2. **Dates differ slightly between seasons.** Each season starts on its own first Monday of October.
3. **The starting load does not match the starting body.** CTL = ATL = 100 and a history of 700 a week for
   everyone, but capacities start at equilibrium with 60% of the reference week, and women get about 14% more
   TRIMP for the same work. At the start every athlete carries the full steady-training fatigue mask.
4. **The default plan lets capacities drift down.** It has no Z5-Z6 water work and less volume than the
   habitual week.
5. **Race and test load are added after Sunday.** They go through `_add_load` after the 7 simulated days;
   Saturday and Sunday sessions are trained as planned. The measured log puts race load on Saturday.
6. **A test does not use up a session slot.** `monitoring.TEST_SLOTS` says a test takes one of the day's
   slots, but the engine only adds the test load; Sunday's planned sessions still happen.
7. **One-off load ignores physio and recovery.** `_add_load` uses the fixed 7-day ATL constant, while
   training uses `(7 - 0.25 (physio - 1)) / recovery`.
8. **Illness ignores physio**, although the physio description says "fewer injuries and illnesses".
9. **Random-stream isolation is incomplete for racing.** The heat draw and the `"race"` stream keys depend on
   every club's entries.
10. **Day form is one draw per athlete per meet**, shared by every round and event that day.
11. **National selection lasts until the next season's first selection meet**, and its dose bonus with it.
12. **Cohesion builds even if the boat capsizes and never decays.**
13. **Overriding a default workout changes the default plan.** The bots do this with `drills` and `gym`.
14. **Entry fees can push a club into debt** (no money check).
15. **History is one step behind the season bonus.**
16. **The observation's league table breaks ties by name only**, unlike `standings()`.
17. **No retirements in 1- or 2-season matches.**
18. **Measurement week numbers restart each season.** Kept records carry over the break, so the log and
   `older` summary can mix week 52 and week 1.
19. **Weekday doubles are rare.** School and work close every weekday morning, so a weekday `a+b` usually loses
   its first session (it cannot move to the evening, where the second session is planned).
20. **`CALENDAR_SOURCES` is not used by any code.**
