# What is still unrealistic

The written list required by "done means" in [realism-plan.md](realism-plan.md). It covers section 5
of the plan, everything the module agents flagged in their docs, and the areas in `REALISM_PROMPT.md`
that nobody has built. Written on 30 Nov 2026 for branch `realism`, before integration: the modules
listed are standalone, so until they are wired in, the engine still shows exact skills and uses the old
skill-based race formula.

Each item says what is wrong now and what data would fix it. "Available" means the data exist and only
need work. "Needs collecting" means no published source was found.

## Integration problems (fix before or during wiring)

These are inconsistencies between the modules, not gaps in the evidence.

| Problem | Now | Fix |
|---|---|---|
| Three week-1 rules | `engine.py`: first Monday of October (5 Oct 2026). `life.py`: Monday of the week holding 1 October (28 Sep 2026). `competition.py`: Monday of the week whose Thursday is in October (28 Sep 2026, but 4 Oct 2027). Exam weeks and meets would land in different weeks | Pick one rule (the ISO-style rule in `competition.py` matches the race dates it was tested on) and use it in all three |
| Three training-phase mappings | `engine.py` by week number; `competition.PHASE_BY_MONTH` (old engine months); `health.PHASE_BY_MONTH` (Matzka-style periods) | One phase source. Phases matter less once `adaptation.py` removes `PHASE_GAIN` |
| Starting load | `START_LOAD` 100 (engine), 140 (adaptation), 55 (monitoring) TRIMP/day | One value, or start every athlete at equilibrium with their habitual week |
| Starting capacities vs ceilings | `athletes.py` draws capacities from the lab norms; `adaptation.py` sets ceilings and floors around them, so athletes do not start at equilibrium. The sRPE-vs-performance correlation drops from about 0.5 to 0.2-0.35 with the real adaptation model | Start from `adaptation.initial_capacities` at each athlete's habitual dose, or warm up a few seasons before week 1 |
| Responder factor owner | Resolved in code (`adaptation.new_traits` draws `k`; `athletes.py` calls it), but [measurement.md](measurement.md) still lists the old lognormal 0.35 draw | Update the doc |
| Two injury and two illness models | `training.injury_risk` and the engine's illness rule still run; `health.py` replaces both | Delete the old rules when `health.py` is wired in |
| Elite times | `physiology.ELITE_TIMES` copies `engine.BOATS`, which are not the Paddle UK world-leading times (K1 1000 men 207.0 vs 204.00 s; women's K1 1000 ratio 1.121 vs 1.145) | Available: refit `physiology` to the Paddle UK senior, U23 and junior times (evidence.md item 17) |
| Ergometer times used for on-water calibration | `engine.SPREAD` and `athletes.CLUB_FRAC` were tuned to Wang & Zhao 2023, which are ergometer times | Use only the relative gaps, and calibrate on-water spread to regatta results (see "British club athletes") |
| Lactate zone mapping | `adaptation.zone_split` maps toolkit zones to Matzka's 3 zones using the superseded 88 % / 95 % HRmax lactate figures | Available: redo the mapping with 84 % / 92 % (athlete-data.md) |
| Unlabelled constants | 74 of 315 rows in [constants.md](constants.md), 57 in `engine.py` | Label them, or replace them at integration |

## Physiology and race speed (item B)

| Item | Now | Data that would fix it |
|---|---|---|
| No kayak CP or W′ data | cp and W′ are fitted to elite race times and one 30 s power value. Clingeleffer et al. 1994 show CP can be found from two tests but print no values in the abstract | The full Clingeleffer paper, or 3-4 maximal ergometer trials (90-1200 s) from club and elite paddlers. Needs collecting |
| Ergometer watts vs boat speed | The drag constants absorb the conversion; nothing links lab watts to on-water times | Paired ergometer tests and on-water time trials for the same athletes. Needs collecting |
| 200 m energy share too low | Model 52 % anaerobic at 200 m (men) vs 63-71 % published; ordering correct | Full Nakagaki 2008 and Byrnes & Kearney 1997 papers, or accumulated-oxygen-deficit data from kayakers |
| Body mass and drag | +1 % drag per kg above 85 kg is assumed | Towing-tank or on-water drag measurements at different displacements |
| Women | No female kayak lab data. Women's capacities are fitted to race times; W/M cp is 0.59, while other sports give 0.70 for ergometer power | Female kayak lab tests (incremental test, sprint power, strength) |
| Conditions | Tailwind, headwind and chop are single drag multipliers fitted to invented time factors; no lane-by-lane wind, water temperature or depth | Regatta results with wind speed and direction per race (for example Holme Pierrepont timing data) |
| Pacing, stroke rate, wash riding | Every race is one maximal effort; no pacing strategy, stroke rate, distance per stroke, starts or wash | Race split times (100 m or 250 m splits) and stroke-rate data from regattas |
| Crew boats | K2 and K4 drag constants come from one time each; women's K4 is 4.6 % higher only because of the BOATS table | Crew race times at more distances (K2 and K4 world-leading times by distance) |

## Adaptation (item C)

| Item | Now | Data that would fix it |
|---|---|---|
| Individual response curves | Responder spread (CV 0.53) comes from HERITAGE: sedentary adults on a bike, and the spread includes test error. The user's lab data cannot detect responders (no training logs; one athlete supplies half the retest pairs) | Longitudinal kayak squad data: repeated tests plus full training logs over 2+ seasons. Needs collecting |
| No VO2 or threshold state | cp is mapped to power at VO2max. The −11.3 % VO2max loss and the −11 % threshold-power loss after detraining are not reproduced | Detraining data with power at threshold and VO2max for the same athletes (García-Pallarés 2009 has some; a kayak study with more points would help) |
| W′, fmax and technique dynamics | Their detraining speeds are multiples of cp's (1×, 1.5×, 3×) and their gain rates equal cp's | Kayak strength-detraining and sprint-power training studies. Needs collecting |
| Taper | Fitted to a general taper size (Mujika & Padilla 2003, mostly swimming, running and cycling). No kayak taper study was found | Any kayak taper study with performance outcomes |
| Strength transfer | Kristiansen's +7.6 % 1RM block did not beat the maintenance group; the model gives −1.4 % at 200 m, a clean effect | Larger controlled strength studies in paddlers |
| Age effects | Youth gain factor, maturation and ageing are assumptions | Junior data across ages (for example Saal et al. 2022: 915 German talent-programme paddlers aged 12-16, partly read), ideally longitudinal, and masters results |
| Season spread | Season improvement CV is only 0.12 (athletes return to a level they already had) | Season-to-season test data for juniors with training logs |
| Dose mapping | How minutes in each zone feed each capacity (`DOSE`, `DOSE_MIX`, `stimulus`) is invented | Intervention studies that compare zone distributions in paddlers |
| Body mass | Mass never changes with training or growth after generation | Repeated body-composition data for juniors and seniors |
| Fitness-fatigue | One race-day mask (8.5 %) and one ATL time constant per athlete | Individual fitness-fatigue fits from daily load and frequent performance tests |

## Health (item D)

| Item | Now | Data that would fix it |
|---|---|---|
| Time lost per injury | Not reported by Gao. `training.INJURY_WEEKS` averages about 2.9 weeks; the old monthly game averaged about 10.8. The user must choose | Toohey et al. 2019 full paper (Australian national squad, 3 years), or club injury logs with days lost. Needs collecting |
| Injury population | Gao et al. 2025: Chinese provincial-level adolescents (about 16 y), retrospective self-report over 12 months, training 28-39 h/week. The per-hour rate is applied to a 12 h/week British programme; at that volume only about 40 % are injured per year, not Gao's 53.9 % | A prospective injury study of British or European club and junior paddlers with exposure hours |
| Load-injury relationship | No kayak study links TRIMP, monotony or load spikes to injury. All multipliers, niggle rates and the niggle share (60 %) are assumptions | Prospective kayak data with daily load and injury dates. Needs collecting |
| Illness | Foster 1998 gives the strain formula but no threshold or rate. Base rate, winter and exam effects are assumptions | Illness logs with training load from a paddling squad |
| Injury clustering | Gao implies about 1.5 injuries per athlete-year but 46 % never injured; the fragility spread reproduces only part of that | The same Gao data per athlete, or another dataset with repeat injuries (Toohey: 49 % had a subsequent injury) |
| Injury types and severity | Only the site is modelled; no type, severity or recurrence; no growth-related injuries in juniors | Injury studies with diagnoses (Toohey 2019 full text) |
| Senior shoulder injuries | Toohey reports more shoulder injuries in seniors; not applied | Available: Toohey 2019 abstract (apply after reading the full paper) |
| Restrictions | Allowed modes per injury site are assumptions; the engine cannot tell upper-body from lower-body gym work | Physiotherapy return-to-paddling protocols; a gym-exercise model |
| Sleep, welfare, safeguarding | Not modelled. No limits on junior training hours | Paddle UK safeguarding and junior training guidance |

## Life and availability (item E)

| Item | Now | Data that would fix it |
|---|---|---|
| Roles and timetables | Who is at school, university or work, and which slots are closed, are assumptions | Club membership and attendance records |
| Compliance | 90 % baseline, trust and fatigue effects are assumptions; trust never changes | Attendance logs against planned sessions, with wellness data |
| Exams after 2027 | Later years reuse the 2027 dates | Official timetables as they are published |
| University exams | Week blocks are assumptions | University calendars |
| Daylight, water access, travel | Not modelled: no winter darkness, frozen or flooded water, or travel time to regattas | Club records; regatta travel costs |
| Leaving the club | No drop-out when athletes go to university or work; only retirement from age 32 | Club membership turnover data |

## Measurement (item A)

| Item | Now | Data that would fix it |
|---|---|---|
| Resting heart rate | The lab data have only a pre-test baseline on the ergometer (72 ± 11 bpm). Morning resting HR is assumed (55 / 58 bpm) | Morning HR records from paddlers |
| Test-retest error | Lab test-retest CVs rest on 7 pairs from 2 athletes | A proper reliability study of ergometer and time-trial tests in paddlers |
| Growth | Age at peak height velocity, sitting-height ratio and the growth curve are unverified | Growth data for British juniors (sitting height and stature by age) |
| Lab data scope | An Irish lab squad from 2001-2013, men only, mixed club and international level, no one under 15.8, stage length and LT method not recorded, no W′ or 1RM | Female and junior kayak lab tests with documented protocols |
| Gym tests | Bench pull per watt of fmax (0.125 kg/W) and the women's press/pull ratio are assumptions | Paired gym tests and sprint power tests |
| Session RPE | RPE does not add effort for gym and sprint work, where heart rate understates load | Session RPE and HR from the same gym and sprint sessions |
| Wellness | The check-in model (how fatigue, soreness, stress, sleep and mood respond, and how reticent athletes hide problems) is invented and unlabelled | Wellness questionnaires collected alongside load, illness and injury |
| Lab tests | No lab test (step test, VO2max) is offered to the coach yet | Not a data gap: a design decision |

## Competition (item F)

| Item | Now | Data that would fix it |
|---|---|---|
| Ability classes A-D | Not modelled. The game has one class per category; no promotion | Available: Paddle UK Year Book "Standards for Racing" chart (evidence.md item 15) |
| Masters racing | Categories exist; not raced | Available: Year Book |
| Places per event | The game sends 2 boats per event per category (the user's rule); the ICF allows 1 per nation, and real policies pick 1 plus reserves or a pool | A rules decision, not data |
| Selection format | One weekend, every event twice. Real selection runs across April, May and July, crews are picked by a panel, and standards are weather-adjusted % of world-leading time | The final 2026 and 2027 Paddle UK policies (not found) |
| Panel discretion | Not implementable: deselection, crew combinations, exceptional circumstances | None; stays a known gap |
| Winter time trials | Distance assumed K1 1000 m | Results of the JDS Winter Series and regional time trials |
| Progression details | Semi allocation by serpentine draw instead of ICF fixed tables; fields of 1-2 boats race; British regattas set their own progression | ICF allocation tables (available); regatta progression sheets |
| Events | No C boats, K2 or K4 at 200 or 1000 m | Available: Year Book event lists |
| International racing | No racing against other nations after selection | International results (ICF) |
| Points and prizes | Regatta points and prize money are invented; the real MacGregor scoring is available | None needed; keep labelled |

## Crews (item G, not built)

| Item | Now | Data that would fix it |
|---|---|---|
| Cohesion | Per exact crew, never decays, no pairwise structure | Seat-racing or crew-testing results from clubs or squads. Needs collecting |
| Seat roles | No stroke, middle or bow seats; no crew timing | Crew-boat testing data with seat orders |
| Boat and paddle fit | Not modelled | Equipment data; probably stays a game assumption |

## Technique, psychology and the coach

| Item | Now | Data that would fix it |
|---|---|---|
| Technique as one number | One efficiency value (0.85-1.0) per athlete; no stroke rate, distance per stroke or boat control | Stroke-by-stroke data (rate, distance per stroke, boat speed) from instrumented boats |
| Psychology | Morale is invented and affects race speed by up to about 7 %; no anxiety, confidence, motivation or burnout | Longitudinal questionnaires (for example a validated coach-athlete relationship scale) linked to attendance and results. Needs collecting |
| Coach-athlete relationship | Trust is a hidden number that never changes | Same as above |
| Coaching staff | No coaches with their own skills, hours or athlete ratios | Club staffing data |

## Club, economy and weather

| Item | Now | Data that would fix it |
|---|---|---|
| Money | Sponsor income, running costs, upgrades, grants and prizes are invented. The entry fee is 30 per seat; the real 2025 fee was £40 per competitor | British club accounts; Paddle UK fees (available: Year Book) |
| Facilities | The "boats" facility adds up to about 1.6 % to the race score with no evidence | Equipment effect studies; probably stays a game assumption |
| Volunteers, membership, fundraising | Not modelled | Club records |
| Weather | Conditions are drawn per meet with a 70 % forecast; no seasonal pattern | Met Office records for the regatta venues |

## British club athletes

| Item | Now | Data that would fix it |
|---|---|---|
| Norms for British club paddlers | Capacities are scaled from elite profiles with an assumed club fraction tuned to an ergometer ratio | Available: national regatta results by ability class (canoeingresults.com) give on-water time distributions. A lab dataset of British club paddlers needs collecting |
| Study populations | The studies are small (7-14 per group) and mostly German, Spanish, Danish, Australian and Chinese squads | Larger, British data, ideally from Paddle UK's own testing |

## What the simulator can and cannot claim

It can match published group averages and ranges: weekly volume, intensity split, detraining and
strength-block changes, taper size, injury rates per hour, exam dates and ICF progression. It cannot
reproduce real individuals: individual response curves, injury susceptibility, psychology and technique
are all invented around those averages.
