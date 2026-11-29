# Athlete norms from the user's lab dataset

Source: the user's incremental lab test data, published as Donne B et al., *Graded Incremental Test
Data (Cycling, Running, Kayaking, Rowing)*, Zenodo 2024, doi:10.5281/zenodo.10841412 (CC BY 4.0).
The raw files are in `data/raw/`. Everything below comes from `tools/analyse_lab_data.py`
(standard library and openpyxl; `python3 -I tools/analyse_lab_data.py --json out.json` prints or
writes every number here). The recommended parameters are also in `data/athlete_norms.json`.

Every recommended parameter is labelled **from user's lab dataset (n=…)**. Unless it says
"tests", n counts **athletes**: each athlete contributes the mean of their tests, so the one
kayaker with 14 tests does not dominate. That is why some numbers differ from the test-level
summary in [../research.md](../research.md) (see "Corrections to earlier notes" below).

## Method

- **Files.** 835 tests (`A<n>.xlsx`) plus `Data_Summary.xlsx`. Every file has the same three sheets.
  Sheet1 holds demographics and bloods, Sheet2 the steps, Sheet3 the lab's own summary values.
- **Groups.** Kayak = sport "Kayak", plus 5 tests labelled sport "Rowing" with event "Kayaking"
  (they are on the same kayak ergometer, with the same 20 W steps). The other groups use the sport
  column, which is the test type, so for example triathletes tested on a bike count as "Cycling".
- **Athlete identity** = date of birth + gender + group. Kayak: 28 male athletes, 0 female.
- **Duplicates removed** (identical lactate at every step): A11 repeats A1 with the date moved 2
  months and HR changed by 1 bpm at two steps; A4 repeats A12 (same date); A3035 repeats A3034 with
  the date moved exactly 1 year; A28 repeats A29 (running). Left in, A11 and A4 would have given
  false near-zero test-retest errors. After removal: 56 male kayak tests, 831 tests in total.
- **Baseline HR** is the HR in the first Sheet2 row at 0 W. It was taken sitting on the ergometer
  before the test. It is **not** a morning resting HR (see below).
- **%HRR** = (HR − baseline HR) / (HRmax − baseline HR), with HRmax from Sheet3. HR at 2 and
  4 mmol/L is interpolated linearly between the last step below the target lactate and the next
  step (the 0 W row is excluded; a test whose first step is already above the target is not used,
  which affects 1 test at 2 mmol). LT is the lab's "Load / HR @ Tlac".
- **Peak power** = the last completed step: the final step counts only if its increment is at
  least 75% of the usual step. Otherwise the step before it is used.
- **Between-athlete SD** uses a one-way random-effects split. It removes the within-athlete
  (test-to-test) part from the spread of the athlete means.
- **Test-retest** uses consecutive tests of the same athlete less than 3 months apart:
  typical error = RMS(difference)/√2, and CV = RMS(log ratio)/√2.

## Data quality

| Problem | Files | Handling |
|---|---|---|
| Duplicate tests (see Method) | A11, A4, A3035, A28 | dropped |
| Sheet3 copied between three different tests of one cyclist | A3072, A4000, A4001 | their Sheet3 values ignored |
| Date of birth missing ("Missing" text) | 7 (no kayak) | no age; athlete = that file |
| Test date missing | A290 | no age |
| DOB stored as a text date in the summary | 7 | parsed; the per-test sheets have real dates |
| Gender `'M '` / `'F '` with a trailing space | 50 | stripped |
| Running and some triathlon tests use speed (km/h) in the "power" columns | all running | LT "load" for running is km/h |
| Text in numeric cells (`'45/7'`, `'>40.8'`, `'-'`, `'Missing'`) | 8 | treated as missing |
| Kayak HR @ Tlac = 190, above HRmax 181 (it equals the LT load) | A605 | replaced by the lab's %HRmax @ Tlac × HRmax = 168 |
| Kayak %VO2max @ Tlac = 17 | A3038 (and A1144) | dropped |
| Kayak Load @ 2 mmol = 0 (resting lactate already 2.3) | A619 | missing |
| VO2max relative and absolute mixed up (6.5 and 68.1, 6.2 and 24.3) | A140, A539 | dropped |
| Absolute VO2max disagrees with relative × mass by >0.15 L/min | 15 (1 kayak) | absolute recomputed as relative × mass |
| Haematocrit 4.25 / 3.95 (decimal slip) | A1065, A3016 | dropped |
| Baseline HR typed as 7885 | 1 (not kayak) | dropped (plausible range 35-120) |
| Reported BMI ≠ mass/height² by >0.6 | 11 (kayak A616, A619, A627) | BMI recomputed; for A627 and A619 the height or mass is probably wrong |
| Running "LT load" of 159 in a km/h column | A154 | dropped |
| Rowing steps that go down (e.g. 279, 218, 359 W) | A307, A308, A309, A334 | left in (probably 318 typed as 218); lactate analyses do not depend on it |
| Resting lactate ≥ 2 mmol/L | 4 (kayak A619: 2.3, HRmax 213, LT lactate 6.1) | kept, but A619 is an odd test |
| Mass missing | A623 (kayak) | missing |

Apart from these, the kayak subset is complete: every kayak test has baseline HR, HRmax, VO2max,
LT load and LT HR.

### Kayak power: two protocols that cannot be compared, and one that can

| Protocol | Tests | Years | Start (W) | Peak, last step (W) | VO2 cost (ml/min per W) | VO2max |
|---|---|---|---|---|---|---|
| 5 W steps | 2 (A2, A636) | Dec 2001 - Jan 2002 | 70-75 | 113-115 | **62-87** | 61-70 |
| 10 W steps | 2 (A629, A630) | 2010 | 40-50 | 97-116 | 24-27 | 37-55 |
| 20 W steps | 52 | Nov 2002 - 2013 | 50-150 (median 90) | 211 ± 36 | 18.3 ± 3.3 | 62.9 ± 6.5 |

- **The 2001-02 tests are on a different power scale.** In those tests VO2 rises 3.5-5 times
  faster per watt than in every other test. That is physiologically impossible for real watts
  with stages long enough to reach a steady state. The same two athletes were tested again
  10-15 months later on 20 W steps. One of them (K11) had the same VO2max (70.0 → 68.3) but LT
  power went from 104 to 150 W and peak power from 115 to 213 W. **Power values from A2 and A636
  are excluded**; their HR, lactate and VO2 values are kept. A629 and A630 (10 W steps,
  low power) are excluded from power too, because their step length is not
  comparable.
- **On 20 W steps the power scale looks stable from 2002 to 2013.** The VO2 cost per watt has no
  trend by year (yearly means 13-23 ml/min/W, scattered). The later years have lower LT W/kg
  (1.8-2.4 up to 2008, 1.5-2.0 after) because lower-level athletes were tested, not because the
  scale drifted. Their VO2max is lower too, and their VO2 cost per watt is normal.
- **The start load tracks athlete level, not protocol.** LT W/kg by start load: 50 W 1.50,
  70 W 1.77, 90 W 2.05, 110 W 2.37. So the squad mixes club and international paddlers.
- **Recommendation:** use absolute power only from 20 W tests. Compare power only within an
  athlete on that protocol. For anything that spans the 2001-02 tests, use relative measures
  (%HRmax, %HRR, %VO2max, lactate).

## Results: male kayakers

### Distributions (one value per athlete)

| Measure | n | Mean | SD | Min-max | 10th-90th pct |
|---|---|---|---|---|---|
| Age at test (years) | 28 | 24.3 | 5.5 | 15.8-33.7 | 17.6-31.5 |
| Baseline HR on the ergometer (bpm) | 28 | 71.8 | 11.1 | 50-93 | 60-89 |
| HRmax (bpm) | 28 | 192.9 | 9.3 | 175-212 | 183-205 |
| Height (m) | 28 | 1.81 | 0.06 | 1.72-1.95 | 1.73-1.87 |
| Mass (kg) | 28 | 75.7 | 7.9 | 60.0-90.5 | 65.3-84.4 |
| BMI | 28 | 23.1 | 2.3 | 20.0-30.2 | 20.7-25.9 |
| VO2max (ml/kg/min) | 28 | 59.4 | 8.0 | 36.5-73.9 | 51.5-68.9 |
| VO2max (L/min) | 28 | 4.50 | 0.76 | 3.30-5.67 | 3.53-5.42 |
| Power at LT (W) | 26 | 140 | 32 | 92-196 | 105-187 |
| Power at LT (W/kg) | 26 | 1.83 | 0.31 | 1.35-2.46 | 1.45-2.28 |
| Power at 2 mmol, lab (W) | 26 | 116 | 34 | 60-177 | 76-163 |
| Power at 4 mmol, interpolated (W) | 26 | 147 | 35 | 94-201 | 109-194 |
| Peak power, last completed step (W) | 26 | 185 | 37 | 129-244 | 149-232 |
| Peak / LT power | 26 | 1.33 | 0.09 | 1.16-1.47 | 1.23-1.43 |
| Lactate at the lab's LT (mmol/L) | 28 | 3.4 | 0.8 | 2.1-5.3 | 2.5-4.5 |
| LT as %HRmax | 28 | 89.2 | 3.1 | 80.8-93.9 | 84.9-93.0 |
| LT as %HRR (ergometer baseline) | 28 | 82.8 | 4.6 | 70.9-90.2 | 76.8-88.5 |
| LT as %VO2max | 27 | 79.0 | 6.2 | 68-88 | 71-87 |
| Haemoglobin (g/dL) | 28 | 15.4 | 0.7 | 14.5-17.5 | 14.8-16.3 |
| Haematocrit (%) | 28 | 45.0 | 1.6 | 41.8-48.4 | 43.1-47.2 |

Test-level values (56 tests) for comparison: VO2max 62.4 ± 7.3, HRmax 191.0 ± 8.6, mass
77.7 ± 6.5, LT 158 ± 32 W, peak 207 ± 37 W. They are higher because the athlete with 14 tests
is a strong international-level paddler.

The lab's LT ("Tlac") is an individual threshold, not a fixed 4 mmol/L. It lies on average
2.6 ± 0.9 mmol/L above resting lactate, with an absolute value of 3.4 ± 0.8 mmol/L.

### Correlations (athlete level, n = 26-28; |r| > 0.38 is about p < 0.05)

| | age | base HR | HRmax | height | mass | VO2 rel | VO2 abs | LT W | peak W | LT %HRR |
|---|---|---|---|---|---|---|---|---|---|---|
| age | | -0.02 | **-0.38** | 0.09 | **0.44** | **-0.42** | -0.08 | 0.18 | 0.18 | 0.04 |
| base HR | | | **0.40** | 0.22 | -0.23 | -0.25 | -0.32 | **-0.45** | **-0.39** | 0.00 |
| HRmax | | | | 0.15 | **-0.44** | -0.12 | **-0.39** | **-0.48** | **-0.46** | -0.07 |
| height | | | | | **0.41** | 0.01 | 0.30 | 0.09 | 0.18 | 0.30 |
| mass | | | | | | -0.06 | **0.55** | **0.71** | **0.72** | 0.10 |
| VO2 rel | | | | | | | **0.80** | **0.59** | **0.59** | **0.51** |
| VO2 abs | | | | | | | | **0.87** | **0.87** | **0.51** |
| LT W | | | | | | | | | **0.95** | **0.43** |
| peak W | | | | | | | | | | **0.40** |

Useful regressions (athlete level):

- mass = 75.7 + 54.1·(height − 1.81) + N(0, 7.3) kg (slope SE 23: weak)
- VO2max (L/min) = 0.47 + 0.0533·mass + N(0, 0.65)
- LT power = −35.5 + 38.1·VO2max(L/min) + N(0, 16.3) W (r = 0.87)
- peak power = LT power × N(1.333, 0.088) (r = 0.95)

### HRmax and age

| Fit | n | a | b (SE) | Residual SD |
|---|---|---|---|---|
| Kayak, athlete means | 28 | 208.7 | 0.65 (0.31) | 8.7 |
| Kayak, all tests | 56 | 206.0 | 0.63 (0.23) | 8.1 |
| All male athletes, all sports | 401 | 209.1 | 0.65 (0.05) | 7.8 |
| All female athletes | 116 | 209.9 | 0.70 (0.10) | 7.6 |

Kayakers' HRmax is on average 2.8 bpm below 220 − age (SD 8.8) and 1.9 bpm above Tanaka
208 − 0.7·age (SD 8.5). The kayak ages cover only 16-34, so the kayak slope is poorly fixed, but
the 401 male athletes aged 15-66 give the same slope with a small SE. Within one athlete, HRmax
varies by 3.1 bpm (SD) from test to test.

### HR zones against lactate

Per test, interpolated (athlete means, n = 28; HRR uses the ergometer baseline HR):

| | %HRR mean ± SD | %HRmax mean ± SD (median) | Test-level median %HRmax (56 tests) |
|---|---|---|---|
| 2 mmol/L | 69.4 ± 10.7 | 80.7 ± 7.3 (83.1) | 85.2 |
| Lab LT (3.4 mmol/L on average) | 82.8 ± 4.6 | 89.2 ± 3.1 (89.5) | 90.4 |
| 4 mmol/L | 85.9 ± 4.5 | 91.1 ± 3.1 (91.7) | 92.6 |

Lactate at each Toolkit zone midpoint, interpolated within each test (mean over 56 tests):

| HRR | 0.55 Z1 | 0.65 Z2 | 0.75 Z3 | 0.80 (Z3 top) | 0.85 Z4 | 0.90 (Z4 top) | 0.95 Z5 |
|---|---|---|---|---|---|---|---|
| Lactate (mmol/L) | 1.2 | 1.5 | 2.0 | 2.6 | 3.4 | 4.7 | 6.3 |

So the Toolkit bands match lactate well. Z3 tempo (70-80% HRR) covers about 1.8-2.6 mmol/L,
the 2 mmol/L region. Z4 threshold (80-90%) covers about 2.6-4.7 mmol/L and contains the lab's
LT for 21 of 28 athletes (6 are in Z3, 1 is in Z5). Pooled over all 417 exercise steps, the median
lactate is 0.9 at 50-55% HRR, 1.1-1.2 at 60-70%, 2.0 at 75-80%, 2.5 at 80-85%, 3.6 at 85-90%
and 5.1 at 90-95%.

**Sensitivity to the resting HR.** If a true resting HR of 55 bpm is used instead of the
ergometer baseline, every fraction rises by about 0.02-0.04: LT 0.849, 2 mmol 0.731,
4 mmol 0.876. The between-athlete SDs barely change.

### Individual offset (the plan's `gauss(0, 0.03)`)

| Anchor | Between-athlete SD | Within-athlete test-to-test SD | ICC | SD of raw athlete means |
|---|---|---|---|---|
| %HRR at LT | **0.028** | 0.041 | 0.32 | 0.046 |
| %HRR at 4 mmol | **0.036** | 0.030 | 0.60 | 0.045 |
| %HRR at 2 mmol | **0.094** | 0.029 | 0.91 | 0.107 |
| %HRmax at LT | 0.019 | 0.026 | 0.37 | 0.031 |
| %HRmax at 4 mmol | 0.025 | 0.018 | 0.67 | 0.031 |
| %HRmax at 2 mmol | 0.063 | 0.016 | 0.94 | 0.073 |

- At threshold (LT, 4 mmol) the real between-athlete SD is **0.03-0.036 HRR**, so the plan's 0.03
  is right for Z4.
- At the aerobic end (2 mmol, the Z2/Z3 boundary) athletes differ about **3 times more (0.09)**.
  The LT-to-2-mmol gap in HRR is 0.13 ± 0.10 between athletes. A single offset shared by all
  zones understates how much the easy zones differ between athletes.
- The offsets are not random noise. Athletes with a higher VO2max have their thresholds at a
  higher fraction of HRR: r = 0.51 at LT and 0.55 at 2 mmol. The LT and 2-mmol offsets correlate
  only weakly (r = 0.35).
- One test locates an athlete's LT HR only to ±0.04 HRR (within-athlete SD 0.041). Most of the
  spread of single-test LT fractions is test noise and day-to-day state, not a stable trait.

## Longitudinal: repeat-tested kayakers

11 athletes have repeat tests, giving 28 consecutive pairs 1.4-32 months apart (median 6). **One
athlete supplies 13 of the 28 pairs**, so every pooled number here mostly describes that one
athlete. Anonymous IDs K01-K11; the full pair table is in the script's JSON output
(`longitudinal.pair_table`).

| Change between consecutive tests | Pairs | Median | SD | 10th-90th pct |
|---|---|---|---|---|
| VO2max (%) | 28 | -0.4 | 8.2 | -9.4 to +3.4 |
| VO2max (L/min, %) | 28 | -0.2 | 7.8 | -10.6 to +5.1 |
| LT power, 20 W protocol (%) | 26 | -0.3 | 9.9 | -9.6 to +13.8 |
| Peak power (%) | 26 | +0.5 | 7.1 | -7.2 to +10.2 |
| Mass (%) | 27 | 0.0 | 2.7 | -2.5 to +3.1 |
| HRmax (bpm) | 28 | -2.0 | 3.6 | -5 to +4 |
| Baseline HR (bpm) | 28 | -1.0 | 11.1 | -13 to +13 |

Per year, using only pairs at least 6 months apart: VO2max −1.9 ± 13.4 %/yr (14 pairs),
LT power −2.7 ± 12.5 %/yr (12), mass +1.3 ± 5.3 %/yr (13). The size of the change does not
depend on the months between tests (VO2max slope −0.28 ± 0.20 % per month; LT −0.14 ± 0.24) or
on age (all slopes within 1 SE of zero).

Athletes with at least 3 tests spanning at least 1 year (straight-line trend):

| Athlete | Tests | Span (yr) | Age at first test | VO2max %/yr | LT power %/yr | Mass %/yr |
|---|---|---|---|---|---|---|
| K01 | 14 | 9.0 | 17.9 | 0.0 | +3.1 | +0.9 |
| K06 | 3 | 3.0 | 27.4 | -3.2 | -3.6 | +0.8 |
| K07 | 3 | 1.4 | 25.4 | -6.1 | +1.9 | -2.5 |
| K10 | 3 | 2.3 | 17.5 | -10.3 | +4.5 | n/a |

Within a single athlete, all tests (real change plus noise): VO2max SD 4.0 ml/kg/min (about 6%),
LT power 14 W (about 9%), mass 1.8 kg, HRmax 3.1 bpm. K01 shows how large in-season swings are:
LT power rose 32 W in 4 months and then fell 36 W in the next 6, while VO2max stayed within
±3 ml/kg/min.

**Test-retest (less than 3 months apart): 7 pairs from only 2 athletes.**

| Measure | Typical error | CV |
|---|---|---|
| VO2max | 1.6 ml/kg/min | 2.4% |
| VO2max (L/min) | 0.12 L/min | 2.3% |
| LT power | 7.9 W (mean change +7 W) | 4.3% |
| Peak power | 10.0 W (mean change +11 W) | 4.4% |
| HRmax | 2.5 bpm | 1.3% |
| Mass | 1.1 kg | 1.4% |
| LT %HRR | 0.020 | 2.4% |
| Ergometer baseline HR | 7.1 bpm | 11% |

These are upper bounds, because training changes within 3 months are included (the mean power
change is positive).

**What this says about responders, `k_i ~ lognormal(0, 0.35)`:** almost nothing. The adults
here were already trained, so the average change is about zero. The spread of yearly changes
(12-13 %/yr SD) is what you would expect from the 2-4% test noise, magnified by annualising gaps
of 6-12 months, plus season timing. There is no training-load record, so a fast responder cannot
be told apart from an athlete who simply trained more. If the typical yearly gain were around
3%, then lognormal(0, 0.35) would add only about ±1 %/yr of SD between athletes, which 11
athletes (one of them supplying half the pairs) cannot detect. The data **neither supports nor
contradicts** 0.35. It does constrain the sim in other ways: trained adults should not drift
upward every season; in-season LT power should swing by about ±10%, more than VO2max; and mass
should change by about ±2-3% between tests.

## Women (no kayak data): F/M ratios in other sports

One value per athlete; ratio = female mean / male mean.

| Ratio F/M | Rowing (M 126, F 19) | Cycling (M 140, F 32) | Running (M 114, F 65) | Mean of sports |
|---|---|---|---|---|
| VO2max (ml/kg/min) | 0.793 | 0.879 | 0.853 | **0.842** |
| VO2max (L/min) | 0.683 | 0.742 | 0.699 | **0.708** |
| HRmax | 0.994 | 0.979 | 1.003 | **0.992** |
| Mass | 0.859 | 0.850 | 0.815 | **0.841** |
| Height | 0.923 | 0.945 | 0.933 | **0.934** |
| BMI | 1.010 | 0.950 | 0.934 | 0.965 |
| LT power (W) | 0.663 | 0.743 | (speed 0.866) | **0.703** (rowing, cycling) |
| LT W/kg | 0.770 | 0.877 | n/a | **0.824** |
| LT %HRR | 1.033 | 1.026 | 0.994 | **1.018** |
| LT %HRmax | 1.021 | 1.021 | 0.998 | 1.013 |
| LT %VO2max | 0.978 | 1.009 | 0.998 | 0.995 |
| %HRR at 2 / 4 mmol | 1.012 / 1.002 | 1.014 / 1.011 | 1.011 / 1.000 | 1.012 / 1.004 |
| Ergometer baseline HR | 1.058 | 1.074 | 1.014 | 1.049 |
| Haemoglobin | 0.903 | 0.911 | 0.905 | 0.906 |
| Haematocrit | 0.930 | 0.917 | 0.916 | 0.921 |

The female-n-weighted pooled ratios are within 0.01 of these, except LT power (0.80, pulled up
by running speed) and VO2max L/min (0.71). Ages are similar (rowing women 2 years older).

**Recommended:** use the rowing and cycling (ergometer power) ratio of 0.70 for kayak power.
Running speed scales like W/kg, not watts. Applied to the male kayak norms, this gives a
female kayaker of height 1.69 m, mass 63.6 kg, VO2max 49.9 ml/kg/min (3.2 L/min) and LT power
98 W, with the same HRmax formula (female fit 209.9 − 0.70·age) and threshold fractions about
0.015 HRR higher. Keep the male coefficients of variation.

## Juniors: under 19 vs 19 and over (male kayak)

7 athletes under 19 (8 tests, aged 15.8-18.8) against 23 athletes aged 19+ (48 tests). Two
athletes appear in both groups. This is weak.

| Athlete means | Under 19 | 19+ | Difference |
|---|---|---|---|
| Age | 17.4 | 26.0 | −8.6 |
| HRmax | 198.6 | 191.2 | +7.4 (the age formula predicts +5.6) |
| Baseline HR | 76.9 | 70.8 | +6.0 |
| Height (m) | 1.81 | 1.81 | 0 |
| Mass (kg) | 71.3 | 77.0 | −5.7 (×0.93) |
| BMI | 21.8 | 23.5 | −1.7 |
| VO2max (ml/kg/min) | 63.3 | 58.5 | +4.8 |
| VO2max (L/min) | 4.52 | 4.53 | 0 |
| LT power (W) | 129 | 145 | −16 (×0.89) |
| Peak power (W) | 167 | 193 | −26 (×0.87) |
| LT W/kg | 1.80 | 1.85 | −0.04 |
| LT %HRR / %VO2max | 0.828 / 79.9 | 0.829 / 79.3 | 0 |

The juniors are as tall as the adults but about 6 kg lighter, with 11-13% less ergometer power
and the same threshold fractions. Their higher relative VO2max reflects the lighter mass and the
mix of club-level adults in the 19+ group, not better fitness.

## Bloods (athlete means, all sports)

| Group | n | Hb g/dL mean ± SD (10th-90th) | Hct % mean ± SD | Within-athlete SD (Hb / Hct) |
|---|---|---|---|---|
| Men, all sports | 408 | 15.3 ± 0.84 (14.3-16.4) | 44.4 ± 2.3 | 0.62 / 1.8 |
| Women, all sports | 116 | 13.8 ± 0.82 (12.8-14.9) | 40.7 ± 2.4 | 0.61 / 1.8 |
| Male kayakers | 28 | 15.4 ± 0.68 (14.8-16.3) | 45.0 ± 1.6 | 0.70 / 2.3 |

Hb below 13 g/dL: 1 of 408 men and 16 of 116 women (14%); below 12: 0 men and 1 woman. Hb
varies by about 0.6 g/dL from test to test, so an iron or illness flag would need a drop
clearly larger than that (for example more than 1.2 g/dL, two typical errors).

## Recommended sim parameters

All of these are **from user's lab dataset**. They are for male sprint kayakers unless marked,
and are in `data/athlete_norms.json`.

| Parameter | Recommendation | Basis |
|---|---|---|
| `height_m` | N(1.81, 0.06), clip 1.70-1.95 | n=28 athletes |
| `mass_kg` given height | 75.7 + 54.1·(h − 1.81) + N(0, 7.3), clip 60-91; or BMI ~ N(23.1, 2.3) × h² | n=28 |
| `max_hr` | 209 − 0.65·age + N(0, 8.5) | kayak n=28 (208.7 − 0.65·age, SD 8.7); slope from all men n=401 |
| `rest_hr` | **not available from this data.** The 0 W ergometer baseline is N(72, 11) (between-athlete SD 7.6, day-to-day 7.9) and must not be used as a morning resting HR | n=28 |
| `vo2max` | N(59.4, 8.0) ml/kg/min, clip about 45-75; or generate absolute = 0.47 + 0.0533·mass + N(0, 0.65) L/min and divide by mass | n=28 |
| LT power (ergometer) | −35.5 + 38.1·VO2max(L/min) + N(0, 16.3) W; marginal N(140, 32); 1.83 ± 0.31 W/kg | n=26 |
| Power at 2 / 4 mmol | 0.82 ± 0.11 / 1.05 ± 0.09 × LT power | n=26 |
| Peak power (last step) | LT × N(1.333, 0.088) | n=26 |
| LT fraction | %HRmax N(0.892, 0.031); %HRR N(0.83, 0.046) with ergometer baseline (0.85 with rest 55); %VO2max N(0.79, 0.06) | n=28 |
| `hrr_offset_sd` | **0.03** for threshold zones (measured 0.028-0.036); **0.09** for the 2 mmol / easy-zone anchor; tie the offset partly to VO2max (r ≈ 0.5) | 28 athletes, 56 tests |
| Test measurement noise (plan item A) | CV: VO2max 2.4%, LT power 4.3%, peak power 4.4%, HRmax 1.3% (2.5 bpm), mass 1.4% (1.1 kg); LT HR fraction ±0.02 HRR | 7 pairs, 2 athletes: weak |
| Season-to-season variation in trained adults | within-athlete SD VO2max about 6%, LT power about 9%, mass 1.8 kg; median change 0 | 11 athletes |
| Female scaling | VO2max ×0.84, VO2max L/min ×0.71, HRmax ×1.00, mass ×0.84, height ×0.934, LT power ×0.70, LT W/kg ×0.82, LT %HRR ×1.02, Hb ×0.906 | 380 M / 116 F, other sports |
| Junior (< 19) adjustment | mass ×0.93, LT power ×0.89, peak ×0.87, same height, same VO2max L/min, same threshold fractions; HRmax from the age formula | 7 athletes: weak |
| Hb / Hct | men 15.3 ± 0.84 g/dL, 44.4 ± 2.3%; women 13.8 ± 0.82, 40.7 ± 2.4; test-to-test SD 0.6 g/dL | 408 M / 116 F |

### Corrections to earlier notes

- [../realism-plan.md](../realism-plan.md) gives the calibration target "2 mmol at about 88%,
  4 mmol at about 95% of HRmax", taken from research.md. Those numbers used the first stage at or
  above the target, with no interpolation, which reads about half a stage too high. Interpolated
  values are **2 mmol at about 84%** (test median 85%, athlete median 83%) and **4 mmol at about
  92%** (test median 92.6%, athlete median 91.7%). The target should be 84% and 92%, ±3.
- research.md's kayak table (VO2max 62.8, HRmax 190.8, mass 78.0, LT 156 W) is test-level. It
  includes 3 duplicates and the two 2001-02 tests' power. Per athlete: VO2max 59.4 ± 8.0, HRmax
  192.9 ± 9.3, mass 75.7 ± 7.9, LT 140 ± 32 W (20 W protocol only). The "means within 1 SD"
  calibration row should use the athlete-level values.
- research.md says the data holds "no resting heart rate". There is a 0 W baseline HR (72 ± 11),
  but it is not a resting HR.
- The plan's single `gauss(0, 0.03)` zone offset is right at threshold but about 3 times too
  small for the easy zones.

## What this data cannot tell us

- **Women's kayak values.** The F/M ratios come from rowing, cycling and running, and kayaking
  depends more on upper-body power, so the sex gap in kayak power may differ (rowing's 0.66 may
  be closer than cycling's 0.74).
- **True resting HR.** Only a pre-test baseline sitting on the ergometer exists. A morning HR
  for monitoring needs another source.
- **Training response and responders.** There is no training-load record, and only 11 athletes
  were retested (one supplies half the pairs). Detraining, tapering and adaptation rates cannot
  be fitted.
- **Reliable test-retest error.** It rests on 7 pairs from 2 athletes.
- **Juniors under 16 and a proper junior norm.** There are 7 athletes under 19; none is under 15.8.
- **On-water performance.** The data has no race times, so ergometer watts cannot be linked to
  boat speed or K1 times.
- **British club athletes.** This is an Irish lab squad from 2001-2013 that mixes club and
  international levels. Level can only be inferred from the start load, so norms are for this mix.
- **Stage length and LT method.** Neither is recorded in the files. research.md says 3-minute
  stages. "Tlac" averages 3.4 mmol/L, which suggests an individual threshold method, but the
  method is not documented.
- **Anaerobic capacity (W′), strength or 1RM.** The test is incremental only.
- **Anything about illness or injury.** Bloods were taken at the tests, with no health outcomes.
