# health.py and life.py (realism items D and E)

Two modules for Phase 4 of [realism-plan.md](realism-plan.md). Both are now wired into the engine
(`World._training` and `World._health_news`; see [engine.md](engine.md)). They import `training.py` read-only, use only the standard library, and every function is
pure and deterministic given the `random.Random` passed in. Tests: `test_health.py` (about 60 s, most
of it calibration) and `test_life.py`.

Labels used below and in the code: **published** (a paper), **official** (a government or exam-board
page), **game assumption** (made up for the game, to be revisited with real data). Sources are in
[research/evidence.md](research/evidence.md) items 2, 7, 10 and 16.

---

## 1. health.py

### Hazard model

Each week, after it has been trained (`training.simulate_week` result `week`):

```
M  = (1 + 3 spike) (1 + 4 overload) (1 + extra)        load terms of training.injury_risk (game assumption)
I  = fragility x (1.12 - 0.12 physio)                  as training.injury_risk (game assumption)
N  = 1 no niggle | NIGGLE_GAIN niggle, reduced load | 3 x NIGGLE_GAIN niggle, full load
injury  lambda = rate_g / 1000 x hours x M x I x N / INJURY_NORMALISER[g]
niggle  lambda = NIGGLE_PER_1000H / 1000 x hours x M x I / NIGGLE_NORMALISER[g]
p = 1 - exp(-lambda), capped at 0.5
```

`rate_g` is 0.74 (men) and 1.02 (women) injuries per 1000 training hours (**published**: Gao et al.
2025). `training.injury_risk` multiplies this base by M, I and the niggle factor without renormalising,
so the squad's rate drifts above the paper (the coordinator measured 1.28 per 1000 h for the rule bots
at about 6.8 h/week). Here the base is divided by the normaliser, which is **E[M x I x N]**,
hours-weighted, over the reference programme. That makes a reference squad reproduce the published
rate. The normalisers come from `calibrate()`, which simulates the full model and iterates to a fixed
point. They are stored as constants, and `test_health` re-derives them.

The normaliser is anchored at the reference programme (about 12 h/week, juniors, so the game's
tolerance model reads it as overload). A lighter programme therefore has a lower multiplier and a
rate **below** Gao, and a heavier one sits above it. That is intended: load is what the coach
controls. Gao's athletes trained far more than 12 h/week (see "Limits").

| Constant | Value | Label |
|---|---|---|
| `RATE_PER_1000H` | M 0.74, W 1.02 (all 0.90) | published: Gao et al. 2025, Front Public Health 13:1608987 |
| `INJURED_SHARE_KAYAK` | 0.539 | published: Gao et al. 2025 (48/89 kayakers; 53.6 % is kayak and canoe together) |
| `INJURY_NORMALISER` | M 4.83, W 4.67 | game assumption, fitted by `calibrate()` |
| `NIGGLE_NORMALISER` | M 1.904, W 1.889 | game assumption, fitted |
| `NIGGLE_GAIN` | 2.025 | game assumption, fitted so that 60 % of the injury hazard falls in niggle weeks |
| `NIGGLE_PER_1000H` | 12 | game assumption |
| `NIGGLE_FULL` | 3.0 | game assumption (the existing ×3 in `training.injury_risk`) |
| `NIGGLE_SHARE` | 0.60 | game assumption: share of injuries preceded by a niggle |
| `FULL_LOAD` | 0.90 of planned volume | game assumption |
| `NIGGLE_RESOLVE` | rest 0.8, reduced 0.6, full 0.2 per week | game assumption |
| Site shares | `training.INJURY_SITES` | published: Gao et al. 2025 (remainder is "other") |
| Time lost | `training.INJURY_WEEKS` via `injury_length` | game assumption (Gao reports none) |

### Niggles

A niggle is a hidden state with its own weekly onset hazard, driven by the same load factors. Its site
is drawn from the published site mix. While it lasts:

- the injury hazard is multiplied by `NIGGLE_GAIN`, and by a further **×3** if the athlete keeps
  training at full load (at least 90 % of planned volume);
- an injury that happens is at the niggle's site (`after_niggle: True`);
- it clears with chance 0.8 in a rest week, 0.6 at reduced load and 0.2 at full load;
- the coach sees it through wellness: `coach_signals(state)["niggle"]` feeds `a["niggle"]`, and
  `monitoring.check_in` already adds +1.4 soreness for a niggle.

Assumed share of injuries preceded by a niggle: **60 %** (fitted on hazard). The simulated share is
55 % (table below). About 27 % of reference athlete-weeks carry a niggle.

### Site restrictions (game assumptions)

`allowed_modes(injury)` returns the modes the engine may run. `restriction()` adds a zone cap per
mode and the gym scope. `session_allowed(workout, injury)` and `restricted_done(plan, library,
injury, done)` turn this into a `done` matrix. An unknown site is treated as "other".

| Site | Modes allowed | Zone cap | Gym | Reason |
|---|---|---|---|---|
| shoulder | gym | gym ≤ 2 | lower body and core only | no paddling, no upper-body gym |
| lower back | water, drills | ≤ 3 | none | no loaded gym, paddling up to tempo |
| wrist | drills | ≤ 2 | none | light technique drills only |
| knee | water, drills, gym | ≤ 3 | upper body only | leg drive limited |
| elbow | drills | ≤ 2 | none | like the wrist |
| neck | water, drills | ≤ 2 | none | easy paddling only |
| ribs | gym | ≤ 2 | lower body only | paddling loads the ribs |
| upper back | water, drills | ≤ 2 | none | easy paddling, no loaded gym |
| other | water, drills | ≤ 2 | none | easy paddling only |

The engine cannot yet tell upper-body from lower-body gym work. The `gym` field is information for the
rules text and for a later strength model.

### Return to training (review-findings item 3)

`return_plan(injury)` gives the weekly volume factors after an injury ends, before 100 %: a 1-week
injury gives `[0.75]`; 2-4 weeks give `[0.5, 0.75]`; 6-8 weeks give `[0.5, 0.5, 0.75, 0.75]`. After an
illness the ramp is `[0.75]`. All of these are game assumptions.

`modified_until` is the end of the ramp. During the ramp and for `RETURN_GUARD` = 3 full weeks after
it, the spike term uses `effective_ratio` = this week's TRIMP ÷ (the athlete's pre-absence usual week ×
the planned factor), not the rolling 3-week average with its 150 floor. A coach who follows the ramp
gets no spike. A coach who goes straight back to 100 % reads as a 2× spike. Without this rule, any
return after zero weeks reads as a spike of more than 2× (test `test_return_ramp_removes_floor_spike`).

### Illness

`p = 0.004 × (1 + strain / STRAIN_REF) × (1 + winter) × (1 + exam)`, capped at 0.5. Illness lasts 1
week, or 2 weeks with chance 0.2.

- strain = weekly load × monotony, with monotony = mean daily load ÷ SD (**published**: Foster 1998,
  Med Sci Sports Exerc 30(7):1164-8, formulas confirmed). Foster's load is session RPE × minutes; here
  it is TRIMP (game assumption). Foster gives **no numeric illness threshold**, so every rate here is a
  game assumption.
- `STRAIN_REF` = mean weekly strain of the reference programme with every session done (M 2449,
  W 2806).
- `winter` comes from `life.winter_factor` (1 for Dec-Feb, 0.5 for Nov and Mar; game assumption).
  `exam` is `week in life["exam_weeks"]`.

### Reference programme (game assumption, shaped on Matzka et al. 2022)

`REFERENCE_LIBRARY` and `REFERENCE_PLANS` define the programme. There are four phases by month (early
Oct-Jan, late Feb-May, competition Jun-Aug, transition Sep). The plan averages 11.9 h/week, with 6, 7
and 9 water sessions plus one drills session per week in the early, late and competition phases, and
about 3 gym sessions. For comparison, Matzka 2022 reports 12.3 ± 1.8 h/week and 5.6, 6.9 and 8.7
water sessions per phase. The squad is ages 16-19, fragility uniform 0.6-1.5 as in the engine, and
physio 1. The reference coach cuts load to 60 % in half of the niggle weeks, runs allowed sessions at
50 % while injured, and follows the return ramp.

### Calibration results

`calibration_report()`: 1000 athlete-seasons per sex, seed 7, the full weekly model (hazards, niggles,
injuries, restrictions, ramps, illness). Exploit rows: 500 per sex.

| Check | Target | Simulated | Result |
|---|---|---|---|
| Rate per 1000 h, all | 0.90 ± 20 % | 0.858 | pass |
| Rate, men | 0.74 ± 20 % | 0.747 | pass |
| Rate, women | 1.02 ± 20 % | 0.970 | pass |
| % injured per year | 53.9 % ± 20 % (Gao, kayak) | 38.3 % | **fails the raw target**; see below |
| % injured, exposure-consistent | 1 - e^(-0.90 × 0.558 kh) = 39.5 % ± 20 % | 38.3 % | pass |
| Sites, men (lower back / shoulder / knee / wrist / other) | 27.1 / 20.8 / 14.6 / 8.0 / 29.5 | 27.2 / 22.0 / 13.4 / 5.5 / 32.0 | pass (±5 points) |
| Sites, women (lower back / shoulder / wrist / knee / other) | 18.9 / 15.6 / 12.2 / 7.0 / 46.3 | 18.0 / 16.3 / 11.7 / 8.2 / 45.8 | pass |
| Injuries after a niggle | 60 % (assumed) | 55 % | pass (±10 points) |
| Hours done per week | about 12 planned | 10.7 done (11.9 planned) | — |
| Illnesses per season | — | 0.49 | — |
| Exploit: maximum load every day (21.7 h/week planned, niggles and ramp ignored) | far more injuries | 5.9 per 1000 h; 5.0 injuries per athlete-season (10× reference); 99.7 % injured | pass |
| Exploit: always rest | none | 0 injuries | pass |
| Ignoring the return ramp | more injuries | 0.93 per 1000 h (+8 %) | — |

**The 53.9 % figure.** It is verified (Gao: 48 of 89 kayakers; the 53.6 % often quoted is kayak and
canoe together). But Gao's kayakers trained about 27.6 h/week (men) and 38.5 h/week (women), roughly
1400-2000 h a year (Gao Table 1, read from the PMC full text for this work). At the reference squad's
roughly 560 h a year, the published per-hour rate implies only about 40 % injured. The per-hour rate
and the per-year share cannot both be matched at 12 h/week. The test therefore checks the share
against the exposure-consistent value and records that 53.9 % is not reached. Gao's own numbers
(1.5 injuries per athlete-year expected, but 46 % never injured) also suggest strong clustering of
injuries in some athletes. The model's fragility spread reproduces only part of that.

### API

```python
new_state(gender, fragility) -> state       # hidden; copy_state, available(state), coach_signals(state)
weekly_injury_hazard(week, state, tol, physio=1, volume_factor=1.0, normaliser=None) -> p
weekly_niggle_hazard(week, state, tol, physio=1, normaliser=None) -> p
niggle_resolve_chance(volume_factor) -> p
load_multiplier(week, tol, ratio=None); individual_factor(fragility, physio); effective_ratio(week, state)
allowed_modes(injury) -> frozenset; restriction(injury); session_allowed(workout, injury)
restricted_done(plan, library, injury, done=None) -> 7x2 matrix
return_plan(injury) -> [factors]; volume_factor_planned(state)
strain(week); illness_chance(week, gender, winter=0, exam=False); illness_length(rng)
health_week(rng, state, week, tol, physio=1, volume_factor=1.0, winter=0, exam=False) -> (state, events)
simulate_season(...), squad_seasons(...), summarise(...), calibrate(...), calibration_report(...)
```

Engine wiring (for the next phase): build `done` from life (below), AND it with `restricted_done`
while injured, scale `plan["load"]` by `volume_factor_planned(state)`, pass volume_factor = minutes
done ÷ minutes planned, then call `health_week` and copy `coach_signals` into the athlete. Under these
rules an injured athlete does restricted training instead of nothing.

### Time lost: decide which to keep

`training.INJURY_WEEKS` (kept here, game assumption) averages **about 2.9 weeks** per injury. The old
monthly game averaged **about 10.8 weeks**, nearly 4 times as long. No source gives time lost for
sprint-kayak injuries (Gao: not reported). The user should choose. The return ramp adds 1-4 reduced
weeks on top of either.

## 2. life.py

`life = {"role": "school"|"uni"|"work", "slots": 7 × [am, pm] booleans, "exam_weeks": set of week
numbers}`, made by `make_life(rng, age, start=None, region="ewni")`.

- **Calendar.** `season_start(year)` is the Monday of the week that holds 1 October (week 1). The
  default season year is 2026 (the 2026-27 season). The functions are `week_monday`, `week_of` and
  `week_month` (by the week's Thursday, like `engine.build_calendar`). `start` can be a date or a year.
- **Roles** (game assumption). 16-17: school. 18: half school, half as 19-22. 19-22: 75 % university,
  the rest work. 23 and over: work.
- **Timetable** (game assumption). School and work close every weekday morning. University closes each
  weekday morning with p = 0.6. Weekday evenings close with p = 0.10 (school, work) or 0.15 (uni). A
  weekend job closes one weekend slot with p = 0.30 (school), 0.40 (uni) or 0.25 (work).
- **Exams.** School exams follow the season year (summer of the year after the season starts):
  - **official**: Ofqual 2026: 7 May-23 June 2026, contingency day 24 June.
  - **official**: JCQ Key Dates June 2027: 10 May-22 June 2027, contingency day 23 June.
  - **official**: Scotland (`region="scotland"`): SQA 22 April-2 June 2026; Qualifications Scotland
    26 April-3 June 2027.
  - Other years reuse the 2027 dates (game assumption).
  - Every week that overlaps the window, contingency day included, is an exam week for every school
    athlete (game assumption).
  - University: a 2-week January block and a 3-week May-June block, each starting at a random week
    (game assumption).
- **Compliance** (game assumption). p(done) = 0.90 + 0.06 (trust − 60)/40 − 0.20 max(0, fatigue −
  40)/60, × 0.8 in an exam week, clamped to 0.02-0.99. That gives a baseline of about 90 %.
  `done_matrix(rng, life, week, plan_week, trust, fatigue)` returns the 7 × 2 boolean matrix that
  `training.simulate_week` takes as `done`:
  - Session i is planned for slot i (a single session is planned for the morning).
  - A session in a closed slot moves to the other slot that day if that slot is open and has no
    session of its own; otherwise it is missed.
  - Entries with no planned session are False.
  - One `rng.random()` is drawn per planned session.
- **Visibility.** The life is not hidden: `coach_view(life)` gives the role, slots and sorted exam
  weeks, since a real coach knows the timetable. Trust is hidden and only ever passed in.

## Limits

- Gao et al. 2025 studied Chinese elite adolescents (about 16 y) by retrospective self-report over 12
  months. They trained about 28-39 h/week, much more than British club paddlers, and no time lost or
  severity was recorded. Gao has a "wrist" category but no forearm category. The per-hour rate is
  applied to a 12 h/week programme, which is an extrapolation.
- No kayak study links TRIMP, monotony or load spikes to injury or illness. All multipliers, niggle
  rates and illness rates are game assumptions.
- Senior squads may have more shoulder injuries (Toohey 2019, evidence.md item 7). This is not
  applied.
