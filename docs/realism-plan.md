# Plan for making the simulator as realistic as possible

Written by a planning agent from this repository's docs and research notes. Citations refer to
[research.md](research.md); "fetch" means the source is named but not yet read. Verified figures are in
[research/evidence.md](research/evidence.md) and [research/athlete-data.md](research/athlete-data.md).

## Status (30 Nov 2026)

**Built.** The weekly engine (Phase 0) is done and merged on `main`. On branch `realism`, six items are
built as modules with their own tests and docs. **Stage 1 integration is done:** items A-E are wired into
`engine.py` (see [engine.md](engine.md)). Athletes have hidden physiology and start at equilibrium; the
training actually done drives adaptation; attendance follows timetables, exams, trust and fatigue; health
comes from `health.py`; races are timed by `physiology.race_time`; coaches and bots see measurements only
and can order tests. The rules text and the bots were rewritten for this; `test_sim.py` is being updated.
Item F (`competition.py`) is not wired in.

| Item | Module | Doc | Plan phase |
|---|---|---|---|
| A measurement (what the coach sees) | `athletes.py`, `monitoring.py` | [measurement.md](measurement.md) | 3 |
| B physiology (CP, W′, fmax, drag) | `physiology.py` | [physiology.md](physiology.md) | 2 |
| C adaptation (dose-response, responders, taper) | `adaptation.py` | [adaptation.md](adaptation.md) | 2 |
| D health (injury, niggles, illness, return ramp) | `health.py` | [health-and-life.md](health-and-life.md) | 4 |
| E life (school, university, work, exams, compliance) | `life.py` | [health-and-life.md](health-and-life.md) | 4 |
| F competition (calendar, ICF progression, selection) | `competition.py` | [competition.md](competition.md) | 5 |

**First checks after stage 1** (demo games, `balanced` bot as the baseline; not calibration):

| Check | Result |
|---|---|
| Maximum load all season beats `balanced` | 2 of 10 games |
| No taper beats `balanced` | 0 of 10 games |
| Mirror check | 6 of 10 games, mean gap -5 points |
| 100-seed mirror check | pending |
| Bot training volume | about 6.6-7.1 h per athlete-week over the whole season (juniors, off-season and missed sessions included) |
| Health per club per season | about 2-4 injuries and 7-9 illnesses |
| Winning men's K1 500 | about 100-105 s on most seeds (up to about 112 s in a headwind or chop); the best starting senior man does about 99-103 s fully rested on flat water |
| Largest prompt | about 19,900 characters (seeds 5, 11, 1 and 7) against the 20,000 target |

**Still to do.**
1. Calibration harness (Phase 1): `calibrate.py` and `calibration.md` (neither written yet). Each module has
   checked its own rows (see the table below); the whole game has not been checked yet. `STANDARD` and
   `PHYSIO_POTENTIAL` were set by eye and need it most.
2. Competition (stage 2 integration): ICF heats and semi-finals with rest between rounds through
   `competition.py`, and the British calendar. One week-1 rule for the engine, `life.py` and
   `competition.py`.
3. Crews (item G, Phase 6): pairwise crew cohesion, decay and seat roles. Not started.
4. Docs: keep the module pages in step with the engine (line numbers and examples in
   [training.md](training.md) date from before stage 1).
5. Final suites: the 1000-seed fairness and exploit tests.
6. The first real AI match.
7. The blind review of 10 simulated athlete seasons by a real coach.

Every constant is now listed with its label in [constants.md](constants.md). 60 of 308 have no label,
43 of them in `engine.py`. The written list of what is still unrealistic is
[still-unrealistic.md](still-unrealistic.md).

### Changes the module agents made to the spec, and why

- **Smooth power cap (physiology).** The spec's hard cap `min(cp + W′/t, fmax)` makes every elite
  200 m limited by fmax alone. Then +1.4 % fmax gives −0.46 % time (Pickett's band is 0.15-0.45 %), and
  cp and W′ have no effect at 200 m. A smooth minimum `(P_cp^-2 + fmax^-2)^(-1/2)` gives −0.26 % and lets
  all three capacities matter. It also keeps fmax near the measured Wingate peak power.
- **Target-level adaptation (adaptation).** Under the spec's rule, any dose above maintenance drives every
  athlete to the ceiling, so 2 and 3 gym sessions a week end at the same strength. Each capacity now moves
  towards a dose-dependent target `floor + (ceiling − floor)(1 − e^(−k·d/D0))`. Maintenance then depends on
  the athlete's level, a partial dose gives a partial fade, and rest decays towards an untrained floor, not
  zero. The responder factor `k` scales both rate and effective dose; on rate alone the spread vanished.
- **Injury normaliser (health).** `training.injury_risk` multiplies Gao's base rate by load, fragility and
  niggle factors without renormalising, so the squad drifted to about 1.28 per 1000 h. `health.py`
  divides by the mean multiplier over the reference programme, so a reference squad hits Gao's per-hour
  rates. Lighter programmes then fall below Gao and heavier ones rise above it.
- **Women's capacity ratio (measurement).** The lab data suggest women's power is 0.70 × men's (rowing and
  cycling). The fitted elite profiles give a W/M cp ratio of 0.59. Forcing 0.70 would make women's K1
  times about 5 % too fast relative to men (published W/M 1.12-1.16), so the race-time fit was kept. The
  difference is unresolved: there are no female kayak lab data.

## Biggest gaps, most damaging first

1. **Coaches see the hidden truth.** Observations show exact skills, fatigue and load tolerance.
   Real coaches infer them from logs, heart rate, effort ratings and tests. *(Built in item A; wired in.)*
2. **The body follows the calendar.** Skill gains are multiplied by a time-of-year factor, so the
   same session builds less endurance in summer. Detraining is a flat guess. *(Built in item C.)*
3. **Race speed is not physiology.** A linear formula on a weighted skill score; no energy systems,
   body mass or strength link. The boats facility alone is worth up to 4%, while the smallest
   important change in race time is 0.3% (Pickett 2018). *(Built in item B.)*
4. **Health is generic.** Illness depends only on winter or monotony; injury multipliers drift above
   the published base rate; no warning niggles; no return-to-training ramp. *(Built in item D.)*
5. **The competition is not British.** Invented points and prizes, no age categories, one-day trials.
   *(Built in item F.)*
6. **Athletes have no lives.** No school, exams, work or missed sessions. *(Built in item E.)*
7. **Crews.** Cohesion is per exact crew, never decays, no seat order.
8. Club economy and weather matter little.

## Work, in order

**Phase 0: weekly engine.** Rebuild training, injuries and racing around 7-day turns; fix the review
findings; update the rules text, bots and tests. Done when a 2-season weekly demo runs, replay is
exact and a 300-seed mirror test shows no seat bias. *(Done, on `main`.)*

**Phase 1: calibration harness.** `calibrate.py` with a reference bot (about 12 h a week, intensity
85/10/5, 5.6-8.7 water sessions; Matzka 2022) run over 200 seeds, written to `docs/calibration.md`.
Extended in every later phase. *(In progress.)*

**Phase 2: physiology.** Replace the four skills with capacities: aerobic power (critical power),
anaerobic capacity (W′), peak force linked to 1RM, technique efficiency and body mass. Race power
`P(t) = CP + W′/t` (changed: smooth cap at fmax, see Status); boat speed from cubic drag; time solved by
bisection; drag constants fitted to elite times. Adaptation per capacity with a hidden per-athlete
responsiveness (responders and non-responders); no time-of-year factor. Fit detraining to
García-Pallarés 2009, strength gains to Kristiansen 2023 (corrected: within-group changes, no
significant difference from the maintenance group, see evidence.md item 4), tapering to Mujika & Padilla
2003 for the size and Bosquet 2007 for the design (corrected: Bosquet gives effect sizes, not
percentages, see evidence.md item 6). *(Built: items B and C.)*

**Phase 3: what the coach sees** (can run alongside Phase 2). Wire in `monitoring.py`: session log
(planned vs done, minutes, session RPE, TRIMP measured from realistic heart-rate error), wellness
check-ins, morning heart rate, coach's technique rating, and tests as a decision (time trials and
gym tests with noise). Remove exact skills. Bots must use the same measurements. *(Built: item A. Wired
in at stage 1; exact skills are gone.)*

**Phase 4: health and availability.** Renormalise injury risk so a reference programme hits the
Gao 2025 rates; niggles that warn before injuries; site-specific restrictions and a 50-75-100%
return ramp; illness from training strain (Foster 1998: formulas confirmed, no numeric threshold, so
the illness curve is a game assumption); school, university or work schedules and UK exam weeks in May
and June (2027: 10 May-23 Jun in England, Wales and Northern Ireland; 26 Apr-3 Jun in Scotland);
session compliance linked to trust and fatigue. *(Built: items D and E.)*

**Phase 5: British competition.** 52-week calendar; ICF lane progression for 9 lanes (read: ICF 2025
rules, systems A-G); two-day meets with recovery between rounds; trials in two rounds with 2 places per
event for junior, U23 and senior (read: Paddle UK 2025 final policies and the 2026 draft; no final 2026
or 2027 policy found). Points and prizes stay labelled assumptions; the real MacGregor club scoring is
also available. *(Built: item F.)*

**Phase 6: crews and economy.** Pairwise crew cohesion that decays about 2% a week; seat roles.
*(Not started.)*

**Final:** 1000-seed fairness and exploit suite, then the first real AI match (1 season, 52 calls each).

## Calibration targets

Corrected on 30 Nov 2026 from the verified evidence. Each change is marked inline. "Module check" is
where a standalone module has already tested the row; the whole game has not been calibrated yet.

| Output | Target (source) | Pass if | Module check |
|---|---|---|---|
| Men's K1 500 by age | **On water:** world-leading times junior 99.79, U23 98.40, senior 95.96 s (Paddle UK 2025, evidence.md item 17). Wang & Zhao's junior 125.9 ± 3.9, U23 122.9 ± 3.6, elite 115.7 ± 2.3 s are **ergometer** times: use them only for a simulated ergometer test or as relative gaps (junior to U23 −2.4 %, U23 to elite −5.9 %) (corrected: ergometer times, see evidence.md item 1) | mean within 1 SD; spread 0.5-2x | Not yet. `physiology` is fitted to `engine.BOATS` (K1 500 men 97.0 s), not to these times |
| Men's K1 1000 | On water: 214.10 / 209.84 / 204.00 s (Paddle UK). Wang & Zhao's 247.2 / 244.0 / 230.9 s are ergometer times (corrected, as above) | same | Not yet (BOATS: 207.0 s) |
| Men's K1 200 | On water: 35.82 / 34.69 / 34.01 s (Paddle UK) (added: Wang & Zhao has no 200 m) | same | Not yet (BOATS: 34.5 s) |
| Women | W/M time ratio senior K1 200 1.145, 500 1.122, 1000 1.145; U23 1.126-1.162; junior 1.125-1.153 (added: Paddle UK 2025, evidence.md item 17) | ratio to men within ±2% of published | Fitted exactly to `engine.BOATS`, whose ratios are K1 200 1.145, K1 500 1.124 and K1 1000 1.121. K1 1000 is 2.1 % below the published 1.145, just outside the band |
| Season 1500 m time trial | about −4 % paired, not significant (p = 0.35); −6 % is the unpaired group means as n fell from 11 to 8 (corrected: Matzka, see evidence.md item 2) | −2 to −7 % (corrected from −4 to −8 %) | −4.00 % men, −4.14 % women (adaptation) |
| Weekly hours, intensity split | 12.3 ± 1.8 h; 85/10/5 by heart rate. The split depends on the method: 91/6/3 by heart rate vs 73/20/7 by race pace (added: Matzka Sports Med Open) | measured zones within ±5 points | Reference week 11.9 h, 86.6/9.2/4.2 (adaptation) |
| Injury | 0.90 per 1000 h (women 1.02, men 0.74); 53.9 % of kayakers injured per year (corrected: 53.6 % is kayak and canoe together; Gao, see evidence.md item 7). Gao's athletes trained about 28-39 h/week, so at 12 h/week the per-hour rate implies only about 40 % injured: both cannot be matched (added: exposure-hours caveat) | per-hour rates within ±20%; share against the exposure-consistent 39.5 % | 0.858 / 0.747 / 0.970 per 1000 h; 38.3 % injured (health) |
| 5-week detraining | Power at VO2max −7.9 / −3.9 % (rest / reduced); VO2max −11.3 / −5.6 % (corrected: "peak power" is power at VO2max; the model has no VO2 state, so only the power row is checked) | within ±2 points | −7.90 / −3.90 % (adaptation) |
| Strength block | +7.6 % 1RM in 6 weeks; 200 m −1.1 %. Within-group changes only: the maintenance group got +1.4 % / −0.2 % and the groups did not differ significantly (corrected: Kristiansen's caveat, see evidence.md item 4) | 1RM +5-10%; 200 m change per 1.4 % strength 0.15-0.45 % (Pickett) | +7.60 % 1RM, −1.42 % 200 m, elasticity 0.26 % (adaptation) |
| Taper | about +3 % (usual range 0.5-6 %) after about 2 weeks with volume cut 41-60 %, intensity and frequency kept (corrected: the % is from Mujika & Padilla 2003; Bosquet 2007 gives effect sizes, 0.59 for a 2-week taper, see evidence.md item 6). No kayak taper study found | +1-4% | +2.50 % (adaptation; 2 weeks of rest gives +1.44 %) |
| Energy shares | 200 > 500 > 1000 anaerobic. Nakagaki 2008 (ergometer, abstract only): 71 / 43 / 26 %. Byrnes & Kearney 1997: 63 / 38 / 18 %. The model gives 52 / 32 / 17 % for men, 48 / 30 / 16 % for women: the ordering holds, but the 200 m share is low (added: energy-share gap) | ordering holds | Passes the ordering only (physiology) |
| Physiology | Athlete-level lab means: VO2max 59.4 ± 8.0 mL/kg/min, HRmax 192.9 ± 9.3 bpm, mass 75.7 ± 7.9 kg, LT power 140 ± 32 W (corrected: research.md's 62.8 / 190.8 / 78.0 were test-level and included duplicates, see athlete-data.md) | means within 1 SD | Drawn from these norms (athletes) |
| Lactate vs heart rate | 2 mmol/L at about 84 %, 4 mmol/L at about 92 % of max heart rate (corrected from 88 % / 95 %: the old figures used the first stage above the target with no interpolation, see athlete-data.md) | within ±3 points | Not yet. `adaptation`'s 3-zone mapping still rests on the old 88 / 95 % |
| Individual HR-zone offset | Between-athlete SD about 0.09 HRR in the easy zones (2 mmol/L) and about 0.03 at threshold (LT, 4 mmol/L) (added: one 0.03 offset for all zones is about 3 times too small in easy zones, see athlete-data.md) | SDs within ±0.01 | Drawn with these SDs (athletes) |
| Responder spread | Coefficient of variation of the training gain about 0.53 (HERITAGE 384 ± 202 mL, n = 720; sedentary adults, includes test error, so an upper bound) (added: Bouchard & Rankinen 2001, see evidence.md item 11) | CV 0.40-0.60 | 0.526 (adaptation) |
| Fairness | mirrored seats, 1000 paired seat-swapped seeds | 50 ± 3% | Not yet |
| Exploits | always rest, maximum load, sprint only | lose to reference in 90% of seeds | Health only: maximum load gives 10× the injuries; always rest gives none |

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
averages and ranges, not real individuals. The full list, with the data that would fix each item, is in
[still-unrealistic.md](still-unrealistic.md).

**Done means:** every calibration row passes; every constant is labelled as published, official
rule or game assumption ([constants.md](constants.md): 60 unlabelled so far); leak, replay, fairness and
exploit tests pass; the toolkit formulas match the toolkit exactly; a real coach reviews 10 random
simulated athlete seasons blind and finds them plausible; and a written list of what is still
unrealistic ([still-unrealistic.md](still-unrealistic.md)).
