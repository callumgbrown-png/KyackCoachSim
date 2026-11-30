# Measurement layer: athletes.py and monitoring.py

Plan item A (Phase 3 of [realism-plan.md](realism-plan.md)): what the coach sees. **Wired into
`engine.py`**: `World._template`, `World._measure` and `World._view_athlete` (see [engine.md](engine.md)). Tests: `python3 -m unittest -q test_measure`; numbers:
`python3 test_measure.py --report`.

## athletes.py

`generate_physiology(rng, sex, age, potential) -> dict`. The engine should key the rng as
`rng("physio", cid, aid)` and merge the dict into the athlete. `capacities(a)` returns a
`physiology.Capacities`. Parameters are loaded from `data/athlete_norms.json` (`NORMS_SOURCE`
says which was used); `PLACEHOLDER_NORMS` fills only missing keys.

| Key | How it is drawn | Label |
|---|---|---|
| height_cm | men N(1.81, 0.06) m; women x0.934; juniors x stature fraction from a hidden PHV age | from user's lab dataset (n=28 kayak men; F/M from 380 M / 116 F other sports); growth curve: game assumption |
| sitting_height_cm | height x N(0.520 M / 0.528 W, 0.012) | game assumption |
| mass_kg | 75.7 + 54.1 (h - 1.81) + N(0, 7.3), clip 60-91; women x0.84; under-19 x0.925 at 17.5, ramp to 1 at 21; growing athletes x (h / adult h)^2 | from user's lab dataset (n=28; F/M pooled; under-19 n=7, weak) |
| max_hr | 209 - 0.65 age + N(0, 8.5); women x1.00 | from user's lab dataset (kayak n=28, slope from 401 men) |
| rest_hr | N(55, 6) men, N(58, 6) women, clip 40-75 | game assumption: the data has no morning resting HR (its 0 W baseline is pre-test) |
| hr_offset / hr_offset_thr | %HRR offset in aerobic (SD 0.09) and threshold zones (SD 0.03), correlation 0.35; aerobic offset correlates 0.51 with the cp draw | from user's lab dataset (28 athletes, 56 tests; between-athlete SD at 2 mmol and LT); cp as VO2max stand-in: game assumption |
| cp, wprime, fmax | elite profile (physiology.ELITE) x club fraction x (mass / elite mass)^(2/3) x age factor x lognormal shape (SD 5 / 10 / 8%) | club fraction 0.825 at potential 60, +0.0055 per point: game assumption tuned to Wang & Zhao 2023 club/international ratio 1.096 (ergometer times); under-19 LT power x0.89, peak x0.865 at 17.5: from user's lab dataset (n=7); rest: game assumption |
| eff | 0.905 + 0.0012 (potential - 60) - 0.004 per year under 21 + N(0, 0.012), clip 0.85-0.975 | game assumption |
| trust | N(55, 12), 15-90 | game assumption. Low trust makes reticent athletes hide problems; Phase 4 compliance |
| reticence | Beta(2, 3) | game assumption. Strength of under-reporting in check_in when trust < 60 |
| rpe_bias | N(0, 0.5) RPE points | game assumption. Personal use of the RPE scale |
| press_ratio | N(1, 0.06) | game assumption. Bench press / pull balance in gym tests |
| lever | N(1, 0.05) | game assumption. Leverage: gym kg are not a direct read of fmax |
| k | lognormal SD 0.35 per capacity | game assumption. Responsiveness (responders / non-responders) |
| recovery | N(1, 0.1), 0.7-1.3 | game assumption. ATL time constant x 1/recovery |
| phv_age | N(13.8 / 11.8, 0.9) | game assumption (typical values, not verified) |

Check: a senior club man or woman of potential 60 has a median K1 1000 time 1.094-1.100 x the
elite time; potential 95 is about 1.00 x.

**Not adopted from the data:** the women's capacities still use physiology.ELITE["W"] (fitted to
the women's race times) rather than the lab's F/M LT power ratio 0.70. The elite profiles give
W/M cp 0.59, W′ 0.74, fmax 0.49. Forcing cp to 0.70 would make women's K1 times about 5% faster
relative to men than the race results allow (W/M 1.12-1.145). This needs resolving in item B.

## monitoring.py

All functions are pure; randomness comes only from the rng passed in.

| Function | What the coach gets |
|---|---|
| `session_log(rng, a, week_result, library=None, load=1.0)` | Per planned session: day, name, done, plan_min, min, rpe, srpe (= rpe x min), hr (bpm), trimp. Measured %HRR = zone midpoint mean + `zone_offset` (aerobic offset up to 0.70 HRR, threshold offset from 0.85, linear between) + N(0, 0.03). TRIMP = true TRIMP x rate(measured HRR) / rate(true HRR). |
| `check_in(rng, a, exam_week)`, `wellness_score`, `wellness_status` | Toolkit formula and thresholds, unchanged. Reticent, low-trust athletes report better scores. |
| `morning_hr(rng, a)` | rest_hr + fatigue/illness drift + N(0, 1.8). Game assumption. |
| `technique_view(rng, a, level)` | Coach rating 1-10 from the old 0-100 technique skill, or from eff mapped 0.80-1.0 to 0-100. |
| `measured_load(rows, ctl, atl, extra=None)` | CTL / ATL on MEASURED TRIMP, same 42 / 7-day averages as training.py. |
| `run_test(rng, a, kind)` | 'tt200' / 'tt1000': physiology.race_time x (1 + 0.0003 per fatigue point above 30) x N(1, CV); tt1000 adds an HR peak. 'strength': bench pull = 0.125 kg/W x fmax x lever, press = pull x 1.037 (men) or 0.90 (women) x press_ratio, N(1, 2.5%), nearest 2.5 kg. Each costs `TEST_TRIMP` (12 / 22 / 20) and 1 session slot. None if injured. |
| `maturity_offset(a)` | Mirwald 2002, under-18s only. |
| `weekly_observation(rng, a, week_no, week_result, prev, ...)` | One history record of measurements only (log, wellness, morning HR, tests, technique, measured CTL / ATL, maturity offset). |
| `observation_view(athlete, history, weeks=4)`, `render_view`, `squad_prompt` | The coach block (below). |

Constants: test noise CV tt1000 1.5%, tt200 1.1% (published: Bonetti & Hopkins 2010, IJSPP
5(2):210-223, abstract: smallest worthwhile change 0.3-0.6% = 0.3 x race-to-race CV, so CV 1-2%;
200 m about 0.75 x as variable). Within-athlete HR scatter 0.03 HRR (from user's lab dataset,
test-to-test SD at 4 mmol). Bench press/pull 87.3/84.2 kg (published: Kristiansen et al. 2023,
abstract). The lab's test-retest CVs (VO2max 2.4%, LT power 4.3%, HRmax 1.3%, mass 1.4%; from
user's lab dataset, 7 pairs from 2 athletes, very weak) are kept for future lab-style tests; no
lab test is offered yet.

Maturity offset (published: Mirwald RL, Baxter-Jones ADG, Bailey DA, Beunen GP 2002, *Med Sci
Sports Exerc* 34(4):689-694; coefficients as reprinted by Kozieł & Malina 2018, *Sports Med*
48:221-236, and identical in two more reprints; [research/evidence.md](research/evidence.md) item 12).
Leg = stature - sitting height (cm), ratio = mass / stature x 100:

    boys:  -9.236 + 0.0002708 leg*sit - 0.001663 age*leg + 0.007216 age*sit + 0.02292 ratio
    girls: -9.376 + 0.0001882 leg*sit + 0.0022 age*leg + 0.005841 age*sit - 0.002658 age*mass + 0.07693 ratio

## The coach's view

`squad_prompt` writes one legend, then per athlete a header (`A2 W14 L122/127 mo+2.1`), the last 4
weeks as rows and one `old` line for earlier weeks:

    9,6,428,1698,943,65,41,tt1000 279.6@201
    12,6,428,1661,953,80,43,tt200 48.2;p27.5/27.5;t6
    old 1-8 T934 S1890 W71m60 p27.5/25w4 tt1000 270.1w1 tt200 48.2w8 t3w6

Rows: week, sessions done (/planned if any were missed), minutes, sRPE load, measured TRIMP,
wellness, morning HR, tests and ratings. No skills, capacities, fatigue, potential, fragility, k
or traits. Names are left out (the roster elsewhere maps id to name).

**Size for 20 athletes:** 4,930 characters after 12 weeks and 4,989 after 30 weeks (tests every
2 of 4 weeks, technique rated every 6), including the 470-character legend; 2,505 after 3 weeks.
The test enforces at most 5,000 (and at least 3,000 once 4 weeks exist). Heavier testing or names
would go over.

## Leak test design (test_measure.TestLeak)

1. **Keys:** recursively walk the view (dict) and its rendered text; no word may equal a hidden
   key (`monitoring.HIDDEN_KEYS`: every athletes.py key except height, plus potential, fragility,
   fatigue, morale, ctl, atl, the old skills, niggle, ill, hrr). History records get the same
   check, allowing only the measurement names "fatigue" (wellness item) and "strength" (test kind).
2. **Values:** a squad whose hidden values are distinctive sentinels (3+ decimals, outside the
   ranges of 1-decimal measurements) runs the full pipeline. Every hidden value is rendered at
   0-3 decimals (and as a percent for fraction keys); no rendering may appear as a number in
   the view. Renderings with fewer than 3 significant digits are skipped (they collide with heart
   rates and scores by chance), and whole-bpm / whole-kg values of rest_hr, max_hr and mass are
   allowed because a real coach reads them with error.
3. **Invariance:** after the history is recorded, every hidden field of the athlete is scrambled;
   `observation_view` must return exactly the same view, so it cannot read hidden fields.

A mutation check (injecting cp, trust, eff or fatigue into the view) makes these tests fail.

## sRPE validity

Published: Borges TO, Bullock N, Duff C, Coutts AJ (2014), *J Strength Cond Res* 28(2):474-482
(abstract only): 10 junior sprint kayakers, 7 weeks; session-RPE load vs on-water performance
(200 m and 1000 m time trials) r = 0.57-0.75; vs HR-based methods r = 0.62-0.94. Note Borges
correlated load with performance, not with performance change.

Test: 60 athletes, 20 weeks, 4 programmes x load 0.5-1.3. Adaptation in the test is a
**test-only toy model** (game assumption: weekly capacity change proportional to true TRIMP x k,
minus a small drift) until item C is wired in. Season sRPE load vs 1000 m improvement:

| Seed | r vs true change | r vs tested change (two noisy time trials) | mean gain |
|---|---|---|---|
| 31 | 0.81 | 0.63 | 2.8% |
| 32 | 0.82 | 0.45 | 2.3% |
| 33 | 0.85 | 0.54 | 1.9% |

The test passes on the mean of the three seeds (0.54). With 120 athletes per seed the tested r
is 0.43-0.59. Time-trial noise (1.5% each end) against 2-3% gains is what pulls r down. With
`adaptation.py` (item C) as it stands, r is only 0.2-0.35, because athletes.py's starting
capacities are not at equilibrium with adaptation.new_traits' ceilings. The two modules must
agree on one source for starting capacities and k.

## Still unrealistic or open

- No true resting HR data; rest_hr is an assumption.
- PHV age, sitting-height ratio and the growth curve are unverified assumptions.
- The cp-for-VO2max stand-in in the offset correlation, the bench-pull-per-watt mapping and the
  women's gym ratio are assumptions.
- Responsiveness k and recovery are duplicated in adaptation.new_traits (k, tau): pick one owner.
- Gym and sprint sessions: the RPE model does not yet add extra effort where HR understates load.
