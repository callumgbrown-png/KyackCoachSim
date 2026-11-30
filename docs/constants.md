# Constant register

Every numeric constant in the realism modules (`physiology.py`, `adaptation.py`, `health.py`, `life.py`,
`athletes.py`, `monitoring.py`, `competition.py`) and in `training.py` and `engine.py`, with the label
it carries in the code. Compiled on 30 Nov 2026 from branch `realism` (commit 7fbe1b0) by reading the
code. Part of "done means" in [realism-plan.md](realism-plan.md): every constant labelled. The
`engine.py` section and the counts were updated after the stage 1 integration.

**How to read it**

- One row per named constant. A dict or tuple counts as one row. Inline "magic numbers" inside a
  function are grouped into one row per rule (for example, all the coefficients of
  `monitoring.check_in`). Fit-search bounds and other numerical-method settings are grouped per file.
- **Label** is what the code says, sorted into one of these:
  - **published**: a paper, cited in the code.
  - **official rule**: a rule, policy, calendar or exam timetable (ICF, Paddle UK, Ofqual, JCQ, SQA).
    Includes the date patterns `competition.py` calls DERIVED (read from real calendars).
  - **from user's lab dataset**: Donne et al., Zenodo 2024 ([research/athlete-data.md](research/athlete-data.md)).
  - **fitted to target**: fitted or tuned by a script to a published or game target. The target is in the note.
  - **game assumption**: made up for the game. "(blanket)" means the only label is a module-level
    sentence such as training.py's "Everything else here is a game assumption".
  - **Toolkit**: taken from the user's Kayak Coaching Toolkit (training.py's own label).
  - **structural**: units, calendar arithmetic, indices or solver settings. These need no source.
  - **UNLABELLED**: no label anywhere in the code. The likely label is in brackets. Fix these.
- Where a label looks wrong or out of date, the note says so ("**check**").

## Counts

Counted from the rows below (one row per constant or grouped rule).

| Label | Rows |
|---|---|
| published | 23 |
| official rule | 18 |
| from user's lab dataset | 15 |
| fitted to target | 16 |
| game assumption | 153 (14 of them blanket only) |
| Toolkit | 8 |
| structural | 15 |
| **UNLABELLED** | **60** |
| **Total** | **308** |

UNLABELLED by file: `engine.py` 43 of 63 rows, `monitoring.py` 7, `adaptation.py` 3, `athletes.py` 3,
`health.py` 2, `competition.py` 2, and none in `physiology.py`, `life.py` or `training.py` (but 14
`training.py` rows rely only on its blanket sentence). `engine.py` is still the worst by far: the new
race-day and facility constants, `RACE_TRIMP`, `CONDITIONS`, `STANDARD`, `HABITUAL_START`,
`PHYSIO_POTENTIAL` and the calendar note carry labels, but the economy, morale, scouting and season-end
rules do not.

Labels that need checking (details in the notes): `athletes.CLUB_FRAC` was tuned to Wang & Zhao
**ergometer** times (`engine.SPREAD` is gone); `engine.BOATS` elite times (which `physiology` is fitted to) are not the
Paddle UK world-leading times; the 3-zone mapping in `adaptation.zone_split` rests on the superseded
88 % / 95 % lactate figures; `adaptation.TARGETS["taper"]` is 2.5 % where Mujika & Padilla say about 3 %.

---

## physiology.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `DISTANCES` | physiology.py | 200, 500, 1000 m | game assumption ("game rule") | Also the official ICF sprint distances; could be relabelled official |
| `CREW` | physiology.py | K1 1, K2 2, K4 4 | game assumption ("game rule") | Official boat sizes |
| `ELITE_TIMES` | physiology.py | K1 1000 207.0/232.0; K4 500 79.5/91.0; K1 500 97.0/109.0; K2 500 88.0/99.0; K1 200 34.5/39.5 s | game assumption | Copied from `engine.BOATS`. **Check:** Paddle UK senior world-leading times are K1 200 34.01/38.93, 500 95.96/107.63, 1000 204.00/233.54 s (evidence.md item 17) |
| `REF_MASS_KG` | physiology.py | 85.0 kg | game assumption | Close to Mika et al. 2026 elite men (published) |
| `MASS_DRAG_PER_KG` | physiology.py | 0.01 per kg | game assumption | +1 % drag per kg above 85 kg |
| `MIN_MASS_FACTOR` | physiology.py | 0.5 | game assumption | Floor on the mass factor |
| `CAP_EXPONENT` | physiology.py | 2.0 | game assumption | Chosen so +1.4 % fmax gives about −0.3 % at 200 m (Pickett 2018); in effect fitted to target |
| `ELITE_COHESION` | physiology.py | 100 | game assumption | Elite crews fully cohesive |
| `CONDITION_FACTORS` | physiology.py | 1.000 / 0.975 / 1.040 / 1.022 | game assumption | Copied from the old `engine.CONDITIONS` time factors, which the engine no longer has; now the only copy |
| `ELITE["M"]` cp, wprime, fmax | physiology.py | 301.13 W, 20 095 J, 894.54 W | fitted to target | Men's three K1 times in `ELITE_TIMES` plus 30 s power = 657.9 W (Mika 2026). No kayak CP/W′ data to check against |
| `ELITE["W"]` cp, wprime, fmax | physiology.py | 178.07 W, 14 885 J, 437.29 W | fitted to target | Women's three K1 times, same K1 hull. W/M cp 0.59 (lab F/M LT power 0.70) |
| `ELITE[*].eff` | physiology.py | 0.98 | game assumption | |
| `ELITE[*].mass_kg` | physiology.py | 85 / 67 kg | published: Mika et al. 2026, Sports 14(9):414 | Rounded means |
| `DRAG` | physiology.py | K1 3.16221; K2 5.01490/5.01858; K4 7.64314/7.99152 W/(m/s)³ | fitted to target | `ELITE_TIMES` (game assumption) |
| `CONDITION_DRAG` | physiology.py | tailwind 0.93415, headwind 1.11146, chop 1.06036 | fitted to target | Reproduces `CONDITION_FACTORS` (the old engine time factors) on men's K1 500; the engine now uses it for race times |
| `cohesion_factor` | physiology.py | 0.94 + 0.09 × cohesion/100 | game assumption | The old engine crew factor; the engine now calls this function |
| `ELITE_P30_MEN` | physiology.py | 657.9 W | published: Mika et al. 2026 | 30 s Wingate mean, men, summer, n = 15 |
| `elasticity_200(pct)` | physiology.py | 1.4 % | published: Pickett et al. 2018 | Strength change that equals the 0.3 % SWC |
| solver settings | physiology.py | tol 1e-9, max_iter 200, Gauss-Newton start (50, 3, 3 or 300), step ±0.5, h 1e-6, golden bounds 0.1-100 and 0.5-2 | structural | Numerical method only |

## adaptation.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `HERITAGE_MEAN_ML`, `HERITAGE_SD_ML` | adaptation.py | 384, 202 mL | published: Bouchard & Rankinen 2001 | n = 720 |
| `HERITAGE_CV` | adaptation.py | 0.526 | published (derived) | 202/384 |
| `TARGETS["detrain_rest_cp"]`, `["detrain_reduced_cp"]` | adaptation.py | −7.9 %, −3.9 % | published: García-Pallarés et al. 2009 | Power at VO2max, mapped to cp |
| `TARGETS["strength_1rm"]`, `["strength_200m"]`, `["strength_main_1rm"]` | adaptation.py | +7.6 %, −1.1 %, +1.4 % | published: Kristiansen et al. 2023 | Within-group changes; no significant between-group difference |
| `TARGETS["taper"]` | adaptation.py | +2.5 % | published: Mujika & Padilla 2003 (design Bosquet 2007) | **Check:** the paper says about 3 % (0.5-6 %); 2.5 % is a choice inside the band |
| `TARGETS["season_tt"]` | adaptation.py | −4.0 % | published: Matzka et al. 2022 | Paired, p = 0.35 |
| `PASS` | adaptation.py | detrain −9.9 to −5.9 / −5.9 to −1.9; 1RM 5-10; elasticity 0.15-0.45; taper 1-4; season −7 to −2; CV 0.40-0.60 | game assumption | Pass bands from the plan and evidence update |
| `DOSE_MIX` | adaptation.py | cp = endurance + 0.25 sprint; wprime = sprint + 0.15 endurance; fmax = strength; eff = technique | game assumption | |
| `RESPONDER_SIGMA` | adaptation.py | 0.4635 | fitted to target | HERITAGE gain CV 0.53 |
| `RESPONDER_RHO` | adaptation.py | 0.5 | game assumption | |
| `TAU_SIGMA` | adaptation.py | 0.20 | game assumption | |
| `CEILING_JITTER` | adaptation.py | 0.05 | game assumption | |
| `K_RANGE` | adaptation.py | 0.05-4.0 | game assumption | |
| `FLOOR_FRAC` | adaptation.py | cp 0.55, wprime 0.55, fmax 0.50 | game assumption | |
| `EFF_FLOOR`, `EFF_MAX` | adaptation.py | 0.85, 1.0 | game assumption | |
| `PEAK_AGE` | adaptation.py | 21 | game assumption | |
| `YOUTH_SLOPE_JUNIOR`, `YOUTH_SLOPE_SENIOR` | adaptation.py | +6 %/yr, −4 %/yr | game assumption | |
| `YOUTH_RANGE` | adaptation.py | 0.5-1.4 | game assumption | Section heading "all game assumptions" |
| `MATURATION` | adaptation.py | cp 2 %, W′ 3 %, fmax 4 %, eff 0 per year below 21 | game assumption | |
| `AGEING_START` | adaptation.py | 30 | game assumption | Section heading |
| `AGEING` | adaptation.py | W′ 0.98 %, fmax 0.70 %, cp 0.42 %/yr | game assumption | Keeps the old engine order |
| `PARAMS["tau"]["cp"]` | adaptation.py | 25.58 wk | fitted to target | 5-week rest −7.9 % |
| `PARAMS["tau"]` wprime, fmax, eff | adaptation.py | = cp, 1.5 × cp, 3 × cp | game assumption | |
| `PARAMS["d0"]["cp"]` | adaptation.py | 0.2567 | fitted to target | Reduced/rest ratio 3.9/7.9 |
| `PARAMS["d0"]["fmax"]` | adaptation.py | 0.5856 | fitted to target | Same ratio, by analogy (game assumption) |
| `PARAMS["d0"]` wprime, eff | adaptation.py | = cp | game assumption | |
| `PARAMS["rate"]["cp"]` | adaptation.py | 0.0711 /wk | fitted to target | Matzka season −4 % |
| `PARAMS["rate"]["fmax"]` | adaptation.py | 0.2293 /wk | fitted to target | Kristiansen +7.6 % |
| `PARAMS["rate"]` wprime, eff | adaptation.py | = cp | game assumption | |
| `PARAMS["mask"]` | adaptation.py | 0.0854 | fitted to target | Taper +2.5 % |
| `TAPER_R0` | adaptation.py | 0.6 | game assumption | Shaped on Bosquet's 41-60 % volume cut |
| `MASK_FRAC_MAX` | adaptation.py | 2.0 | game assumption | |
| `CTL_MIN` | adaptation.py | 10 TRIMP/day | game assumption | |
| `FRESH_BASE`, `FRESH_SLOPE`, `FRESH_RANGE` | adaptation.py | 1.15, 1/120, 0.4-1.0 | game assumption | Engine slope |
| `potential_fraction` | adaptation.py | 0.6 + 0.45 × potential/100 | game assumption | |
| `HEADROOM_MIN` | adaptation.py | 3 % | game assumption | |
| `FLOOR_OF_START` | adaptation.py | 0.9 | game assumption | |
| `age_factor` floor | adaptation.py | 0.3 | UNLABELLED (game assumption) | |
| `REF_LIBRARY`, `REF_PLAN` | adaptation.py | 7 water + 2 cross + 3 gym sessions, 11.9 h | game assumption | Built to match Matzka 2022 (published) |
| `PLANS["reduced"]`, `["strength_train"]`, `["strength_main"]` | adaptation.py | 2 × 40 min + 1 gym; 3 vs 2 heavy gym | published design (García-Pallarés 2009; Kristiansen 2023) | Session contents are game assumptions |
| `PLANS["heritage"]` | adaptation.py | 3 × 50 min Z2 a week | UNLABELLED (published design: HERITAGE) | |
| `START_LOAD` | adaptation.py | 140 TRIMP/day | game assumption | |
| 3-zone mapping in `zone_split` | adaptation.py | Toolkit zones 1-3 → Z1, 4 → Z2, 5-6 → Z3 | game assumption | **Check:** based on research.md's 88 % / 95 % HRmax lactate figures, superseded by 84 % / 92 % |
| Protocol ages | adaptation.py | detraining 25.2, strength 18.6, taper 25.0 | published (25.2 García-Pallarés, 18.6 Kristiansen); 25.0 game assumption | |
| Taper loads | adaptation.py | ×0.6 then ×0.4 for 2 weeks | published design: Bosquet et al. 2007 | |
| `SEASON_WEEKS`, `JUNIOR_AGE` | adaptation.py | 36 wk, 16.9 y | published: Matzka et al. 2022 | |
| `PREV_HABITUAL`, `TRANSITION_WEEKS` | adaptation.py | 0.6, 3 wk | game assumption | Set the season headroom |
| `HERITAGE_WEEKS` | adaptation.py | 20 | published: Bouchard et al. 1999 | |
| `HERITAGE_AGE` | adaptation.py | 35 | game assumption | |
| `responder_spread(potential)` | adaptation.py | 85 | UNLABELLED (game assumption) | |
| fit and warm-up settings | adaptation.py | warmup_weeks 12, steady-state 16 wk, 200 seeds, golden bounds, 3 passes | structural | |

## health.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `RATE_PER_1000H` | health.py | M 0.74, W 1.02 | published: Gao et al. 2025 | Via `training.INJURY_PER_1000H` |
| `RATE_ALL` | health.py | 0.90 | published: Gao et al. 2025 | |
| `INJURED_SHARE_KAYAK` | health.py | 0.539 | published: Gao et al. 2025 | 48/89 kayakers. Exposure-consistent value at 12 h/wk is about 0.40 |
| `NIGGLE_PER_1000H` | health.py | 12 | game assumption | |
| `NIGGLE_FULL` | health.py | 3.0 | game assumption | |
| `NIGGLE_SHARE` | health.py | 0.60 | game assumption | |
| `FULL_LOAD` | health.py | 0.90 | game assumption | |
| `NIGGLE_RESOLVE` | health.py | rest 0.8, reduced 0.6, full 0.2 | game assumption | |
| `REF_NIGGLE_RESPONSE`, `REF_REDUCED_LOAD` | health.py | 0.5, 0.6 | game assumption | Reference coach behaviour |
| `INJURED_LOAD` | health.py | 0.5 | game assumption | |
| `RETURN_STEPS` | health.py | 0.5, 0.75 | game assumption | |
| `ILLNESS_RETURN` | health.py | 0.75 | game assumption | |
| `RETURN_GUARD` | health.py | 3 wk | game assumption | |
| `P_CAP` | health.py | 0.5 | game assumption | |
| `ILLNESS_BASE` | health.py | 0.004 /wk | game assumption | |
| `ILLNESS_TWO_WEEKS` | health.py | 0.2 | game assumption | |
| `NIGGLE_GAIN` | health.py | 2.025 | fitted to target | 60 % of injury hazard in niggle weeks (game target) |
| `INJURY_NORMALISER` | health.py | M 4.83, W 4.67 | fitted to target | Gao rates on the reference programme |
| `NIGGLE_NORMALISER` | health.py | M 1.904, W 1.889 | fitted to target | 12 niggles per 1000 h |
| `STRAIN_REF` | health.py | M 2449, W 2806 | fitted to target | Mean reference strain |
| `RESTRICTIONS` | health.py | modes and zone caps per site | game assumption | |
| `return_plan` hold rule | health.py | ≤ 1 wk skips 50 %; 2-4 wk hold 1 wk per step; longer hold 2 | UNLABELLED (game assumption) | Doc labels it; code does not |
| load and individual terms | health.py | spike 1.25/1.5, ×3, ×4, sprint 25 min/60, gym 240/400; 1.12 − 0.12 physio | game assumption | Copied from `training.injury_risk`; 1.25/1.5 are Toolkit levels |
| `strain`, monotony | health.py | load × monotony; monotony = mean/SD | published: Foster 1998 | TRIMP as the load is a game assumption |
| 3-week usual-load window | health.py | last 3 weeks | Toolkit | Load-trend baseline |
| `REFERENCE_LIBRARY`, `REFERENCE_PLANS` | health.py | 11.9 h/wk; 6/7/9 water sessions | game assumption | Shaped on Matzka 2022 |
| `PHASE_BY_MONTH` | health.py | Oct-Jan early, Feb-May late, Jun-Aug competition, Sep transition | game assumption | Differs from `competition.PHASE_BY_MONTH` |
| `REFERENCE_AGES` | health.py | 16-19 | game assumption | |
| `REFERENCE_FRAGILITY` | health.py | U(0.6, 1.5) | UNLABELLED (game assumption) | Same as `engine._template` fragility, unlabelled there |
| `REFERENCE_PHYSIO` | health.py | 1 | structural | Engine start level |
| `MAX_PLAN` | health.py | "vo2+long" daily, load 1.4 | game assumption | Exploit test |
| calibration settings | health.py | 1000 seasons, 5 iterations, seeds 1 and 7 | structural | |

## life.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `DAYS`, `AM`, `PM`, `SLOTS_PER_DAY`, `WEEKDAYS`, `WEEKEND`, `SEASON_WEEKS` | life.py | 7, 0, 1, 2, Mon-Fri, Sat-Sun, 52 | structural | |
| `DEFAULT_SEASON_YEAR` | life.py | 2026 | game assumption | |
| `season_start` rule | life.py | Monday of the week holding 1 Oct | game assumption ("game rule") | The engine passes its own start instead. **Check:** competition.py still differs (see still-unrealistic.md, integration) |
| `week_month` | life.py | month of the week's Thursday | structural | |
| `WINTER_BY_MONTH` | life.py | Dec-Feb 1.0, Nov/Mar 0.5 | game assumption | |
| `SCHOOL_EXAMS` (ewni) | life.py | 7 May-24 Jun 2026; 10 May-23 Jun 2027 | official rule: Ofqual 2026; JCQ Key Dates 2027 | Contingency day included |
| `SCHOOL_EXAMS` (scotland) | life.py | 22 Apr-2 Jun 2026; 26 Apr-3 Jun 2027 | official rule: SQA 2026; Qualifications Scotland 2027 | |
| `SCHOOL_EXAMS_FALLBACK` | life.py | 2027 window reused | game assumption | |
| exam-week rule | life.py | any overlapping week, every school athlete | game assumption | |
| `UNI_JANUARY_WEEKS`, `UNI_SUMMER_WEEKS`, start windows | life.py | 2 wk from 8 Jan + 0-1 wk; 3 wk from 8 May + 0-3 wk | game assumption | |
| role age bands | life.py | ≤ 17 school; 18 mixed; 19-22 uni/work; 23+ work | game assumption | |
| `SCHOOL_AT_18` | life.py | 0.5 | game assumption | |
| `UNI_19_22` | life.py | 0.75 | game assumption | |
| `CLOSED` | life.py | school 1.0/0.10/0.30; uni 0.6/0.15/0.40; work 1.0/0.10/0.25 | game assumption | |
| `BASE_COMPLIANCE` | life.py | 0.90 | game assumption | |
| `TRUST_PIVOT`, `TRUST_SLOPE` | life.py | 60, 0.06 per 40 points | game assumption | |
| `FATIGUE_SLOPE` | life.py | 0.20 per 60 points above 40 | game assumption | |
| `EXAM_COMPLIANCE` | life.py | 0.80 | game assumption | |
| `P_MIN`, `P_MAX` | life.py | 0.02, 0.99 | game assumption | |

## athletes.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `PLACEHOLDER_NORMS` | athletes.py | test-level values (height 1.82, mass 77.8 + 76.8 h, HRmax 207.5 − 0.588 age, offset 0.048 …) | from user's lab dataset | Uncleaned placeholder, used only if `data/athlete_norms.json` is missing |
| `HEIGHT_M["M"]` | athletes.py | N(1.81, 0.06) m | from user's lab dataset | n = 28 |
| `HEIGHT_M["W"]` | athletes.py | × 0.934 | from user's lab dataset | F/M from other sports |
| mass regression | athletes.py | 75.7 + 54.1 (h − 1.81) + N(0, 7.3) | from user's lab dataset | Slope weak (SE 23) |
| `MASS_CLIP_M` | athletes.py | 60-91 kg | from user's lab dataset | |
| `FEMALE_MASS_RATIO` | athletes.py | 0.84 | from user's lab dataset | |
| `SITTING_RATIO` | athletes.py | 0.520 / 0.528, SD 0.012 | game assumption | |
| `PHV_AGE` | athletes.py | 13.8 / 11.8, SD 0.9 | game assumption | "not verified" |
| `HEIGHT_FRAC_AT_PHV` | athletes.py | 0.92 | game assumption | |
| `PRE_PHV_FRAC_PER_YEAR` | athletes.py | 0.035 | game assumption | |
| `POST_PHV_TAU` | athletes.py | 1.5 y | game assumption | |
| `stature_fraction` floor | athletes.py | 0.6 | UNLABELLED (game assumption) | |
| `MAX_HR["M"]` | athletes.py | 209 − 0.65 age + N(0, 8.5) | from user's lab dataset | Kayak n = 28, slope from 401 men |
| `MAX_HR["W"]` | athletes.py | × 1.00 | from user's lab dataset | |
| `REST_HR` | athletes.py | N(55, 6) / N(58, 6) | game assumption | No morning HR in the data |
| `REST_HR_CLIP` | athletes.py | 40-75 | game assumption | |
| `HR_OFFSET_SD_AEROBIC` | athletes.py | 0.09 | from user's lab dataset | 2 mmol anchor |
| `HR_OFFSET_SD_THRESHOLD` | athletes.py | 0.03 | from user's lab dataset | LT anchor |
| `HR_OFFSET_CORR` | athletes.py | 0.35 | from user's lab dataset | |
| `HR_OFFSET_VO2_CORR` | athletes.py | 0.51 | from user's lab dataset | Applied to cp as a VO2max stand-in (game assumption) |
| `HR_OFFSET_CLIP_SD` | athletes.py | 2.5 | game assumption | |
| `CLUB_FRAC` | athletes.py | 0.825 | fitted to target ("game assumption, tuned") | Wang & Zhao club/international time ratio 1.096. **Check:** ergometer ratio applied to on-water times; only the relative gap is usable |
| `POTENTIAL_REF` | athletes.py | 60 | game assumption | |
| `FRAC_PER_POTENTIAL` | athletes.py | 0.0055 | game assumption | |
| `FRAC_CLIP` | athletes.py | 0.45-1.02 | game assumption | |
| junior ratios | athletes.py | mass 0.925, LT power 0.89, peak 0.865 | from user's lab dataset | n = 7 under-19s: weak |
| `JUNIOR_REF_AGE`, `ADULT_AGE` | athletes.py | 17.5, 21 | game assumption | |
| `YOUTH_DROP_PER_YEAR` | athletes.py | 0.06 | game assumption | |
| `VETERAN_AGE`, `VETERAN_DROP` | athletes.py | 30, 0.007 | game assumption | |
| `ALLOMETRIC` | athletes.py | 2/3 | game assumption | |
| `SHAPE_SD` | athletes.py | cp 0.05, W′ 0.10, fmax 0.08 | game assumption | |
| `EFF_BASE`, `EFF_PER_POTENTIAL`, `EFF_SD` | athletes.py | 0.905, 0.0012, 0.012 | game assumption | |
| `EFF_JUNIOR_DROP` | athletes.py | 0.004 /yr | game assumption | |
| `EFF_CLIP` | athletes.py | 0.85-0.975 | game assumption | |
| `TRUST` | athletes.py | N(55, 12), 15-90 | game assumption | |
| `RETICENCE` | athletes.py | Beta(2, 3) | game assumption | |
| `RPE_BIAS_SD` | athletes.py | 0.5 | game assumption | |
| `PRESS_RATIO_SD`, `LEVER_SD` | athletes.py | 0.06, 0.05 | game assumption | |
| `RECOVERY_SD` | athletes.py | 0.10 | game assumption | |
| recovery clip | athletes.py | 0.7-1.3 | UNLABELLED (game assumption) | |
| `age_power_factor` floor | athletes.py | 0.3 | UNLABELLED (game assumption) | |

## monitoring.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `HR_BANDS` | monitoring.py | Z1 0.50-0.60 … Z5 0.90-1.00 HRR | Toolkit | |
| `TEST_TRIMP` | monitoring.py | tt200 12, tt1000 22, strength 20 | game assumption | |
| `TEST_SLOTS` | monitoring.py | 1 | game assumption ("game rule") | |
| `TEST_HISTORY` | monitoring.py | 4 | UNLABELLED (game assumption) | |
| `HR_SESSION_SD` | monitoring.py | 0.030 HRR | from user's lab dataset | Test-to-test SD at 4 mmol |
| `AEROBIC_HRR`, `THRESHOLD_HRR` | monitoring.py | 0.70, 0.85 | from user's lab dataset | |
| `TT_CV` | monitoring.py | 1.5 %, 200 m × 0.75 | published: Bonetti & Hopkins 2010 | |
| `STRENGTH_CV` | monitoring.py | 2.5 % | game assumption | |
| `FATIGUE_TEST_PENALTY` | monitoring.py | +0.3 % per 10 points above 30 | game assumption | |
| `PULL_KG_PER_W` | monitoring.py | 0.125 kg/W | game assumption | Checked against Kristiansen's 84.2 kg |
| `PRESS_PER_PULL["M"]` | monitoring.py | 87.3/84.2 | published: Kristiansen et al. 2023 | |
| `PRESS_PER_PULL["W"]` | monitoring.py | 0.90 | game assumption | |
| `HR_PEAK_GAP` | monitoring.py | 2 ± 1.5 bpm | game assumption | |
| `MORNING_HR_SD` | monitoring.py | 1.8 bpm | game assumption | |
| `MATURITY_MAX_AGE` | monitoring.py | 18 | game assumption ("game rule") | |
| `wellness_score` | monitoring.py | items 1-5, × 25, / 5 | Toolkit | |
| `wellness_status` | monitoring.py | ≤ 40 check in, ≤ 60 review | Toolkit | |
| `check_in` item means | monitoring.py | fatigue 1.6 + F/20; soreness 1.5 + (ATL − 60)/35 + 1.4 niggle + 1.8 injured; stress 2.0 + 1.6 exam + (55 − morale)/18; sleep 4.1 − F/40 − 0.8 exam; mood 1.2 + morale/23 − F/60 | UNLABELLED (game assumption) | |
| `check_in` hiding and noise | monitoring.py | (60 − trust)/60 × reticence; weights 1, 1.3, 0.5; item SD 0.5 | UNLABELLED (game assumption) | |
| `morning_hr` drift | monitoring.py | (F − 35)/9, +5 bpm ill | game assumption | |
| `session_rpe` | monitoring.py | 10 HRR − 3.6 + min/60 + F/30, SD 0.6 | game assumption | |
| `measured_hrr` clamp | monitoring.py | 0.2-1.0 | UNLABELLED (game assumption) | |
| `technique_view` mapping | monitoring.py | eff 0.80-1.0 → 0-100 | game assumption | |
| `technique_view` noise | monitoring.py | SD 1.2 − 0.18 × coaching level | UNLABELLED (game assumption) | |
| gym rounding | monitoring.py | 2.5 kg | structural | Plate increment |
| `maturity_offset` | monitoring.py | Mirwald boys/girls coefficients | published: Mirwald et al. 2002 (via Kozieł & Malina 2018) | |
| `weekly_observation(start_load)` | monitoring.py | 55 TRIMP/day | UNLABELLED (game assumption) | |
| `session_log` default fatigue | monitoring.py | 20 | UNLABELLED (game assumption) | |

## competition.py

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `PHASE_BY_MONTH` | competition.py | Oct-Feb winter, Mar spring, Apr-Aug summer, Sep off | game assumption | Old engine mapping |
| `MONTH_NAMES`, `WEEKS_PER_SEASON`, `SATURDAY`, `SUNDAY` | competition.py | 52, 5, 6 | structural | |
| `POINTS_MULTIPLIER` | competition.py | regatta 1, nationals 2, trials 0, time trial 0 | game assumption | |
| Winter time trials | competition.py | 2nd Sat Nov, last Sat Jan, 2nd Sat Mar; K1 1000 m | game assumption | Distances not verified |
| April selection regatta | competition.py | 2nd weekend of April, 2 days | official rule (DERIVED from 2025 and 2026 calendars) | Two rounds of every event is GAME |
| May national regatta | competition.py | last weekend of May, 2 days | official rule (DERIVED) | |
| June regional regatta | competition.py | 2nd Sun of June, 1 day | game assumption ("DERIVED/GAME") | |
| July Nationals | competition.py | 2nd weekend of July | official rule (DERIVED, 2025 pattern) | 2026 held the MacGregor then |
| September MacGregor | competition.py | 1st weekend of September | official rule (DERIVED, 2025) | |
| `season_start` rule | competition.py | Monday of the week whose Thursday is in October | UNLABELLED (structural/game) | Differs from life.py and engine.py |
| `LANES` | competition.py | 9 | official rule: ICF 8.2.3 | |
| `ICF_MIN_BOATS` | competition.py | 3 | official rule: ICF 5.1.1 | |
| `MIN_GAP_MIN` | competition.py | 30 min | official rule: ICF ch. 13 | 500/1000 m only |
| `MAX_BOATS` | competition.py | 72 | official rule: ICF Appendix 1 | |
| `SYSTEMS` | competition.py | systems A-G | official rule: ICF Appendix 1 | |
| `RACE_SPACING_MIN` | competition.py | 6 min | game assumption | |
| `DEFAULT_SCHEDULE`, `FINALS_NEXT_DAY` | competition.py | 0/120/240 min; final at 1440 | game assumption | |
| `run_progression(min_boats)` | competition.py | 1 | game assumption | ICF needs 3 |
| `DOMESTIC_BANDS`, `MASTERS_BANDS` | competition.py | U14/16/18/23; O34/44/54/64 | official rule: YB25 T&Cs §7 | U23 misprint resolved by ICF 1.4.6 |
| `JUNIOR_MAX`, `U23_MAX`, `INTERNATIONAL_MIN` | competition.py | 18, 23, 15 | official rule: ICF 1.4.1/1.4.4/1.4.6 | |
| Mini Sprint | competition.py | under 12 on 1 Jan | official rule: YB25 | |
| `GAME_POLICY` | competition.py | 2 places, 0 reserves, low points, 2 rounds | game assumption | 2 places is the user's rule |
| `REAL_SENIOR_WORLDS_2025`, `REAL_JUNIOR_2025`, `REAL_JUNIOR_U23_2026_DRAFT` | competition.py | 1+1; 1+2; top 3 | official rule: SEN25, JUN25, DRAFT26 | Discretion dropped |
| `ICF_BOATS_PER_NATION` | competition.py | 1 | official rule: ICF 13.1.3 | |
| DNF score in selection | competition.py | field size + 1 | UNLABELLED (game assumption) | |
| `POINTS`, `PRIZES` | competition.py | 12-10-8-7-5-4-3-2-1; £500 … £30 | game assumption | |
| `MACGREGOR_COUNT`, `MACGREGOR_PROMOTION`, points | competition.py | 12 K1, 6 K2, 3 K4; +5; 21 − place, ≥ 3 crews | official rule: YB25 MacGregor rules | |

## training.py

The module docstring labels the TRIMP formula, the zone bands and the 1.25 / 1.5 trend levels as Toolkit,
the injury rates and sites as Gao et al. 2025, and "everything else" as a game assumption.

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `ZONES` | training.py | 0.55 … 0.95 HRR (zone 6 = 0.95) | Toolkit | Zone 6 value is a game assumption |
| `MAX_REP_MIN` | training.py | 150/120/60/30/8/2 min | game assumption (blanket) | |
| `REST_HRR` | training.py | 0.50 | game assumption (blanket) | |
| `BANISTER` | training.py | M (0.64, 1.92), W (0.86, 1.67) | Toolkit | Also published (Banister 1991); cite directly |
| `MAX_SESSION_MIN`, `MAX_SETS`, `MAX_WORKOUTS` | training.py | 180, 8, 16 | game assumption (blanket) | |
| `SESSIONS_PER_DAY` | training.py | 2 | game assumption (blanket) | |
| `LOAD_RANGE` | training.py | 0.3-1.4 | game assumption (blanket) | |
| `CTL_DAYS`, `ATL_DAYS` | training.py | 42, 7 | game assumption (blanket) | Conventional fitness-fatigue values; could be cited |
| `BASELINE_FLOOR` | training.py | 150 TRIMP/wk | game assumption (blanket) | Review item 3 |
| `DOSE` | training.py | endurance 130, sprint 10, technique 82, strength 58 min | game assumption | |
| `GYM_ZONE` | training.py | 0.45/0.7/1.0/1.15 | game assumption | |
| `INJURY_PER_1000H` | training.py | M 0.74, W 1.02 | published: Gao et al. 2025 | |
| `INJURY_SITES` | training.py | M 27.1/20.8/14.6/8.0; W 18.9/15.6/12.2/7.0 % | published: Gao et al. 2025 | |
| `INJURY_WEEKS` | training.py | 1:30, 2:25, 3:17, 4:12, 6:10, 8:6 (mean about 2.9 wk) | game assumption | No time-lost data |
| `clean_workout` limits | training.py | reps 1-40, rest 0-15, warm-up 0-40, cool-down 0-30, gym zone ≤ 4, drills ≤ 3, default zone 2 | game assumption (blanket) | |
| `stimulus` coefficients | training.py | warm-up 0.4/0.3; drills 1.6/0.3; per-zone endurance, technique, sprint tables; strength 0.5 Z6 / 0.05 | game assumption (blanket) | |
| `SEX_LOAD` | training.py | women ≈ 1.14 at 0.65 HRR | game assumption | Derived from Banister |
| `tolerance` | training.py | 95 + 7/yr (to 7 y) + 3/physio − 3/yr over 31 | game assumption | |
| monotony cap | training.py | 6.0 | game assumption (blanket) | |
| load-trend baseline | training.py | mean of 3 previous weeks | Toolkit | |
| `fatigue_index` | training.py | 18 + 0.9 (ATL − CTL) + 0.8 (ATL − tol) | game assumption (blanket) | |
| spike levels | training.py | 1.25, 1.5 | Toolkit | |
| `injury_risk` weights | training.py | ×3 spike, ×4 overload, sprint 25 min/60, gym 240/400, niggle ×3 | game assumption | |
| `injury_risk` cap and physio | training.py | 0.25; 1.12 − 0.12 physio | game assumption | |
| `injury_length` physio | training.py | −1 week at physio ≥ 3 | game assumption (blanket) | |
| `trimp` warm-up zone | training.py | warm-up/cool-down at zone 1 | game assumption (blanket) | |
| `injury_site` fallback | training.py | "shoulder" if no remainder | game assumption (blanket) | |
| `DAYS` (names), `ALL_DONE`, `NONE_DONE` | training.py | 7 days | structural | |

## engine.py

`engine.py` still labels little, but the stage 1 integration removed the old skill model (`SKILLS`,
`PHASE_GAIN`, `WEEK_GAIN`, `DETRAIN`, `SPREAD`, the skill weights in `BOATS` and `CONDITIONS`, the old race,
illness, injury, adaptation and ageing rules). The body, race, health and measurement numbers now live in
the realism modules above. The new race-day and facility constants are labelled game assumptions.

| Name | File | Value | Label | Note |
|---|---|---|---|---|
| `TURNS_PER_SEASON` | engine.py | 52 | structural | |
| `SEASON_START` | engine.py | 5 Oct 2026 (first Monday of October) | structural | The engine passes this start to life.py. **Check:** competition.py starts on 28 Sep 2026 |
| `MEETS` weeks | engine.py | 27, 31, 34, 39, 44, 48 | official rule (pattern): Paddle UK 2025 junior policy; other weeks game assumption | `CALENDAR_SOURCES`. Replaced by `competition.build_calendar` |
| `RACE_WEEKDAY` | engine.py | 5 (Saturday) | UNLABELLED (game assumption) | Also the day race load is logged |
| phase week thresholds | engine.py | winter ≤ 21, spring ≤ 30, summer to week 48 | UNLABELLED (game assumption) | Now a label only (the bots use it) |
| `RACE_TRIMP` | engine.py | 45/35/35/35/28 | game assumption | |
| `START_LOAD` | engine.py | 100 TRIMP/day | UNLABELLED (game assumption) | Also passed to monitoring.py; adaptation's protocols use 140 |
| `DEFAULT_LIBRARY`, `DEFAULT_PLAN` | engine.py | steady 60 min, drills, gym | UNLABELLED (game assumption) | |
| `BOATS` crew sizes | engine.py | 1/4/1/2/1 | UNLABELLED (official rule) | |
| `BOATS` elite times | engine.py | 207.0/232.0 … 34.5/39.5 s | UNLABELLED (game assumption) | `physiology.DRAG` is fitted to them. **Check:** not the Paddle UK world-leading times |
| `CONDITIONS` | engine.py | capsize 0.3/0.6/1.0/3.0 | game assumption | Time effect now `physiology.CONDITION_DRAG` |
| `DAY_FORM_SD` | engine.py | 0.02 (power × exp N(0, 0.02)) | game assumption | With `BOAT_TIME_SD` about 1 % time CV, inside the 1-2 % race-to-race variability of Bonetti & Hopkins 2010 (published, abstract) |
| `BOAT_TIME_SD` | engine.py | 0.006 | game assumption | See `DAY_FORM_SD` |
| `MORALE_POWER` | engine.py | 0.02 (± 2 % power from morale 40 to 100) | game assumption | |
| `BOATS_FACILITY` | engine.py | 0.125 % time per level above 1 (max 0.5 %) | game assumption | |
| `TRAINING_FACILITY` | engine.py | + 5 % dose per gym or coaching level above 1 | game assumption | |
| `NATIONAL_CAMP` | engine.py | dose × 1.05 | game assumption | |
| `TECH_RANGE` | engine.py | eff 0.80-1.00 → technique 0-100 | UNLABELLED (game assumption) | Same mapping as `monitoring.technique_view`, labelled there |
| `HABITUAL_START` | engine.py | 0.6 (= `adaptation.PREV_HABITUAL`) | game assumption | New athletes start at equilibrium with 60 % of the reference week |
| `PHYSIO_POTENTIAL` | engine.py | 22 + (60/57) × (potential − 40): 40 → 22, 97 → 82 | game assumption | Set by eye |
| `LOG_WEEKS` | engine.py | 3 | structural | Weeks of rows shown to the coach; prompt size |
| `MEASURE_KEEP` | engine.py | 16 | structural | Weekly records kept per athlete |
| test day | engine.py | Sunday (day 6) | UNLABELLED (game assumption) | |
| technique rating | engine.py | every 4th week (week % 4 = 0) | UNLABELLED (game assumption) | |
| `FORECAST_ACCURACY` | engine.py | 0.7 | UNLABELLED (game assumption) | Real hit rate about 0.775 |
| `LANES` | engine.py | 9 | UNLABELLED (official rule: ICF 8.2.3) | |
| `POINTS`, `PRIZES` | engine.py | 12 … 1; 500 … 30 | game assumption | Via `CALENDAR_SOURCES` |
| championship weight | engine.py | × 2 | game assumption | Via `CALENDAR_SOURCES` |
| `ENTRY_FEE` | engine.py | 30 per seat | UNLABELLED (game assumption) | Real: £40 per competitor (YB25) |
| `BOATS_PER_CLUB` | engine.py | 2 | UNLABELLED (game assumption) | |
| `MAX_EVENTS_PER_ATHLETE` | engine.py | 3 | UNLABELLED (game assumption) | |
| `NATIONAL_PLACES` | engine.py | 2 | UNLABELLED (game assumption: user's rule) | |
| `JUNIOR_MAX_AGE` | engine.py | 18 | UNLABELLED (official rule: ICF 1.4.4) | |
| `STANDARD` | engine.py | senior 6 %, junior 12 % | game assumption | Set by eye with the race model so the best seniors meet it in a good race and most juniors do not |
| `NATIONAL_POINTS` | engine.py | 8 / 5 | UNLABELLED (game assumption) | |
| `NATIONAL_GRANT` | engine.py | 900 / 500 | UNLABELLED (game assumption) | |
| `SQUAD_AGES` | engine.py | 16-30 (10 ages) | UNLABELLED (game assumption) | |
| `MAX_LEVEL`, `MAX_UPGRADES_PER_TURN` | engine.py | 5, 1 | UNLABELLED (game assumption) | |
| `START_MONEY` | engine.py | 25 000 | UNLABELLED (game assumption) | |
| `MAX_NEWS` | engine.py | 30 | structural | |
| `upgrade_cost` | engine.py | 6000 × (level + 1) | UNLABELLED (game assumption) | |
| starting reputation | engine.py | 20 | UNLABELLED (game assumption) | |
| `_template` potential | engine.py | best of 4 × clamp(36 + 2.3/yr (to 9 y) + N(0, 6), 20, 75), + U(6, 36), − 2/yr over 22, 40-97 | UNLABELLED (game assumption) | Kept from the skill model so the draw count stays the same |
| `_template` fragility | engine.py | U(0.6, 1.5) | UNLABELLED (game assumption) | |
| starting fatigue, morale | engine.py | 18, 70 | UNLABELLED (game assumption) | |
| scouting width | engine.py | 30 − 5 × level | UNLABELLED (game assumption) | |
| `sponsor_income` | engine.py | 580 + 18.5 × reputation | UNLABELLED (game assumption) | |
| `running_costs` | engine.py | 140 + 21/athlete + 70 per level above 1 | UNLABELLED (game assumption) | |
| physio ATL days | engine.py | (7 − 0.25 per level) / recovery | UNLABELLED (game assumption) | `recovery` is labelled in athletes.py |
| morale rules | engine.py | − 1 out; − 1.5 fatigue > 65; − 0.5 monotony > 2.5; drift to 65 at 5 %/wk | UNLABELLED (game assumption) | |
| crew cohesion gain | engine.py | + 16 + 5 × coaching per race, cap 100 | UNLABELLED (game assumption) | Never decays. Its effect is `physiology.cohesion_factor` |
| medal morale | engine.py | + (5 − place) | UNLABELLED (game assumption) | |
| reputation from points | engine.py | 0.06 × (earned − share) | UNLABELLED (game assumption) | |
| not-raced morale | engine.py | − 3 | UNLABELLED (game assumption) | |
| old progression | engine.py | 2 heats, 1-3 to final, 4-7 to semi | UNLABELLED (official rule, simplified ICF system A) | Replaced by `competition.run_progression` when wired in |
| capsize and DNF | engine.py | 0.006 × condition × wobble (technique below 70) × 0.4 crews; 0.004 at 200 m | UNLABELLED (game assumption) | |
| race fatigue | engine.py | K1 1000 3.2, K1 200 1.6, others 2.4 | UNLABELLED (game assumption) | |
| selection rewards | engine.py | reputation + 0.8, morale + 8 | UNLABELLED (game assumption) | |
| debt penalties | engine.py | morale − 3, reputation − 0.5 | UNLABELLED (game assumption) | |
| champion prize | engine.py | 6000, reputation + 6 | UNLABELLED (game assumption) | |
| retirement | engine.py | 32: 0.2, 33: 0.4, 34: 0.65, 35+: 1 | UNLABELLED (game assumption) | |
| youth academy | engine.py | ages 16, 16, 17; + 3 potential per scouting level | UNLABELLED (game assumption) | |
| decision caps | engine.py | 5 upgrades read, 200 tests read, names cut to 30 characters, 8 problems shown, 6 dropped names | structural | Input sanitising |
