# Plan for making the simulator as realistic as possible

Written by a planning agent from this repository's docs and research notes. Citations refer to
[research.md](research.md); "fetch" means the source is named but not yet read.

## Biggest gaps, most damaging first

1. **Coaches see the hidden truth.** Observations show exact skills, fatigue and load tolerance.
   Real coaches infer them from logs, heart rate, effort ratings and tests.
2. **The body follows the calendar.** Skill gains are multiplied by a time-of-year factor, so the
   same session builds less endurance in summer. Detraining is a flat guess.
3. **Race speed is not physiology.** A linear formula on a weighted skill score; no energy systems,
   body mass or strength link. The boats facility alone is worth up to 4%, while the smallest
   important change in race time is 0.3% (Pickett 2018).
4. **Health is generic.** Illness depends only on winter or monotony; injury multipliers drift above
   the published base rate; no warning niggles; no return-to-training ramp.
5. **The competition is not British.** Invented points and prizes, no age categories, one-day trials.
6. **Athletes have no lives.** No school, exams, work or missed sessions.
7. **Crews.** Cohesion is per exact crew, never decays, no seat order.
8. Club economy and weather matter little.

## Work, in order

**Phase 0: weekly engine.** Rebuild training, injuries and racing around 7-day turns; fix the review
findings; update the rules text, bots and tests. Done when a 2-season weekly demo runs, replay is
exact and a 300-seed mirror test shows no seat bias.

**Phase 1: calibration harness.** `calibrate.py` with a reference bot (about 12 h a week, intensity
85/10/5, 5.6-8.7 water sessions; Matzka 2022) run over 200 seeds, written to `docs/calibration.md`.
Extended in every later phase.

**Phase 2: physiology.** Replace the four skills with capacities: aerobic power (critical power),
anaerobic capacity (W′), peak force linked to 1RM, technique efficiency and body mass. Race power
`P(t) = CP + W′/t`; boat speed from cubic drag; time solved by bisection; drag constants fitted to
elite times. Adaptation per capacity with a hidden per-athlete responsiveness (responders and
non-responders); no time-of-year factor. Fit detraining to García-Pallarés 2009, strength gains to
Kristiansen 2023, tapering to Bosquet 2007 (fetch).

**Phase 3: what the coach sees** (can run alongside Phase 2). Wire in `monitoring.py`: session log
(planned vs done, minutes, session RPE, TRIMP measured from realistic heart-rate error), wellness
check-ins, morning heart rate, coach's technique rating, and tests as a decision (time trials and
gym tests with noise). Remove exact skills. Bots must use the same measurements.

**Phase 4: health and availability.** Renormalise injury risk so a reference programme hits the
Gao 2025 rates; niggles that warn before injuries; site-specific restrictions and a 50-75-100%
return ramp; illness from training strain (Foster 1998, fetch); school, university or work
schedules and UK exam weeks in May and June; session compliance linked to trust and fatigue.

**Phase 5: British competition.** 52-week calendar; ICF lane progression for 9 lanes (fetch the
rules); two-day meets with recovery between rounds; trials in two rounds with 2 places per event for
junior, U23 and senior (fetch current Paddle UK policies). Points and prizes stay labelled assumptions.

**Phase 6: crews and economy.** Pairwise crew cohesion that decays about 2% a week; seat roles.

**Final:** 1000-seed fairness and exploit suite, then the first real AI match (1 season, 52 calls each).

## Calibration targets

| Output | Target (source) | Pass if |
|---|---|---|
| Men's K1 500 by age | junior 125.9 ± 3.9, U23 122.9 ± 3.6, elite 115.7 ± 2.3 s (Wang & Zhao) | mean within 1 SD; spread 0.5-2x |
| Men's K1 1000 | 247.2 / 244.0 / 230.9 s | same |
| Women | not collected yet | ratio to men within ±2% of published |
| Season 1500 m time trial | about -6% (Matzka) | -4 to -8% |
| Weekly hours, intensity split | 12.3 ± 1.8 h; 85/10/5 | measured zones within ±5 points |
| Injury | 0.90 per 1000 h (women 1.02, men 0.74); 53.6% per year | within ±20% |
| 5-week detraining | VO2max -11.3 / -5.6%; peak power -7.9 / -3.9% | within ±2 points |
| Strength block | +7.6% 1RM in 6 weeks; 200 m -1.1% | 1RM +5-10% |
| Taper | +2-3% (Bosquet) | +1-4% |
| Energy shares | 200 > 500 > 1000 anaerobic | ordering holds |
| Physiology | VO2max, max heart rate, mass (Zenodo kayak data) | means within 1 SD |
| Lactate vs heart rate | 2 mmol/L at about 88%, 4 mmol/L at about 95% of max heart rate | within ±3 points |
| Fairness | mirrored seats, 1000 paired seat-swapped seeds | 50 ± 3% |
| Exploits | always rest, maximum load, sprint only | lose to reference in 90% of seeds |

## Cost

Each AI turn is a command line call. Two weekly seasons are 104 calls per AI, roughly 0.6 million
input tokens each. Keep the prompt under about 20,000 characters (enforce with a test), let plans
persist, send only the last 4 weeks in detail, and consider one-season matches. If cost matters, cut
crews and economy first, then lane wind, then the U23 category.

## What cannot be made realistic without real athlete data

Individual training-response curves, the true load-injury relationship (no kayak TRIMP-injury study
was found), time lost per injury, norms for women and British club athletes, psychology and the
coach-athlete relationship, and technique as a single number. The studies are small (9-14
athletes) and mostly German, Spanish and Chinese squads. The simulator can match published group
averages and ranges, not real individuals.

**Done means:** every calibration row passes; every constant is labelled as published, official
rule or game assumption; leak, replay, fairness and exploit tests pass; the toolkit formulas match
the toolkit exactly; a real coach reviews 10 random simulated athlete seasons blind and finds them
plausible; and a written list of what is still unrealistic.
