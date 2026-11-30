# adaptation.py: dose-response adaptation of capacities

Phase 2, item C of [realism-plan.md](realism-plan.md). **Wired into `engine.py`** (`World._template`, `World._adapt`,
`World.race_caps`; see [engine.md](engine.md)). It replaces the old rule (`PHASE_GAIN` by calendar phase plus a flat `DETRAIN`). The body now follows
the training, not the calendar. Run `python3 adaptation.py` to print the calibration table, or
`python3 adaptation.py --fit` to refit every constant (about 6 s). Tests:
`python3 -m unittest -q test_adaptation` (25 tests, about 3 s).

## API (pure functions; all randomness comes from a `random.Random` you pass in)

| Function | What it does |
|---|---|
| `new_traits(rng, caps, age, sex, potential)` | Hidden `Traits` (owned by this module): responder factor `k`, detraining `tau`, adult `ceiling` and untrained `floor` for cp, wprime, fmax and eff. `caps` = starting capacities; every ceiling is at least 3% above them (adult-equivalent), otherwise elite ceiling x `potential_fraction(potential)` x (mass/elite mass)^(2/3) x jitter; floor at most 90% of the start |
| `traits_from_athlete(a)` | Rebuilds `Traits` from an `athletes.generate_physiology` dict (`a["k"]`, `a["adapt_traits"]` = [tau, ceiling, floor]) |
| `initial_capacities(traits, age, habitual=1.0)` | `physiology.Capacities` at equilibrium with a habitual dose (1.0 = reference week) |
| `dose_from_stimulus(stimulus)` / `dose_from_week(week)` | `simulate_week` stimulus -> dose per capacity, where 1.0 = the reference week |
| `freshness_from_load(ctl, atl, tol)` | Adaptation multiplier (0.4-1.0) from `training.fatigue_index` |
| `adapt_week(caps, traits, dose, freshness, age)` | One week. Returns new `Capacities` (mass unchanged) |
| `performance_multiplier(ctl, atl)` | Race-day power multiplier from the ATL/CTL balance |
| `race_day_capacities(caps, m)` | Scales cp, wprime and fmax by `m` |
| `reference_programme_week()` | `simulate_week` output for the Matzka reference week; `["stimulus"]` is the stimulus dict |
| `ceiling_at`, `floor_at`, `youth_factor`, `target_level` | Age-adjusted bounds and the equilibrium level |
| `*_protocol()`, `fit_constants()`, `calibration_table()`, `responder_spread()` | Calibration harness. Keep it so the fit can be rerun |

`athletes.generate_physiology` now calls `new_traits` after drawing the starting capacities (it
no longer draws its own `k`; its separate `recovery` ATL trait is unchanged). To wire it into the engine: each week, call `caps = adapt_week(caps, traits, dose_from_week(week),
freshness_from_load(ctl, atl, tol), age)`. On race day, use
`race_day_capacities(caps, performance_multiplier(ctl, atl))` in `physiology.race_time`.

## Model

For each capacity `c`, with dose `d` in reference weeks:

```
target T(d) = floor + (ceiling - floor) * (1 - exp(-k_i * d / D0_c))
if T > x:  x += min(1, k_i * RATE_c * youth(age) * freshness) * (T - x)     gain
else:      x -= (1 - exp(-1 / tau_i)) * (x - T)                              fade
x is clamped to [floor(age), ceiling(age)]
```

**Change from the spec, and why.** The spec has gain = k(1 - e^-dose)(ceiling - x)/ceiling, and fade
= x(1 - e^-1/tau) below a fixed maintenance dose. Under that rule, any dose above maintenance drives
every athlete to the ceiling eventually. So 2 and 3 gym sessions a week would end at the same
strength, and a maintenance programme could not roughly hold strength while a heavier block still
added +7.6% (Kristiansen 2023). In this version, maintenance depends on the athlete's level: it is
the dose whose target equals the current value. An athlete near the ceiling needs more work to hold
it. A partial dose gives a partial fade, towards a higher target. Full rest decays towards the
untrained floor, not towards zero. The diminishing return is still the `1 - exp(-dose)` term. Fading
uses `tau` and gaining uses `RATE`, so fitness is lost faster than it is built.

The responder factor `k` scales both the rate and the effective dose. On rate alone, the gain closes
on the target and the spread disappears, so even sigma = 1.2 gave a gain CV of only 0.33.

**Race-day fitness-fatigue offset.** `frac = clip((ATL/CTL - 0.6) / 0.4, 0, 2)` and
`multiplier = 1 - MASK * frac`. Steady training (ATL = CTL) masks 8.5% of power. A taper that brings
ATL/CTL down to 0.6 unmasks all of it. Unloading further adds no extra speed but lets capacities fade,
so 2 weeks of full rest (+1.4%) does worse than the taper (+2.5%). This matches Bosquet's finding that
cutting volume by more than about 60% is not better.

## Dose mapping (game assumption)

Stimulus minutes from `training.stimulus` are divided by `training.DOSE`, mixed as below, and then
divided by the same value for the reference week.

| Capacity | Raw dose | Notes |
|---|---|---|
| cp | endurance + 0.25 x sprint | aerobic minutes plus some Z5/Z6 |
| wprime | sprint + 0.15 x endurance | Z5/Z6 work (training.py: Z5 0.5, Z6 1.6 per min) |
| fmax | strength | gym minutes x `GYM_ZONE` plus Z6 x 0.5 (as in training.py) |
| eff | technique | drills, easy and Z6 paddling |

Doses of the protocol weeks: reduced training (García-Pallarés) cp 0.18, wprime 0.04, fmax 0.31.
Kristiansen TRAIN fmax 1.32, MAIN 0.71. HERITAGE-like week cp 0.27.

## Constants

| Constant | Value | Label |
|---|---|---|
| tau cp | 25.6 wk | fitted to 5-week rest -7.9% (power at VO2max, García-Pallarés 2009) |
| D0 cp | 0.257 | fitted to the reduced/rest loss ratio 3.9 / 7.9 (same paper) |
| D0 fmax | 0.586 | fitted to the same ratio for fmax. **Game assumption** that strength halves like aerobic power |
| RATE fmax | 0.229 /wk | fitted to Kristiansen TRAIN +7.6% 1RM |
| RATE cp | 0.0711 /wk | fitted to the Matzka season -4% (median responder) |
| MASK | 0.0854 | fitted to a +2.5% taper (Mujika & Padilla 2003 size, Bosquet 2007 design) |
| RESPONDER_SIGMA | 0.4635 | fitted so the HERITAGE-like cp-gain CV = 0.526 (published: 202 / 384 mL, Bouchard & Rankinen 2001) |
| tau wprime = tau cp; tau fmax = 1.5 x tau cp; tau eff = 3 x tau cp | | game assumption |
| D0, RATE of wprime and eff = those of cp | | game assumption (no separate data) |
| responder correlation 0.5, k clipped 0.05-4, tau spread 0.2, ceiling spread 0.05, headroom min 3%, floor <= 90% of start | | game assumption |
| floor = 0.55 / 0.55 / 0.50 x ceiling (cp, W', fmax); eff 0.85-1.0 | | game assumption |
| youth factor: +6%/yr below 21, -4%/yr above, range 0.5-1.4 | | game assumption |
| maturation (ceiling missing per year below 21): cp 2%, W' 3%, fmax 4%, eff 0 | | game assumption |
| ageing (ceiling loss per year above 30): W' 0.98%, fmax 0.70%, cp 0.42% | | game assumption; keeps the old `_age` order 1.4 : 1.0 : 0.6 |
| ATL/CTL unmask point 0.6, mask cap 2x, CTL floor 10 | | game assumption |
| freshness = clip(1.15 - fatigue/120, 0.4, 1.0) | | game assumption (engine slope) |

The ceilings are set so that the equilibrium under the reference week is exactly
`physiology.ELITE` (men's cp ceiling 303.9 W, fmax 983.7 W). `potential_fraction`: potential 90 is
about elite, and 100 is 5% better.

## Reference programme (Matzka 2022)

7 water sessions (5 easy, 1 threshold 4 x 12 min Z4, 1 VO2 session 6 x 3 min Z5 + 8 x 30 s Z6),
2 general-endurance sessions of 63 min (modelled as Z1 water, because training.py has no
cross-training mode) and 3 gym sessions of 63 min (Z3). That gives 11.9 h a week (Matzka: 12.3 ± 1.8
h, including 0.6 h of "other"), an 86.6 / 9.2 / 4.2 heart-rate split (85/10/5), 1055 TRIMP a week and
151 a day. Zone mapping: toolkit zones 1-3 = Z1, zone 4 = Z2, zones 5-6 = Z3.

## Calibration (simulated with the stored constants)

| Target | Source | Target | Simulated | Pass band | |
|---|---|---|---|---|---|
| 5 wk rest, cp | García-Pallarés 2009 (power at VO2max) | -7.9% | -7.90% | -9.9 to -5.9 | pass |
| 5 wk reduced (~20%), cp | same | -3.9% | -3.90% | -5.9 to -1.9 | pass |
| 5 wk rest / reduced, fmax | assumption (no target) | - | -5.5 / -2.7% | - | |
| 6 wk strength block, 1RM | Kristiansen 2023 TRAIN | +7.6% | +7.60% | +5 to +10 | pass |
| same, 200 m | Kristiansen 2023 | -1.1% | -1.42% | - | |
| 200 m change per 1.4% strength | Pickett 2018 | 0.30% | 0.26% | 0.15-0.45 | pass |
| maintenance (2 gym/wk), 1RM | Kristiansen 2023 MAIN | +1.4% (ns) | +0.50% | roughly holds | pass |
| 2 wk taper (x0.6, x0.4) | Bosquet 2007 / Mujika & Padilla 2003 | +2.5% | +2.50% | +1 to +4 | pass |
| 2 wk full rest instead | - | - | +1.44% | below the taper | pass |
| season 1500 m TT, men / women | Matzka 2022 (paired about -4%) | -4% | -4.00 / -4.14% | -2 to -7 | pass |
| HERITAGE-like cp gain CV, 200 seeds | Bouchard & Rankinen 2001 | 0.53 | 0.526 | 0.40-0.60 | pass |
| season 1500 m CV, 200 seeds | - | - | 0.118 (mean -3.90%, range -4.77 to -2.53%) | 0.05-0.6 | reported |

The season spread is smaller than HERITAGE's because paddlers come back to a target they had already
reached (and the high dose saturates `1 - exp(-k d / D0)`). Sedentary adults have a lot of room to
improve, so their gains spread more.

## Protocols (game assumptions where not stated in the source)

- **Detraining:** a median responder with the elite men's ceiling, aged 25.2, at equilibrium with the
  reference week (world-class paddlers train more; assumed equal because the dose saturates). Then 5
  weeks of `rest`, or `reduced`: 2 x 40 min Z2 plus 1 gym session, as described in García-Pallarés
  2009. **cp is mapped to power at VO2max** (-7.9 / -3.9%, same unit as cp), not to VO2max (-11.3 /
  -5.6%), because the model has no VO2 state. With no strength target, fmax's tau is assumed.
- **Strength:** aged 18.6 (Kristiansen's men), at equilibrium with the reference paddling plus 2 gym
  sessions (MAIN), then 6 weeks of 3 heavy sessions (Z4, 8 x 6 min). Paddling capacities are at
  equilibrium, so the 200 m change comes almost entirely from fmax. That is why the elasticity is
  clean.
- **Taper:** 25-year-old at steady reference training, then load x0.6 and x0.4 with the same sessions
  (intensity and frequency kept, mean -50%). Performance = K1 1000 m time with race-day capacities.
- **Season:** junior at equilibrium with 60% of the reference load, 3 weeks of rest, then 36 weeks
  (Matzka: 34-37) of the reference week, starting at age 16.9. 1500 m = `physiology.race_time` K1 over
  1500 m. Season gains: cp +9.3%, W' +10.2%, fmax +18.2% (maturation and a lighter previous year),
  eff +1.4%. Only rate x headroom is identified by the data. The previous load (0.6) and the 3-week
  break set the headroom.
- **HERITAGE-like:** sedentary 35-year-old at the floor, 3 x 50 min Z2 a week for 20 weeks, 200
  seeded athletes with potential 85.

## Evidence notes (from docs/research/evidence.md and sources read here)

- Matzka 2022: the season target is -4% (paired changes, p = 0.35; the 1500 m is the last stage of a
  step test). -6% is the unpaired group-mean change, with n falling from 11 to 8.
- Kristiansen 2023: +7.6% / -1.1% are within-group changes (n = 14). MAIN got +1.4% / -0.2%, with no
  significant difference between groups.
- Bosquet 2007 gives effect sizes, not percentages. The ~3% (0.5-6%) comes from Mujika & Padilla 2003.
- García-Pallarés 2009: the results section gives -11.3 / -5.6% for VO2max. The abstract says -10.1 /
  -4.8%.
- HERITAGE: Bouchard & Rankinen 2001 (read via the gwern.net PDF) gives "The average increase reached
  384 mL O2 with an SD of 202 mL O2" (n = 720), with a range of about 0 to 1000 mL. Bouchard et al.
  1999 (abstract): mean about 400 mL/min, 47% heritability. A direct lognormal conversion of CV 0.53
  gives sigma 0.49. This model needs 0.46, because `k` also enters the target. HERITAGE's spread
  includes test error, so it is an upper bound for true individual differences.

## Limitations

- Every rate, floor and age rule except those fitted above is a game assumption. The studies are
  small (n = 7-14 per group) and are group means.
- The model has no VO2 state, so the -11.3% VO2max loss is not reproduced. Threshold power (-11% in
  both García-Pallarés groups) is not modelled.
- fmax detraining and the wprime and eff dynamics have no kayak data. Body mass does not adapt.
- The HERITAGE-like mean cp gain from the floor (28%) was not checked against a published relative
  VO2max gain.
- The strength block's TRAIN dose is only 1.32 reference weeks, because the reference week already has
  3 gym sessions. The +7.6% comes mainly from the athletes starting at the 2-session equilibrium.

## Integration with athletes.py

`athletes.generate_physiology` draws the starting capacities from the lab data and then calls
`adaptation.new_traits(rng, start, age, sex, potential)` in the place of its old `k` draw (lognormal SD
0.35). It returns `k` (dict) and `adapt_traits` = [tau, ceiling, floor]. Both are listed in
`athletes.HIDDEN_KEYS`. `adapt_traits` is a list, not a dict of dicts, because the leak test in
test_measure.py flattens only one level of dicts. The sentinel leak test does not override these real
draws, so a floor value such as 119.7 happened to match an unrelated "120" in a view. With the HERITAGE
spread, the test_measure sRPE-vs-performance correlation (measured) is 0.59 / 0.49 / 0.48, mean 0.52,
inside the 0.5-0.8 band but near its lower edge. That test still uses its own toy adaptation.
