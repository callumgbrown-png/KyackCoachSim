# training.py and monitoring.py

Exact reference for the training model (`training.py`, 252 lines) and the unconnected coach-observation
helpers (`monitoring.py`, 84 lines). One turn is one week. Line numbers are written `training.py:<line>`
and `monitoring.py:<line>`. Every number in the examples below was produced by running the code.

How the engine uses these results (skill gains, illness, morale, racing) is in [engine.md](engine.md).
How the constants reach the coaches' rules text is in [ai-and-bots.md](ai-and-bots.md). The tests that
cover this file are in [report-and-tests.md](report-and-tests.md). Open problems from the code review
are in [review-findings.md](review-findings.md).

`training.py` imports only `math`. It has no state; the only randomness is in `injury_site` and
`injury_length`, which take the caller's `random.Random`.

Sources, per the module docstring (`training.py:1-14`): the TRIMP formula, the zone 1-5 heart-rate-reserve
bands and the 1.25 / 1.5 load-trend levels come from the author's Kayak Coaching Toolkit; the injury rates
per 1000 training hours and the injury sites come from Gao et al. 2025; everything else is a game assumption.

---

## 1. Constants (`training.py:19-48`)

| Name | Line | Value | Used for |
|---|---|---|---|
| `ZONES` | 19 | `{1: 0.55, 2: 0.65, 3: 0.75, 4: 0.85, 5: 0.95, 6: 0.95}` | Fraction of heart-rate reserve (HRR) per zone: mid-points of the Toolkit's 50-60 ... 90-100% bands. Z6 (sprint) counts as 0.95 for load. `trimp`, `mean_hrr`; `coaches.py` |
| `ZONE_NAMES` | 20 | 1 recovery, 2 aerobic base, 3 tempo, 4 threshold, 5 VO2max, 6 sprint | Only the rules text (`coaches.py`). |
| `MAX_REP_MIN` | 21 | `{1: 150, 2: 120, 3: 60, 4: 30, 5: 8, 6: 2}` | Upper clamp for one rep's `work_min`, by (mode-capped) zone. |
| `REST_HRR` | 22 | `0.50` | HRR of the rest between reps. |
| `BANISTER` | 23 | `{"M": (0.64, 1.92), "W": (0.86, 1.67)}` | TRIMP coefficients `(a, b)`. |
| `MODES` | 24 | `("water", "drills", "gym")` | Allowed workout modes. |
| `MAX_SESSION_MIN` | 25 | `180` | Longest allowed cleaned workout (minutes). |
| `MAX_SETS` | 26 | `8` | Sets kept per workout. |
| `MAX_WORKOUTS` | 27 | `16` | Not used in this file. The engine caps a club's library, and the workouts accepted per week, with it (`engine.py:344`, `engine.py:366`). |
| `SESSIONS_PER_DAY` | 28 | `2` | Max workouts on one plan day. |
| `LOAD_RANGE` | 29 | `(0.3, 1.4)` | Clamp for a plan's load factor. |
| `CTL_DAYS`, `ATL_DAYS` | 30 | `42`, `7` | Time constants of the fitness and fatigue averages. |
| `DAYS` | 31 | `("Mon", ..., "Sun")` | Illness news in the engine. |
| `BASELINE_FLOOR` | 32 | `150.0` | Lowest baseline for the load-trend ratio. |
| `DOSE` | 35 | `{"endurance": 130, "sprint": 10, "technique": 82, "strength": 58}` | Not used in this file. Weekly stimulus minutes that make one dose; the engine divides `week["stimulus"]` by it (`engine.py:436`). |
| `GYM_ZONE` | 37 | `{1: 0.45, 2: 0.7, 3: 1.0, 4: 1.15}` | Strength stimulus per gym minute by zone. |
| `INJURY_PER_1000H` | 40 | `{"M": 0.74, "W": 1.02}` | Base injury rate per 1000 training hours (Gao 2025). |
| `INJURY_SITES` | 42-45 | men: lower back 27.1, shoulder 20.8, knee 14.6, wrist 8.0; women: lower back 18.9, shoulder 15.6, wrist 12.2, knee 7.0 (percent) | `injury_site`. |
| `OTHER_SITES` | 46 | `("elbow", "neck", "ribs", "upper back")` | The remaining 29.5% (men) / 46.3% (women). |
| `INJURY_WEEKS` | 48 | `{1: 30, 2: 25, 3: 17, 4: 12, 6: 10, 8: 6}` (weeks: weight) | `injury_length`. An assumption: no study found reported time lost. |
| `SEX_LOAD` | 147 | `{"M": 1.0, "W": trimp_rate(0.65, "W") / trimp_rate(0.65, "M")}` = 1.14221 | Scales women's tolerance. |

Engine constants that matter here but live in `engine.py`: `START_LOAD = 100.0` (initial CTL and ATL;
initial weekly history `[700.0] * 3`, `engine.py:61`, `engine.py:185`) and facility levels 1 to `MAX_LEVEL = 5`.

---

## 2. Data formats

### Workout (after `clean_workout`)

```python
{"mode": "water" | "drills" | "gym",
 "warmup_min": number 0-40 (1 dp),
 "sets": [{"reps": int 1-40,
           "work_min": number 0.1-MAX_REP_MIN[zone] (2 dp),
           "rest_min": number 0-15 (2 dp),
           "zone": int 1-6}, ... at most 8],
 "cooldown_min": number 0-30 (1 dp)}
```

Key order is `mode, warmup_min, sets, cooldown_min`. Integer inputs stay `int` (`round(15, 1)` returns `15`).
Any other keys are dropped. The engine stores these in `club["library"]` keyed by workout name; names are
cleaned by the engine (`engine.py:345-347`: cut to 30 characters, stripped, not empty, not `"rest"`, no `"+"`).

### Plan (after `clean_plan`)

```python
{"week": [[name, ...], ... 7 lists],   # each list: 0-2 library names, in order, duplicates allowed
 "load": float}                        # one factor 0.3-1.4 (2 dp) that scales every session of the week
```

Raw input form: `{"week": [7 strings], "load": number}`, where a day string is `"name"`, `"name+name"` or
`"rest"`. A turn is one week: the 7 days are simulated once.

### `done`

A list of 7 lists of booleans, one per planned session (`done[d][i]`). The engine sets every entry to
`not out`, then sets the rest of the week to False when an athlete falls ill (`engine.py:385-397`).

---

## 3. `_number(v, lo, hi, default)` (`training.py:55-63`)

1. `bool` or anything that is not `int`/`float` (strings such as `"3"`, `None`, lists) returns `default`.
   Numeric strings are not parsed.
2. NaN, `inf`, `-inf` return `default`.
3. An `int` too large for a float (e.g. `10**400`) makes `math.isfinite` raise `OverflowError`, which is
   caught and returns `default`.
4. Otherwise returns `clamp(v, lo, hi)` (`training.py:51`). Out-of-range values are clamped, not rejected.

The return value keeps the input type, so callers apply `int()` or `round()`.

---

## 4. `clean_workout(w)` (`training.py:66-86`)

Returns a new safe dict or `None`:

1. `None` unless `w` is a `dict`, `w["mode"]` is a `str`, and it is in `MODES` (case-sensitive).
2. `w["sets"]` is iterated only if it is a `list`.
3. For each element that is a `dict` (others are skipped silently):
   - `zone = int(_number(zone, 1, 6, 2))`. Missing or bad zone means **zone 2**. Floats are truncated:
     `6.9 -> 6`, `0 -> 1`.
   - Mode cap: `gym` gives `min(zone, 4)`, `drills` gives `min(zone, 3)`.
   - `reps = int(_number(reps, 1, 40, 1))` (truncated: `2.7 -> 2`).
   - `work_min = round(_number(work_min, 0.1, MAX_REP_MIN[zone], 1), 2)`, using the capped zone. Missing
     means 1 minute. Water Z6 `work_min 5` becomes `2`; gym Z6 `work_min 100` becomes zone 4, `30`;
     drills Z5 `work_min 100` becomes zone 3, `60`.
   - `rest_min = round(_number(rest_min, 0, 15, 0), 2)`; negative becomes 0.
4. No valid set means `None`.
5. `warmup_min = round(_number(.., 0, 40, 0), 1)`, `cooldown_min = round(_number(.., 0, 30, 0), 1)`.
6. Only the **first 8 valid sets** are kept (500 sets give 8).
7. If `duration(out) > 180` the whole workout is `None`. It is not shortened.

| Input | Result |
|---|---|
| `{"mode": "water", "sets": [{}]}` | 1 set: reps 1, work 1, rest 0, zone 2; warm-up and cool-down 0 |
| set with `zone NaN, reps 1e400, work_min 10**400, rest_min -5` | the same |
| set with `zone True, reps "3", work_min None` | the same |
| `{"mode": "swim", ...}`, `{"mode": "WATER", ...}`, no sets, `sets: ["x"]` | `None` |
| water, warm-up 40, cool-down 30, one Z2 rep of 120 | `None` (190 min) |
| water, 1 set of 40 x 5 min Z1 | `None` (200 min) |

---

## 5. `duration(w)` (`training.py:89-91`) and `mean_hrr(w)` (`training.py:112-120`)

```
duration = warmup_min + cooldown_min + sum over sets of (reps * work_min + (reps - 1) * rest_min)
mean_hrr = (easy * 0.55 + sum(work * ZONES[zone] + rest * 0.50)) / duration    (0.0 if duration is 0)
```

Rest is counted only between reps inside a set, so a 1-rep set's `rest_min` is ignored and there is no
rest between sets. `mean_hrr` is used only for the per-session log in `simulate_week` (and is meant for
`monitoring.session_rpe`).

---

## 6. TRIMP (`training.py:94-109`)

### Banister formula

`banister_classic_trimp(duration_min, hrr_fraction, sex_weighting="male")` (`training.py:94-97`):

```
TRIMP = duration_min * HRR * a * exp(b * HRR)
(a, b) = BANISTER["W"] if str(sex_weighting).lower().startswith("f") else BANISTER["M"]
```

`trimp_rate(hrr, gender)` (`training.py:100-101`) = `banister_classic_trimp(1.0, hrr, "female" if gender == "W"
else "male")`: TRIMP per minute. Only exactly `"W"` is female.

| HRR | where used | men | women | women / men |
|---|---|---|---|---|
| 0.50 | rests | 0.8357 | 0.9911 | 1.186 |
| 0.55 | Z1, warm-up, cool-down | 1.0119 | 1.1851 | 1.171 |
| 0.65 | Z2 | 1.4491 | 1.6552 | 1.142 |
| 0.75 | Z3 | 2.0259 | 2.2569 | 1.114 |
| 0.85 | Z4 | 2.7821 | 3.0227 | 1.087 |
| 0.95 | Z5, Z6 | 3.7675 | 3.9924 | 1.060 |

### Workout TRIMP

`trimp(w, gender)` (`training.py:104-109`):

```
(warmup_min + cooldown_min) * rate(0.55)
+ sum over sets: reps * work_min * rate(ZONES[zone])  +  (reps - 1) * rest_min * rate(0.50)
```

The same formula applies to all three modes: a gym set in zone 3 earns Z3 TRIMP, and gym and drills
warm-ups count as Z1.

### Worked example: one interval workout, man and woman

`{"mode": "water", "warmup_min": 15, "cooldown_min": 10, "sets": [{"reps": 6, "work_min": 4, "rest_min": 2, "zone": 4}]}`
(duration 59 min, mean HRR 0.6636):

| Part | Minutes | Men | Women |
|---|---|---|---|
| Warm-up + cool-down at 0.55 | 25 | 25.299 | 29.628 |
| Work at Z4 (0.85) | 6 x 4 = 24 | 66.770 | 72.545 |
| Rests at 0.50 | 5 x 2 = 10 | 8.357 | 9.911 |
| **Total** | 59 | **100.426** | **112.084** |

The woman gets 11.6% more TRIMP for the same session. The engine's default library (`engine.py:63-70`):

| Workout | Minutes | TRIMP men | TRIMP women | women / men |
|---|---|---|---|---|
| `steady` | 60 | 80.388 | 92.259 | 1.148 |
| `drills` | 50 | 49.716 | 58.286 | 1.172 |
| `gym` | 57 | 85.986 | 97.377 | 1.133 |

---

## 7. `stimulus(w)` (`training.py:123-142`)

Returns useful work minutes per skill for one session (not scaled by gender; `simulate_week` multiplies by
the load factor).

- Warm-up + cool-down minutes (`easy`): for water and drills, `endurance += 0.4 * easy`,
  `technique += 0.3 * easy`. For gym, nothing.
- Rest minutes never count.
- For each set, `minutes = reps * work_min`:

| Mode | endurance | technique | sprint | strength |
|---|---|---|---|---|
| gym Z1 / Z2 / Z3 / Z4 | 0 | 0 | 0 | 0.45 / 0.7 / 1.0 / 1.15 |
| drills (any zone, max Z3) | 0.3 | 1.6 | 0 | 0 |
| water Z1 | 0.5 | 0.6 | 0 | 0.05 |
| water Z2 | 1.0 | 0.55 | 0 | 0.05 |
| water Z3 | 1.2 | 0.45 | 0 | 0.05 |
| water Z4 | 1.5 | 0.35 | 0.1 | 0.05 |
| water Z5 | 1.6 | 0.25 | 0.5 | 0.05 |
| water Z6 | 0.1 | 0.8 | 1.6 | 0.5 |

Interval example above: endurance `25 * 0.4 + 24 * 1.5 = 46.0`, technique `25 * 0.3 + 24 * 0.35 = 15.9`,
sprint 2.4, strength 1.2. Default library: `steady` endurance 51, technique 29.25, strength 2.25; `drills`
endurance 15, technique 52.5; `gym` strength 30.

---

## 8. `tolerance(age, physio, gender="M")` (`training.py:150-153`)

Daily TRIMP an athlete can absorb long-term:

```
(95 + min(age - 16, 7) * 7 + (physio - 1) * 3 - max(0, age - 31) * 3) * SEX_LOAD[gender]
```

No clamp. Rises 7 a year from 16 to 23, flat from 23 to 31, then falls 3 a year. Each physio level above 1
adds 3. Women's values are 1.142 times men's, to match their higher TRIMP for the same work.

| age | men physio 1 / 3 / 5 | women physio 1 / 3 / 5 |
|---|---|---|
| 16 | 95 / 101 / 107 | 108.5 / 115.4 / 122.2 |
| 18 | 109 / 115 / 121 | 124.5 / 131.4 / 138.2 |
| 20 | 123 / 129 / 135 | 140.5 / 147.3 / 154.2 |
| 23-31 | 144 / 150 / 156 | 164.5 / 171.3 / 178.2 |
| 35 | 132 / 138 / 144 | 150.8 / 157.6 / 164.5 |
| 40 | 117 / 123 / 129 | 133.6 / 140.5 / 147.3 |

Below 16 the `min()` term goes negative (age 14, physio 1: 81).

---

## 9. `clean_plan(plan, library)` (`training.py:156-171`)

Returns `(plan, problems)`, where `problems` is a list of strings.

1. If `plan` is not a `dict`, or `plan["week"]` is not a `list` (a tuple fails), or its length is not exactly
   7, returns `(None, ["week must list exactly 7 days"])`.
2. For each day:
   - A string is split on `"+"` and each part stripped. A non-string day (None, a number, a list) is rest.
   - Empty parts and exactly `"rest"` are removed. `"Rest"` is not special: it is an unknown name.
   - Each remaining name not in `library` adds `"unknown workout '<first 30 chars>'"` (once per occurrence;
     the engine de-duplicates with a set).
   - Unknown names are removed first, then the day is cut to the first 2. `"x+a+b"` gives `["a", "b"]`,
     `"a+a+a"` gives `["a", "a"]`.
   - Membership is only `name in library`; library values are not checked.
3. `load`: a list (the older 4-factor format) uses its first element, or 1.0 if empty. Then
   `round(_number(load, 0.3, 1.4, 1.0), 2)`: `2 -> 1.4`, `0.1 -> 0.3`, `1.234 -> 1.23`, `"1.2"`, NaN,
   `None` and `True` give 1.0. A missing `load` gives 1.0.
4. There is no limit on total daily minutes: two 180-minute sessions on one day are allowed.

---

## 10. `simulate_week(plan, library, gender, ctl, atl, history, done, atl_days=ATL_DAYS)` (`training.py:174-216`)

Runs 7 days. `plan` must already be cleaned and every name must be in `library` (a missing name raises
`KeyError`; the engine prunes plans when it drops library workouts, `engine.py:369-371`). `done` must have the
same shape as `plan["week"]`.

1. `k_ctl = 1 - exp(-1/42) = 0.0235283`, `k_atl = 1 - exp(-1/atl_days)` (`0.1331221` for 7 days).
2. For each day `d` and session `i`: if `done[d][i]` is False, log `{"day", "name", "done": False}` and skip.
   Otherwise, with `f = plan["load"]`:
   - `load += trimp(w, gender) * f`, `minutes += duration(w) * f`, `stim[skill] += stimulus(w)[skill] * f`.
   - Gym sets add `reps * work_min * f` to `gym_minutes`; water Z6 sets add it to `sprint_minutes`.
   - Log `{"day", "name", "done": True, "minutes", "hrr" (mean_hrr), "trimp"}`.
3. Daily update after the day's sessions: `ctl += (load - ctl) * k_ctl`, `atl += (load - atl) * k_atl`.
4. After day 7: `total = sum(days)`, `mean = total / 7`, `sd` = population standard deviation (divide by 7).
   - **Ratio** (the Toolkit's load-trend check): `previous = list(history)[-3:]`;
     `baseline = mean(previous)` if non-empty, else `total`; `ratio = total / max(baseline, 150)`.
     With no history and `total >= 150` the ratio is exactly 1.0; with `total < 150` it is `total / 150`.
   - **Monotony**: `min(6.0, mean / sd)` if `sd > 0`; if `sd == 0`, 6.0 when `mean > 0` (identical non-zero
     days) and 0.0 when the week is all rest.
5. Returns:

| Key | Meaning |
|---|---|
| `ctl`, `atl` | Values after day 7. |
| `days` | 7 daily TRIMP totals. |
| `weekly_trimp` | `total`. |
| `ratio`, `monotony` | as above. |
| `history` | `(previous + [total])[-3:]`; the engine stores it in `a["weeks"]`. |
| `mean_daily` | `total / 7`. |
| `stimulus` | The 4 skills' stimulus minutes, times the load factor. |
| `minutes` | Session minutes done, times the load factor. |
| `sprint_minutes`, `gym_minutes` | Z6 water work and gym work minutes, times the load factor (rests excluded). |
| `sessions` | One log entry per planned session, in day order. |

### Worked example: one week

The engine's default plan (`gym, steady, rest, drills, gym, steady, rest`, load 1.0) from the engine's
starting state (CTL = ATL = 100, history `[700, 700, 700]`, `atl_days = 7`):

| | Man | Woman |
|---|---|---|
| daily TRIMP | 85.986, 80.388, 0, 49.716, 85.986, 80.388, 0 | 97.377, 92.259, 0, 58.286, 97.377, 92.259, 0 |
| weekly TRIMP | 382.464 | 437.556 |
| CTL / ATL after day 7 | 92.946 / 69.075 | 94.142 / 73.744 |
| ratio | 382.464 / 700 = 0.5464 | 0.6251 |
| monotony | 1.5001 | 1.5076 |
| mean daily | 54.638 | 62.508 |
| minutes | 284 | 284 |
| gym / sprint minutes | 60 / 0 | 60 / 0 |
| stimulus | endurance 117, sprint 0, technique 111, strength 64.5 | the same |

The day-by-day CTL and ATL are in [engine.md](engine.md#worked-example-one-simulated-week). With age 20 and
physio 1: tolerance 123.0 (man) / 140.49 (woman), `fatigue_index` 0 for both, `injury_risk` at fragility 1.0
0.003503 / 0.004828.

Other verified cases (man, CTL = ATL = 100, `steady` = 60-minute Z2 session):

| Case | Result |
|---|---|
| `steady` every day, history `[700]*3` | weekly 562.715, monotony 6.0 (sd = 0), ratio 0.804 |
| `steady` every day, empty history | ratio 1.0 |
| `steady` once a week, empty history | weekly 80.388, ratio 0.536 (80.388 / 150), monotony 0.408 |
| all rest, history `[700]*3` | ctl 84.648, atl 36.788, monotony 0.0, ratio 0.0, history `[700, 700, 0]` |
| every session missed (`done` all False) | weekly 0, monotony 0.0, 7 sessions logged with `done: False` |
| history of 5 weeks | only the last 3 are used |

The bots' winter week (`bots.py`) at load 1.0 for a man aged 20, physio 1: 816.7 TRIMP, 585 minutes,
monotony 2.06. Injury risk at fragility 1.0 depends on the history: `[700]*3` 0.0072 (ratio 1.17);
`[700, 700, 0]` 0.0235 (ratio 1.75); `[0, 0, 0]` 0.183 (ratio 5.44, the baseline floor). For a woman the
same cases give 0.0124, 0.0472 and 0.25 (the cap).

---

## 11. `fatigue_index(ctl, atl, tol)` (`training.py:219-221`)

```
clamp(18 + (atl - ctl) * 0.9 + max(0, atl - tol) * 0.8, 0, 100)
```

18 at CTL = ATL with ATL below tolerance. `(60, 60, 90) -> 18.0`, `(55, 100, 90) -> 66.5`,
`(80, 40, 90) -> 0`, `(30, 200, 60) -> 100`.

---

## 12. `injury_risk(week, tol, fragility, physio, gender, niggle)` (`training.py:224-236`)

Weekly probability of an overuse injury:

```
base     = INJURY_PER_1000H[gender] / 1000 * week["minutes"] / 60      # Gao 2025, per training hour
ratio    = week["ratio"]
spike    = max(0, ratio - 1.25) + max(0, ratio - 1.5)                  # Toolkit levels: elevated, high
overload = max(0, week["mean_daily"] / tol - 1)
extra    = max(0, sprint_minutes - 25) / 60 + max(0, gym_minutes - 240) / 400
risk     = base * (1 + 3 * spike) * (1 + 4 * overload) * (1 + extra) * (3 if niggle else 1)
return min(0.25, risk * fragility * (1.12 - 0.12 * physio))
```

The physio factor is 1.00, 0.88, 0.76, 0.64, 0.52 for levels 1-5. Engine fragility is `uniform(0.6, 1.5)`
and the engine always passes `niggle=False`. A week with no minutes has zero risk. Example (man, 600 min,
ratio 1.6, mean daily 150, tolerance 123, 40 sprint and 300 gym minutes): 0.0457 at fragility 1 and physio 1;
0.0686 at fragility 1.5; 0.0238 at physio 5; 0.1372 with a niggle.

### `injury_site(rng, gender)` (`training.py:239-247`) and `injury_length(rng, physio)` (`training.py:250-252`)

- Site: `pick = uniform(0, 100)`, walk the gender's site shares in order; if past them all, a uniform choice
  of `OTHER_SITES` (29.5% for men, 46.3% for women).
- Length: weighted choice from `INJURY_WEEKS` (mean 2.87 weeks); with `physio >= 3`, one week less unless it
  is already 1 (mean 2.17).

---

## 13. How engine.py calls this module

Details are in [engine.md](engine.md); the call sites are:

- `engine.py:153` cleans `DEFAULT_LIBRARY` with `clean_workout` for every club.
- `engine.py:344-373` (`_programme`): takes at most `MAX_WORKOUTS` new workouts, cleans them, cleans each
  athlete's plan with `clean_plan` against the merged library, then cuts the library to 16 (in use first).
- `engine.py:380-401` (`_training`): athletes without a plan use `clean_plan(DEFAULT_PLAN, library)`; `done`
  is all False for unavailable athletes and False from the illness day on; then
  `simulate_week(plan, library, gender, ctl, atl, weeks, done, atl_days=ATL_DAYS - 0.25 * (physio - 1))`.
  **Physio shortens the fatigue time constant**: 7.0, 6.75, 6.5, 6.25, 6.0 days, so `k_atl` = 0.13312,
  0.13770, 0.14260, 0.14786, 0.15352. CTL is not adjusted.
- `engine.py:386`, `engine.py:403`, `engine.py:414`: `tolerance`, `fatigue_index` and one `injury_risk`
  roll per week; `injury_length` and `injury_site` set the injury.
- `engine.py:433-436` (`_adapt`): `mean_daily / tol` and `stimulus / DOSE`.
- `engine.py:569`, `engine.py:600-601`: race rounds add `RACE_TRIMP * (1 - exp(-1/CTL_DAYS))` to CTL and
  `RACE_TRIMP * (1 - exp(-1/ATL_DAYS))` to ATL, using the unadjusted 7 days.
- `engine.py:205`, `engine.py:272-273` and `run.py:50-51` show `tolerance`, `duration` and `trimp` (men and
  women) in observations and reports.

---

## 14. monitoring.py

**Nothing imports `monitoring.py`** (no `.py` file has `import monitoring` or `from monitoring`). It
imports only `clamp` from `training` (`monitoring.py:7`). It reads athlete keys that the engine does not
create: `trust`, `reticence`, `niggle` (`check_in`), `ill` (`morning_hr`), `lever` and `press_ratio`
(`bench_numbers`). Run on an engine athlete, `check_in` raises `KeyError: 'trust'`, `morning_hr`
`KeyError: 'ill'` and `bench_numbers` `KeyError: 'lever'`. `zone_bpm` and `technique_view` now work,
because the engine creates `max_hr`, `rest_hr` and `technique` (seed 3 athlete A1, max 205, rest 55:
Z1 `[130, 145]` ... Z5 `[190, 205]`).

Source, per its docstring (`monitoring.py:1-6`): the wellness score and its two warning levels come from the
author's Kayak Coaching Toolkit; everything else is a game assumption.

### Constants

| Name | Line | Value |
|---|---|---|
| `HR_BANDS` | 9 | Z1-Z5 as HRR ranges `(.50, .60) ... (.90, 1.00)`. Their mid-points equal `training.ZONES` 1-5, but the values are written twice, not shared. |
| `TESTS` | 10-14 | Descriptions of `tt200`, `tt1000`, `strength`. Not used. |
| `TEST_TRIMP` | 15 | `{"tt200": 12.0, "tt1000": 22.0, "strength": 20.0}`. Not used. |
| `TEST_HISTORY` | 16 | `4`. Not used. |

### Functions

`rng` is a `random.Random`; `a` is an athlete dict.

- `wellness_score(sleep, fatigue, soreness, stress, mood)` (`monitoring.py:19-22`):
  `round(((sleep-1)*25 + (5-fatigue)*25 + (5-soreness)*25 + (5-stress)*25 + (mood-1)*25) / 5)`. Items are
  meant to be 1-5, giving 0-100, but inputs are not checked (`(9, 0, 0, 0, 9) -> 155`). All best 100, all
  worst 0, all 3 50, `(4, 2, 3, 2, 4) -> 70`.
- `wellness_status(score)` (`monitoring.py:25-30`): `<= 40` "Coach check-in recommended", `<= 60` "Review
  before key intensity", else "OK".
- `_rating(value)` (`monitoring.py:33-34`): `int(clamp(round(value), 1, 5))`.
- `check_in(rng, a, exam_week)` (`monitoring.py:37-53`): weekly self-report.
  `hiding = max(0, (60 - trust) / 60) * reticence`. True levels: fatigue `1.6 + fatigue/20`; soreness
  `1.5 + max(0, atl - 60)/35 + (1.4 if niggle) + (1.8 if injured)`; stress `2.0 + (1.6 if exam_week) +
  max(0, 55 - morale)/18`; sleep `4.1 - fatigue/40 - (0.8 if exam_week)`; mood `1.2 + morale/23 -
  fatigue/60`. Reported: each plus `gauss(0, 0.5)`, with fatigue `- hiding`, soreness `- 1.3 * hiding`,
  mood `+ 0.5 * hiding`, then `_rating`. Draw order: sleep, fatigue, soreness, stress, mood. Returns the 5
  items plus `score` and `status`. At the engine's starting ATL of 100 the `atl - 60` term alone adds
  1.14 to every athlete's true soreness.
- `morning_hr(rng, a)` (`monitoring.py:56-58`): `round(rest_hr + max(0, fatigue - 35)/9 + (5 if ill) +
  gauss(0, 1.8))`.
- `zone_bpm(a)` (`monitoring.py:61-64`): `{"Z1": [lo, hi], ... "Z5"}` with
  `round(rest_hr + band * (max_hr - rest_hr))`. Rest 50, max 200 gives Z1 `[125, 140]` ... Z5 `[185, 200]`.
  No Z6.
- `session_rpe(rng, mean_hrr, minutes, fatigue)` (`monitoring.py:67-69`):
  `round(clamp(10*mean_hrr - 3.6 + minutes/60 + fatigue/30 + gauss(0, 0.6), 1, 10), 1)`.
- `bench_numbers(rng, a)` (`monitoring.py:72-79`): `growth = clamp(0.8 + (age-16)*0.05, 0.8, 1.0)`;
  pull = `(35 + strength)` (men) or `(22 + 0.68 * strength)` (women), times `growth * lever`; press =
  `pull * (0.97 men / 0.82 women) * press_ratio`. Each reported as `round(x * gauss(1, 0.025) / 2.5) * 2.5`.
- `technique_view(rng, a, coaching_level)` (`monitoring.py:82-84`):
  `int(clamp(round(technique/10 + gauss(0, 1.2 - 0.18*coaching_level)), 1, 10))`. Noise SD 1.02 at level 1,
  0.30 at level 5.

---

## 15. Quirks and known issues

All verified by running the code.

1. **Gender strings differ between the two TRIMP functions.** `banister_classic_trimp` picks the women's
   coefficients only for strings starting with `f`; passing `"W"` gives the men's result (60 min at 0.75:
   `"W"` 121.56, `"female"` 135.41). `trimp_rate` and `trimp` accept only exact `"W"` (`"w"` is male).
   Consistent today because the engine passes `"M"`/`"W"` to `trimp`.
2. **Women's tolerance uses one ratio for all zones.** `SEX_LOAD` is the Z2 ratio (1.142), but the
   women-to-men TRIMP ratio runs from 1.186 (rests) to 1.060 (Z5/Z6), so easy work still overloads women
   slightly more and hard work slightly less.
3. **Return from injury reads as a spike.** Three zero weeks leave history `[0, 0, 0]`; the next week's
   baseline becomes the 150 floor, so a normal week reads as ratio 5.4 and an injury risk of 0.18 (man) or
   the 0.25 cap (woman) at fragility 1.0 (section 10). The rules text warns about this; there is no
   return-to-training ramp (review item 3).
4. **The starting history is not gender-scaled.** `[700] * 3` for everyone, so the same plan gives a woman a
   higher first-week ratio than a man (section 10).
5. **Zones and reps are truncated, not rounded** (`int()` after clamping): zone 3.9 -> 3, reps 2.7 -> 2.
6. **Missing zone defaults to 2** in every mode, and `work_min` defaults to 1 minute.
7. **Rest is only between reps.** `rest_min` on a 1-rep set is ignored in `duration` and `trimp`; rest
   between sets is not modelled.
8. **Over-long workouts are rejected outright**, not shortened, while every field is clamped.
9. **Identical training days give the maximum monotony 6.0** (`sd == 0`), and a week with one session gives a
   very low value (0.41), so monotony rewards sparse weeks.
10. **No daily volume cap**: two 180-minute sessions on one day pass `clean_plan`.
11. **`clean_plan` problems are not de-duplicated** and `"Rest"` (capital R) is reported as unknown.
    Unknown names are removed before the 2-per-day cut, so they never take a session slot.
12. **`tolerance` is not clamped** and goes down for ages under 16 (81 at 14).
13. **Race load bypasses the physio adjustment** (`engine.py:569` uses `ATL_DAYS`, not the physio value).
14. **Drills ignore the zone for skill stimulus.** Every drills minute gives technique 1.6 and endurance 0.3
    whatever its zone (Z1-Z3); the zone only changes TRIMP. Gym zone does change strength (`GYM_ZONE`).
15. **monitoring.py is dead code**: not imported, reads 6 athlete keys the engine never creates, `TESTS`,
    `TEST_TRIMP` and `TEST_HISTORY` are unused, `wellness_score` does not validate its inputs, and
    `HR_BANDS` duplicates `training.ZONES`.
