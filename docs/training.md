# training.py and monitoring.py

Exact reference for the training model (`training.py`, 188 lines) and the unconnected coach-observation
helpers (`monitoring.py`, 84 lines). Line numbers are written `training.py:<line>` and
`monitoring.py:<line>`. Every number in the examples below was produced by running the code.

How the engine uses these results (skill gains, illness, morale, racing) is in [engine.md](engine.md).
How the constants reach the coaches' rules text is in [ai-and-bots.md](ai-and-bots.md). The tests that
cover this file are in [report-and-tests.md](report-and-tests.md). Open problems from the code review
are in [review-findings.md](review-findings.md).

`training.py` imports only `math`. It has no randomness and no state: every function is pure.

---

## 1. Constants (`training.py:16-29`)

| Name | Line | Value | Used for |
|---|---|---|---|
| `ZONES` | 16 | `{1: 0.55, 2: 0.65, 3: 0.75, 4: 0.85, 5: 0.95, 6: 0.95}` | Fraction of heart-rate reserve (HRr) per zone. Z1-Z5 are the mid-points of the Kayak Coaching Toolkit's %HRR bands (50-60 ... 90-100 %), per the comment at line 14. Z6 (sprint) is counted as 0.95 for load. |
| `ZONE_NAMES` | 17 | 1 recovery, 2 aerobic base, 3 tempo, 4 threshold, 5 VO2max, 6 sprint | Only the coaches' rules text (`coaches.py`). |
| `MAX_REP_MIN` | 18 | `{1: 150, 2: 120, 3: 60, 4: 30, 5: 8, 6: 2}` | Upper clamp for one rep's `work_min`, by (mode-adjusted) zone. |
| `REST_HRR` | 19 | `0.50` | HRr of the rest between reps. |
| `BANISTER` | 20 | `{"M": (0.64, 1.92), "W": (0.86, 1.67)}` | TRIMP coefficients `(a, b)` for men and women. |
| `MODES` | 21 | `("water", "drills", "gym")` | Allowed workout modes. |
| `MAX_SESSION_MIN` | 22 | `180` | Longest allowed cleaned workout (minutes). |
| `MAX_WORKOUTS` | 23 | `14` | Not used in this file. The engine caps a club's library and the workouts accepted per turn with it (`engine.py:283`, `engine.py:305`). |
| `SESSIONS_PER_DAY` | 24 | `2` | Max workouts on one plan day (`clean_plan`). |
| `WEEK_FACTOR_RANGE` | 25 | `(0.3, 1.4)` | Clamp for each weekly load factor. |
| `CTL_DAYS`, `ATL_DAYS` | 26 | `42`, `7` | Time constants of the fitness and fatigue averages. |
| `DOSE` | 29 | `{"endurance": 520, "sprint": 40, "technique": 330, "strength": 230}` | Not used in this file. Stimulus minutes per block that count as one full dose; the engine divides `block["stimulus"]` by it (`engine.py:363`). |

Engine constants that matter here but live in `engine.py`: `START_LOAD = 55.0` (initial CTL and ATL;
initial weekly history `[385.0] * 3`, `engine.py:40`, `engine.py:149`) and facility levels 1 to
`MAX_LEVEL = 5`.

---

## 2. Data formats

### Workout (after `clean_workout`)

```python
{"mode": "water" | "drills" | "gym",
 "warmup_min": float 0-40 (1 dp),
 "sets": [ {"reps": int 1-40,
            "work_min": float 0.1-MAX_REP_MIN[zone] (2 dp),
            "rest_min": float 0-15 (2 dp),
            "zone": int 1-6} , ... at most 8 ],
 "cooldown_min": float 0-30 (1 dp)}
```

Key order of the returned dict is `mode, warmup_min, sets, cooldown_min`. Integer inputs stay `int`
(Python's `round(15, 1)` returns `15`). Any other keys in the input are dropped. The engine stores
these dicts in `club["library"]` keyed by workout name; names are cleaned by the engine
(`engine.py:284-286`: stripped, cut to 30 characters, not empty, not `"rest"`, no `"+"`).

### Plan (after `clean_plan`)

```python
{"week": [[name, ...], ... 7 lists],   # each list: 0-2 library names, in order, duplicates allowed
 "load": [f1, f2, f3, f4]}             # 4 weekly volume factors, each 0.3-1.4 (2 dp)
```

Raw input form: `{"week": [7 strings], "load": [4 numbers]}`, where a day string is `"name"`,
`"name+name"` or `"rest"`. A turn ("block") is 28 days: the 7-day week played 4 times, week *i*
scaled by `load[i]`.

---

## 3. `_number(v, lo, hi, default)` (`training.py:36-44`)

1. `bool` (True/False) or anything that is not `int`/`float` (strings such as `"3"`, `None`, lists,
   `Decimal`, complex) returns `default`. Numeric strings are not parsed.
2. NaN, `inf`, `-inf` return `default`.
3. An `int` too large for a float (e.g. `10**400`) makes `math.isfinite` raise `OverflowError`, which
   is caught and returns `default`.
4. Otherwise returns `clamp(v, lo, hi)` (`training.py:32`: `max(lo, min(hi, v))`). Out-of-range
   values are clamped, not rejected. Note `1e400` in Python source is already `inf`.

The return value keeps the input type (an `int` stays `int`), so callers apply `int()` or `round()`.

---

## 4. `clean_workout(w)` (`training.py:47-67`)

Returns a new safe dict or `None`. Step by step:

1. `None` unless `w` is a `dict`, `w["mode"]` is a `str`, and it is in `MODES` (case-sensitive).
2. `w["sets"]` is iterated only if it is a `list`; a tuple or anything else counts as no sets.
3. For each element that is a `dict` (non-dicts are skipped silently):
   - `zone = int(_number(zone, 1, 6, 2))`. Missing or bad zone means **zone 2**. Floats are
     truncated, not rounded: `6.9 -> 6`, `3.9 -> 3`; `0 -> 1`.
   - Mode cap: `gym` gives `min(zone, 4)`, `drills` gives `min(zone, 3)` (`training.py:56-59`).
   - `reps = int(_number(reps, 1, 40, 1))` (truncated: `2.7 -> 2`).
   - `work_min = round(_number(work_min, 0.1, MAX_REP_MIN[zone], 1), 2)`, using the mode-capped zone.
     Missing means 1 minute. Example: water Z6 `work_min 5` becomes `2`; gym Z6 `work_min 100`
     becomes zone 4, `30`; drills Z5 `work_min 100` becomes zone 3, `60`.
   - `rest_min = round(_number(rest_min, 0, 15, 0), 2)`; negative becomes 0.
4. No valid set means `None` (`training.py:63`).
5. `warmup_min = round(_number(.., 0, 40, 0), 1)`, `cooldown_min = round(_number(.., 0, 30, 0), 1)`.
6. Only the **first 8 valid sets** are kept (`sets[:8]`). All sets were already validated, so extra
   sets cost time but never cause rejection; 500 sets give 8.
7. If `duration(out) > 180` the whole workout is rejected (`None`). It is not shortened.

Results from running it:

| Input | Result |
|---|---|
| `{"mode": "water", "sets": [{}]}` | 1 set: reps 1, work 1, rest 0, zone 2; duration 1 |
| set with `zone NaN, reps 1e400, work_min 10**400, rest_min -5` | same as above (all defaults, rest 0) |
| set with `zone True, reps "3", work_min None` | same as above |
| `{"mode": "swim", ...}`, `{"mode": "water"}`, `sets: []`, `sets: ["x"]` | `None` |
| water, warm-up 40, cool-down 30, one Z2 rep of 120 | `None` (190 min) |
| water, 1 set of 40 x 5 min Z1 | `None` (200 min) |

---

## 5. `duration(w)` (`training.py:70-72`)

```
warmup_min + cooldown_min + sum over sets of ( reps * work_min + (reps - 1) * rest_min )
```

Rest is counted only between reps inside a set: `reps - 1` rests, so a 1-rep set's `rest_min` is
ignored, and there is no rest between sets. Example: warm-up 15, 6 x 4 min with 2 min rest,
cool-down 10 gives `15 + 10 + 24 + 10 = 59`.

---

## 6. TRIMP (`training.py:75-90`)

### Banister formula

`banister_classic_trimp(duration_min, hrr_fraction, sex_weighting="male")` (`training.py:75-78`):

```
TRIMP = duration_min * HRr * a * exp(b * HRr)
(a, b) = (0.86, 1.67) if str(sex_weighting).lower().startswith("f") else (0.64, 1.92)
```

The docstring says the function comes from the author's Kayak Coaching Toolkit. Only strings
starting with `f`/`F` give the women's coefficients; `"W"`, `"w"`, `None` all give the men's.

`trimp_rate(hrr, gender)` (`training.py:81-82`) = `banister_classic_trimp(1.0, hrr, "female" if
gender == "W" else "male")`: TRIMP per minute. Only exactly `"W"` is female; `"w"` or `"X"` are male.

TRIMP per minute, from the code:

| HRr | where used | men | women | women / men |
|---|---|---|---|---|
| 0.50 | rests | 0.8357 | 0.9911 | 1.186 |
| 0.55 | Z1, warm-up, cool-down | 1.0119 | 1.1851 | 1.171 |
| 0.65 | Z2 | 1.4491 | 1.6552 | 1.142 |
| 0.75 | Z3 | 2.0259 | 2.2569 | 1.114 |
| 0.85 | Z4 | 2.7821 | 3.0227 | 1.087 |
| 0.95 | Z5, Z6 | 3.7675 | 3.9924 | 1.060 |

### Workout TRIMP

`trimp(w, gender)` (`training.py:85-90`):

```
(warmup_min + cooldown_min) * rate(0.55)
+ sum over sets: reps * work_min * rate(ZONES[zone])  +  (reps - 1) * rest_min * rate(0.50)
```

The same formula applies to all three modes: a gym set in zone 3 earns Z3 TRIMP, and gym/drills
warm-ups count as Z1.

### Worked example: one interval workout

`{"mode": "water", "warmup_min": 15, "cooldown_min": 10, "sets": [{"reps": 6, "work_min": 4, "rest_min": 2, "zone": 4}]}`
(duration 59 min):

| Part | Minutes | Men | Women |
|---|---|---|---|
| Warm-up + cool-down at 0.55 | 25 | 25 x 1.01195 = 25.299 | 25 x 1.18512 = 29.628 |
| Work at Z4 (0.85) | 6 x 4 = 24 | 24 x 2.78207 = 66.770 | 24 x 3.02272 = 72.545 |
| Rests at 0.50 | 5 x 2 = 10 | 10 x 0.83574 = 8.357 | 10 x 0.99107 = 9.911 |
| **Total** | 59 | **100.426** | **112.084** |

The default library (`engine.py:42-49`) for comparison: `steady` 60 min, 80.388 (M) / 92.259 (W);
`drills` 50 min, 49.716 / 58.286; `gym` 57 min, 85.986 / 97.377. Per workout, women get 12-17 %
more TRIMP than men in these examples (intervals 11.6 %, gym 13.3 %, steady 14.8 %, drills 17.2 %).

---

## 7. `stimulus(w)` (`training.py:93-113`)

Returns `{"endurance", "sprint", "technique", "strength"}` in "useful work minutes" for one session
(not scaled by gender or load factor; `simulate_block` applies the factor).

- Warm-up + cool-down minutes (`easy`): for water and drills, `endurance += 0.4 * easy` and
  `technique += 0.3 * easy`. For gym, nothing.
- Rest minutes never count.
- For each set, `minutes = reps * work_min`:

| Mode | endurance | technique | sprint | strength |
|---|---|---|---|---|
| gym (any zone) | 0 | 0 | 0 | 1.0 |
| drills (any zone, max Z3) | 0.3 | 1.6 | 0 | 0 |
| water Z1 | 0.5 | 0.6 | 0 | 0.05 |
| water Z2 | 1.0 | 0.55 | 0 | 0.05 |
| water Z3 | 1.2 | 0.45 | 0 | 0.05 |
| water Z4 | 1.5 | 0.35 | 0.1 | 0.05 |
| water Z5 | 1.6 | 0.25 | 0.5 | 0.05 |
| water Z6 | 0.1 | 0.8 | 1.6 | 0.5 |

Interval example above: endurance `25*0.4 + 24*1.5 = 46.0`, technique `25*0.3 + 24*0.35 = 15.9`,
sprint `2.4`, strength `1.2`.

---

## 8. `tolerance(age, physio)` (`training.py:116-118`)

Daily TRIMP an athlete can absorb long-term:

```
68 + min(age - 16, 7) * 6 + (physio - 1) * 3 - max(0, age - 31) * 3
```

No clamp, no gender term. Rises 6 per year from 16 to 23, flat from 23 to 31, then falls 3 per year.
Physio facility level adds 3 per level above 1.

| age | physio 1 | physio 3 | physio 5 |
|---|---|---|---|
| 16 | 68 | 74 | 80 |
| 18 | 80 | 86 | 92 |
| 20 | 92 | 98 | 104 |
| 23-31 | 110 | 116 | 122 |
| 35 | 98 | 104 | 110 |
| 40 | 83 | 89 | 95 |

Below 16 the `min()` term goes negative (age 14, physio 1: 56).

---

## 9. `clean_plan(plan, library)` (`training.py:121-135`)

Returns `(plan, problems)`, where `problems` is a list of strings.

1. If `plan` is not a `dict`, or `plan["week"]` is not a `list` (a tuple fails), or its length is not
   exactly 7, returns `(None, ["week must list exactly 7 days"])`.
2. For each day:
   - A string is split on `"+"` and each part stripped. A non-string day (None, a number, a list)
     becomes rest.
   - Empty parts and exactly `"rest"` are removed. `"Rest"` is not special: it is an unknown name.
   - Each remaining name not in `library` adds `"unknown workout '<first 30 chars>'"` to `problems`
     (once per occurrence; the engine de-duplicates with a set, `engine.py:291-299`).
   - Unknown names are removed first, then the day is cut to the first `SESSIONS_PER_DAY` (2). So
     `"x+a+b"` gives `["a", "b"]` and `"a+a+a"` gives `["a", "a"]`.
   - Membership is only `name in library`; the library values are not checked.
3. `load`: if `plan["load"]` is a list, entries 0-3 are used and anything after is ignored; missing
   entries are `1.0`. Each is `round(_number(x, 0.3, 1.4, 1.0), 2)`. Bad entries (NaN, `"1.2"`, True)
   become 1.0; `2 -> 1.4`, `0.1 -> 0.3`, `1.234 -> 1.23`. A non-list `load` gives `[1.0] * 4`.
4. There is no limit on total daily minutes: two 180-minute sessions on one day are allowed.

---

## 10. `simulate_block(plan, library, gender, ctl, atl, history, atl_days=ATL_DAYS)` (`training.py:138-173`)

Runs 28 days. `plan` must already be cleaned; every name must be in `library` or a `KeyError` is
raised (the engine prunes plans when it drops library workouts, `engine.py:307-310`).

1. Smoothing constants (`training.py:140`):
   `k_ctl = 1 - exp(-1/42) = 0.0235283`, `k_atl = 1 - exp(-1/atl_days)` (`0.1331221` for 7 days).
2. `previous = list(history)[-3:]` (the last up to 3 weekly totals before this block).
3. For each factor in `plan["load"]` (normally 4), for each of the 7 days:
   - `load = sum(trimp(library[n], gender) * factor for n in day)`.
   - Stimulus: `stim[skill] += stimulus(w)[skill] * factor`.
   - For each set: gym mode adds `reps * work_min * factor` to `gym_minutes`; otherwise zone 6 adds it
     to `hard_minutes` (returned as `sprint_minutes`). Zone 6 is only possible in water mode.
   - Daily update, same day the load is done (`training.py:159-160`):
     `ctl += (load - ctl) * k_ctl`, `atl += (load - atl) * k_atl`.
4. End of each week (`training.py:162-170`):
   - `total = sum(days)`, `mean = total / 7`, `sd` = population standard deviation (divide by 7).
   - **Ratio** (the Toolkit's load-trend check, per the comment at line 166):
     `baseline = mean(previous)` if `previous` is non-empty, else `total` (first week with no
     history); `ratio = total / max(baseline, 150.0)`. Then `previous = (previous + [total])[-3:]`.
     Consequences: with no history and `total >= 150`, week 1's ratio is exactly 1.0; with
     `total < 150` it is `total / 150`. Any baseline under 150 is raised to 150.
   - **Monotony** (Foster style, mean / sd): `min(6.0, mean / sd)` if `sd > 0`; if `sd == 0`, `6.0`
     when `mean > 0` (identical non-zero days) and `0.0` when all days are rest.
5. Returns:

| Key | Meaning |
|---|---|
| `ctl`, `atl` | Values after day 28 (floats). |
| `weekly_trimp` | List of the 4 weekly totals. |
| `peak_ratio` | `max` of the 4 weekly ratios. |
| `monotony` | Sum of the 4 weekly monotony values divided by 4. |
| `history` | The last 3 weekly totals (always 3 after a 4-week block); the engine stores it in `a["weeks"]`. |
| `mean_daily` | `sum(weekly_trimp) / 28`. |
| `stimulus` | Dict of the 4 skills, summed over 28 days with factors. |
| `sprint_minutes` | Zone 6 work minutes x factor. |
| `gym_minutes` | Gym work minutes x factor (rests excluded). |

Because every week repeats the same 7 days and monotony is scale-free, the 4 weekly monotony values
are equal (for factors > 0), so `monotony` equals the single-week value.

### Worked example: one block

Man, CTL = ATL = 55, history `[385, 385, 385]` (the engine's starting state), `atl_days = 7`,
library = default library plus the interval workout from section 6, plan
`week: ["intervals", "steady", "rest", "drills", "intervals+gym", "steady", "rest"]`,
`load: [1.0, 1.1, 1.2, 0.7]`.

Week 1 day by day (factor 1.0):

| Day | Sessions | Load | CTL after | ATL after |
|---|---|---|---|---|
| 1 | intervals | 100.426 | 56.069 | 61.047 |
| 2 | steady | 80.388 | 56.641 | 63.622 |
| 3 | rest | 0 | 55.308 | 55.152 |
| 4 | drills | 49.716 | 55.177 | 54.429 |
| 5 | intervals + gym | 186.412 | 58.264 | 71.999 |
| 6 | steady | 80.388 | 58.785 | 73.115 |
| 7 | rest | 0 | 57.402 | 63.382 |

Week 1: total 497.330, mean 71.047, sd 59.638, monotony 1.191, baseline 385, ratio 1.2918.

| Week | Factor | Total | Baseline (mean of previous 3) | Ratio |
|---|---|---|---|---|
| 1 | 1.0 | 497.330 | 385.000 | 1.29177 |
| 2 | 1.1 | 547.063 | 422.443 | 1.29500 |
| 3 | 1.2 | 596.795 | 476.464 | 1.25255 |
| 4 | 0.7 | 348.131 | 547.063 | 0.63636 |

Returned: `ctl 61.972`, `atl 58.831`, `peak_ratio 1.2950`, `monotony 1.191`, `mean_daily 71.047`,
`history [547.063, 596.795, 348.131]`, `stimulus {endurance 836.0, sprint 19.2, technique 571.2,
strength 147.6}` (one week's stimulus x 4.0, the sum of the factors), `sprint_minutes 0`,
`gym_minutes 120` (30 x 4.0).

With age 20 and physio 1: `tolerance = 92`, `fatigue_index = 15.17`, `injury_risk` at fragility 1.0
= `0.0098` (only the 1.25 spike threshold is passed, by 0.045).

Other verified cases (default library, man, CTL = ATL = 55):

| Case | Result |
|---|---|
| `steady` every day, history `[385]*3` | weekly 562.715, monotony 6.0 (sd = 0), peak ratio 1.4616 |
| `steady` every day, empty history | week 1 ratio 1.0 |
| `steady` once a week, empty history | weekly 80.388, peak ratio 0.536 (80.388 / 150) |
| all rest, history `[385]*3` | ctl 28.238, atl 1.007, monotony 0.0, peak ratio 0.0, history `[0, 0, 0]` |
| history of 5 weeks | only the last 3 are used |

---

## 11. `fatigue_index(ctl, atl, tol)` (`training.py:176-178`)

```
clamp(18 + (atl - ctl) * 0.9 + max(0, atl - tol) * 0.8, 0, 100)
```

18 at CTL = ATL with ATL below tolerance. Examples: `(60, 60, 90) -> 18.0`, `(55, 100, 90) -> 66.5`,
`(80, 40, 90) -> 0` (clamped), `(30, 200, 60) -> 100` (clamped).

---

## 12. `injury_risk(block, tol, fragility, physio)` (`training.py:181-188`)

Monthly probability of an overuse injury:

```
ratio    = block["peak_ratio"]
spike    = max(0, ratio - 1.25) + max(0, ratio - 1.5)        # Toolkit thresholds: elevated, high
overload = max(0, block["mean_daily"] / tol - 1)
extra    = max(0, sprint_minutes - 70) / 400 + max(0, gym_minutes - 320) / 1500
risk     = 0.008 * (1 + 5*spike + 7*overload) + 0.05 * extra
return min(0.6, risk * fragility * (1.12 - 0.12 * physio))
```

The minimum is `0.008 * fragility * physio_factor`; physio factor is 1.00 at level 1 and 0.52 at
level 5. Engine fragility is `uniform(0.6, 1.5)` (`engine.py:138`). Monotony does not enter this
formula (it drives illness in the engine). Examples: `peak_ratio 1.6, mean_daily 110, sprint 150,
gym 620, tol 92`: 0.0570 (fragility 1, physio 1), 0.0854 (fragility 1.5), 0.0296 (physio 5).

---

## 13. How engine.py calls this module

Details are in [engine.md](engine.md); the call sites are:

- `engine.py:121` cleans `DEFAULT_LIBRARY` with `clean_workout` for every club.
- `engine.py:283-306` (`_programme`): each turn takes at most `MAX_WORKOUTS` new workouts, cleans them
  with `clean_workout`, cleans each athlete's plan with `clean_plan` against the merged library, then
  cuts the library to 14 (in-use workouts first).
- `engine.py:319-326` (`_training`): athletes without a plan use `clean_plan(DEFAULT_PLAN, ...)`;
  injured athletes get `{"week": [[]] * 7, "load": [1, 1, 1, 1]}` (28 rest days). Then
  `simulate_block(plan, library, gender, a["ctl"], a["atl"], a["weeks"],
  atl_days=ATL_DAYS - 0.25 * (physio - 1))`.
  **Physio shortens the fatigue time constant**: levels 1-5 give 7.0, 6.75, 6.5, 6.25, 6.0 days, so
  `k_atl` = 0.13312, 0.13770, 0.14260, 0.14786, 0.15352. CTL is not adjusted.
- `engine.py:327-342`: stores `ctl`, `atl`, `history`; `tol = tolerance(age, physio)`;
  `a["fatigue"] = fatigue_index(...)`; rolls `injury_risk(...)` once per block. `stimulus / DOSE`
  feeds skill gains (`engine.py:363`). `mean_daily / tol` and `monotony` are also used by the engine.
- `engine.py:521-522`: race rounds add `RACE_TRIMP * (1 - exp(-1/ATL_DAYS))` to ATL and the 42-day
  equivalent to CTL, using the unadjusted 7 days.
- `engine.py:170`, `engine.py:219-220` and `run.py:47-48` show `tolerance`, `duration` and `trimp`
  (men and women) in observations and reports.

---

## 14. monitoring.py

**Nothing imports `monitoring.py`.** Checked with a search of every `.py` file: the only matches
for "monitoring" are in the README and the git commit message, and no file has `import monitoring`
or `from monitoring`. It only imports `clamp` from `training` (`monitoring.py:7`). The athlete dict
keys it reads that the engine does not create are `trust`, `reticence`, `niggle`, `ill`, `rest_hr`,
`max_hr`, `lever` and `press_ratio` (none appear in any other file), so `check_in`, `morning_hr`,
`zone_bpm` and `bench_numbers` raise `KeyError` on a current engine athlete.

Source, per its docstring (`monitoring.py:1-6`): **the wellness score and its two warning levels
(`wellness_score`, `wellness_status`) come from the author's Kayak Coaching Toolkit; everything else
is a game assumption.** (In `training.py`, the docstrings and comments also attribute the Z1-Z5 HRR
bands, `banister_classic_trimp`, the "this week vs the previous 3" ratio and the 1.25 / 1.5 risk
thresholds to the Toolkit.)

### Constants

| Name | Line | Value |
|---|---|---|
| `HR_BANDS` | 9 | Z1-Z5 as `%HRR` ranges `(.50,.60) ... (.90,1.00)`. Their mid-points equal `training.ZONES` 1-5, but the values are written twice, not shared. |
| `TESTS` | 10-14 | Descriptions of `tt200`, `tt1000`, `strength`. Not used. |
| `TEST_TRIMP` | 15 | `{"tt200": 12.0, "tt1000": 22.0, "strength": 20.0}`. Not used. |
| `TEST_HISTORY` | 16 | `4`. Not used. |

### Functions

`rng` is a `random.Random`; `a` is an athlete dict.

- `wellness_score(sleep, fatigue, soreness, stress, mood)` (`monitoring.py:19-22`):
  `round(((sleep-1) + (5-fatigue) + (5-soreness) + (5-stress) + (mood-1)) * 25 / 5)`. Items are meant to
  be 1-5, giving 0-100, but inputs are not checked (`(9,0,0,0,9) -> 155`). Python's `round` rounds
  halves to even. Examples: all best `100`, all worst `0`, all 3 `50`, `(4,2,3,2,4) -> 70`.
- `wellness_status(score)` (`monitoring.py:25-30`): `<= 40` "Coach check-in recommended",
  `<= 60` "Review before key intensity", else "OK".
- `_rating(value)` (`monitoring.py:33-34`): `int(clamp(round(value), 1, 5))`.
- `check_in(rng, a, exam_week)` (`monitoring.py:37-53`): weekly self-report.
  `hiding = max(0, (60 - trust)/60) * reticence`. True levels: fatigue `1.6 + fatigue/20`; soreness
  `1.5 + max(0, atl-60)/35 + 1.4 if niggle + 1.8 if injured`; stress `2.0 + 1.6 if exam_week +
  max(0, 55-morale)/18`; sleep `4.1 - fatigue/40 - 0.8 if exam_week`; mood `1.2 + morale/23 -
  fatigue/60`. Reported: each plus `gauss(0, 0.5)`, with fatigue `- hiding`, soreness
  `- 1.3*hiding`, mood `+ 0.5*hiding`, then `_rating`. Draw order: sleep, fatigue, soreness, stress,
  mood. Returns the 5 items plus `score` and `status`.
- `morning_hr(rng, a)` (`monitoring.py:56-58`): `round(rest_hr + max(0, fatigue-35)/9 + 5 if ill +
  gauss(0, 1.8))`.
- `zone_bpm(a)` (`monitoring.py:61-64`): `{"Z1": [lo, hi], ... "Z5"}` with
  `round(rest_hr + band * (max_hr - rest_hr))`. Rest 50, max 200 gives Z1 `[125, 140]` ... Z5
  `[185, 200]`. No Z6.
- `session_rpe(rng, mean_hrr, minutes, fatigue)` (`monitoring.py:67-69`):
  `round(clamp(10*mean_hrr - 3.6 + minutes/60 + fatigue/30 + gauss(0, 0.6), 1, 10), 1)`.
- `bench_numbers(rng, a)` (`monitoring.py:72-79`): `growth = clamp(0.8 + (age-16)*0.05, 0.8, 1.0)`;
  pull = `(35 + strength)` (men) or `(22 + 0.68*strength)` (women), times `growth * lever`; press =
  `pull * (0.97 men / 0.82 women) * press_ratio`. Each reported as `round(x * gauss(1, 0.025) / 2.5) * 2.5`
  (nearest 2.5 kg).
- `technique_view(rng, a, coaching_level)` (`monitoring.py:82-84`):
  `int(clamp(round(technique/10 + gauss(0, 1.2 - 0.18*coaching_level)), 1, 10))`. Noise sd 1.02 at
  level 1, 0.30 at level 5.

---

## 15. Quirks and known issues

All verified by running the code.

1. **Gender strings differ between the two TRIMP functions.** `banister_classic_trimp` picks the
   women's coefficients only for strings starting with `f`; passing `"W"` gives the men's result
   (60 min at 0.75: `"W"` 121.56, `"female"` 135.41). `trimp_rate`/`trimp` accept only exact `"W"`
   (`"w"` is male). Internally consistent today because the engine passes `"M"`/`"W"` to `trimp`.
2. **Same tolerance for both genders**, although women's TRIMP per session is 6-19 % higher by zone
   (13-17 % for the default workouts). See [review-findings.md](review-findings.md) item 4.
3. **Return from injury reads as a spike.** An injured block leaves history `[0, 0, 0]`; the next
   block's baseline becomes the 150 floor. The default plan (382.5 per week) then gives peak ratio
   2.55 and injury risk 0.102 at fragility 1.0, physio 1, age 20 (0.008 for the same plan from the
   normal starting history). Review item 3.
4. **Monotony is the same every week** of a block (one repeated week, scale-free measure), so the
   "mean of 4 weeks" adds nothing. Identical non-zero days give the maximum 6.0 because `sd == 0`.
5. **Zones and reps are truncated, not rounded** (`int()` after clamping): zone 3.9 -> 3, reps 2.7 -> 2.
6. **Missing zone defaults to 2** in every mode, and `work_min` defaults to 1 minute.
7. **Rest is only between reps.** `rest_min` on a 1-rep set is ignored in `duration` and `trimp`;
   rest between sets is not modelled.
8. **Over-long workouts are rejected outright**, not shortened, while every individual field is
   clamped. The 180-minute test uses only the first 8 valid sets.
9. **Gym zone only changes TRIMP.** Strength stimulus is `reps * work_min` regardless of zone, so a
   low-zone gym session gives the same strength for less load (review item 14). Gym and drills
   warm-ups count as Z1 TRIMP, but gym warm-ups give no stimulus.
10. **`simulate_block` assumes 4 load factors.** It loops over `plan["load"]` but always divides
    `mean_daily` by 28 and `monotony` by 4; with 2 factors, `mean_daily` and `monotony` are halved.
    `clean_plan` always returns 4, so this is safe only for cleaned plans.
11. **No KeyError protection in `simulate_block`.** A plan name missing from the library raises
    `KeyError`; the engine guarantees this does not happen.
12. **`clean_plan` problems are not de-duplicated** and `"Rest"` (capital R) is reported as unknown.
    Unknown names are removed before the 2-per-day cut, so they never take a session slot.
13. **No daily volume cap**: two 180-minute sessions on one day pass `clean_plan`.
14. **`tolerance` is not clamped** and goes below 68 for ages under 16.
15. **Race load bypasses the physio adjustment** (`engine.py:521` uses `ATL_DAYS`, not the physio
    value).
16. **monitoring.py is dead code**: not imported, reads 8 athlete keys the engine never creates,
    `TESTS`, `TEST_TRIMP` and `TEST_HISTORY` are unused, `wellness_score` does not validate its
    inputs, and `HR_BANDS` duplicates `training.ZONES` instead of sharing one source.
