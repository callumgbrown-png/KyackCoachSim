# British competition structure (plan item F)

Code: [`competition.py`](../competition.py), tests: [`test_competition.py`](../test_competition.py). Not yet wired into
`engine.py`. Each rule is labelled **OFFICIAL** (from a source below), **DERIVED** (a date pattern read from real
calendars) or **GAME** (an assumption). Research was done in November 2026, and the sources were read through WebFetch.
[research/evidence.md](research/evidence.md) items 14, 15 and 17 cover the same sources.

## Sources

| Key | Source |
|---|---|
| ICF | ICF Canoe Sprint Competition Rules 2025, in force 1 Jan 2025. https://www.canoeicf.com/sites/default/files/2025_icf_canoe_sprint_competition_rules_final.pdf |
| YB25 | Paddle UK Canoe Racing Year Book 2025 (sprint handbook, competition rules, T&Cs, MacGregor rules). https://canoeingresults.com/wp-content/uploads/2026/05/2025-Canoe-Racing-Year-Book.pdf |
| SEN25 | Paddle UK Canoe Sprint 2025 Senior Selection Policy (16 Dec 2024). https://paddleuk.org.uk/shared-files/47684/Paddle-UK-Canoe-Sprint-2025-Senior-Selection-Policy-16.12.24.pdf |
| U23_25 | Paddle UK Canoe Sprint 2025 U23 Selection Policy FINAL (16 Dec 2024). https://paddleuk.org.uk/shared-files/47683/Paddle%20UK%20Canoe%20Sprint%202025%20U23%20Selection%20Policy%20FINAL%2016.12.24.pdf |
| JUN25 | Paddle UK Canoe Sprint 2025 Junior Selection Policy FINAL (16 Dec 2024). https://paddleuk.org.uk/wp-content/uploads/shared-files/british-canoeing-central-documents/Paddle-UK-Canoe-Sprint-2025-Junior-Selection-Policy-FINAL-16.12.24.pdf |
| DRAFT26 | 2026 Paddle UK DRAFT Canoe Sprint U23 & Junior Selection Policy (consultation, closed 4 Nov 2025). https://irp.cdn-website.com/5d9261e3/files/uploaded/2026+Paddle+UK+DRAFT+Canoe+Sprint+U23+-+Junior+Selection+Policy+Consultation+30.9.pdf (announced at https://www.paddlescotland.org.uk/consultation-2026-j-u23-sprint-draft-selection-policy) |
| CAL26 | Paddle UK sprint competitions 2026. https://canoesprint.paddleuk.org.uk |
| NCC26 | Norwich CC report on the 11–12 Apr 2026 National Regatta. https://norwichcanoeclub.co.uk/national-regatta-race-report-april-2026/ |
| JDS | Paddle UK JDS Winter Series event 3, HPP, 31 Jan 2026. https://eventsystem.paddleuk.org.uk/Events/31st-january-2026-jds-winter-series-event-3-hpp-13-12-2025/ |
| LWTT | Paddle Scotland Linlithgow Winter Time Trial #5, 19 Mar 2023. https://paddlescotland.org.uk/linlithgow-winter-time-trial-5-19th-mar-2023 |
| WOR | Worcester regional sprint regatta, Sunday 11 June (marked as cancelled). https://paddleuk.org.uk/events/worcester-sprint-regatta-11-06-2023 |

The final 2026 Paddle UK sprint policies and any 2027 policies were not found. The 2025 final policies and the 2026
draft are the latest found.

## The real structure

**ICF progression, 9 lanes (OFFICIAL, ICF).**
- Up to 9 lanes (8.2.3). Heats are held only when entries exceed the lanes (5.1.1), so 1–9 boats race a straight
  final.
- A race needs at least 3 boats (5.1.1).
- Heats are drawn by lot or by world ranking (5.1.2), and their sizes may differ by at most one boat (5.1.3).
- A B final is held only above 18 boats, and a C final only above 36 (5.1.4).
- A semi-final is skipped if every boat would advance (13.4.7). This never applies to the published plans when every
  semi feeds more than one final, so it is not modelled.
- Boats knocked out are ranked by time in the last phase they completed (10.6.6).
- "In the 1000m and 500m races, the interval between the events (heats, semifinals and final) must not be less than
  30 minutes" (ch. 13). No rule was found for 200 m.
- At ICF championships, entries are limited to one boat per nation per event (13.1.3).
- Age (1.4.1/1.4.4/1.4.6): athletes are first eligible in the year of their 15th birthday. The last junior year is
  the year of the 18th birthday, and the last U23 year is the year of the 23rd.

| Boats | System | Heats | Out of the heats | Semis | Out of the semis | Finals |
|---|---|---|---|---|---|---|
| 1–9 | straight | – | – | – | – | A |
| 10–18 | A | 2 | 1–3 → final; 4–7 + best 8th by time → SF | 1 | 1–3 → final | A |
| 19–27 | B | 3 | 1st → FA; 2–7 → SF | 2 | 1–3 → FA; 4–7 + best 8th → FB | A, B |
| 28–36 | C | 4 | 1–6 + 3 best 7ths → SF | 3 | 1–3 → FA; 4–6 → FB | A, B |
| 37–45 | D | 5 | 1–5 + 2 best 6ths → SF | 3 | 1–3 A; 4–6 B; 7–9 C | A, B, C |
| 46–54 | E | 6 | 1–4 + 3 best 5ths → SF | 3 | as D | A, B, C |
| 55–63 | F | 7 | 1–5 + best 6th → SF | 4 | 1–2 + best 3rd → A; other 3rds, 4ths, 2 best 5ths → B; other 5ths, 6ths, 3 best 7ths → C | A, B, C |
| 64–72 | G | 8 | 1–4 + 4 best 5ths → SF | 4 | as F | A, B, C |

**Domestic racing (OFFICIAL, YB25).**
- National regattas are held at the National Water Sports Centre, Holme Pierrepont, Nottingham.
- Racing is split into men and women, then senior and junior (under 18). Each of these is split into **ability classes
  A–D**, which are time bands on the "Standards for Racing" chart. Promotion is by times. Promotion to A needs
  qualifying times at 2 of the 3 distances.
- Distances are 200, 500 and 1000 m. Seniors/U23 race K1 at all three distances, and K2/K4 at 500 and 1000 m.
- The Mini Sprint series is for under-12s.
- Club-hosted regional regattas also exist, for example WOR, which raced 300 m and 800 m in mixed bands.

**Age categories (OFFICIAL, YB25 T&Cs §7).** Categories go by birth year, so in effect by the age on 31 December of the
competition year. For 2025:

| Category | Born |
|---|---|
| U14 | 2011 or later |
| U16 | 2009–10 |
| U18 | 2007–08 |
| Senior | 2001 or earlier |
| Masters O34 | 1981–90 |
| Masters O44 | 1971–80 |
| Masters O54 | 1961–70 |
| Masters O64 | 1960 or earlier |
| Mini Sprint | under 12 on 1 January |

The Year Book prints U23 as born 2002–04. That leaves 19–20-year-olds without a category, so it is treated as a
misprint. The code uses U23 = racing ages 19–23, which matches ICF 1.4.6 and U23_25 §4.

**Calendar.**
- 2025 (YB25), all at Holme Pierrepont:
  - 12–13 Apr: British National Sprint Regatta, with Senior, U23 and Junior selection.
  - 31 May–1 Jun: Open & British Masters National Championships, with U23 and Junior (crew) selection.
  - 12–13 Jul: Open & British National Championships. These are also the senior Worlds selection and the Olympic
    Hopes selection.
  - 5–7 Sep: Inter-Club MacGregor Paddle Challenge.
- 2026 (CAL26):
  - 11–12 Apr: Paddle UK Regatta with selection.
  - 30–31 May: British National Sprint Regatta.
  - 4–5 Jul: Inter-Club MacGregor.
- Winter has no national sprint regattas. Instead there are club and regional time-trial series that run to March
  (LWTT) and the Paddle UK JDS Winter Series for U18s at HPP (JDS: 31 Jan 2026).

**Selection.**
- **Junior 2025 (JUN25 §8.1, §9.1):** for K1/C1, the highest-ranked available athlete at the April regatta goes,
  subject to a performance standard, with up to 2 reserves. Crews are selected at the end-of-May regatta. The Olympic
  Hopes team comes from the July regatta.
- **U23 2025 (U23_25 §5):** individual boats are picked "first past the post" at the end-of-May regatta. The crew pool
  is set in April: up to 10 men's K and 10 women's K.
- **Junior and U23 2026 draft (DRAFT26):** April picks the top 3 in each K1/C1 event, then a race-off at the end of
  May decides. Crews are a coaches' panel decision.
- **Senior 2025 (SEN25 §5.4, §8.4, §9):**
  - The April singles pool counts each athlete's best two placings (1st = 1 point), up to 10 K per sex.
  - Europeans: the April winner goes if they finish top 9 and within 103% of the winner at a World Cup.
  - Worlds: the July regatta winner takes each listed K1 event ("first past the post"). Crews are a coaching decision.
- **Performance standard (all policies, Appendix A):** a % of world-leading time, for example the "ability to achieve
  a B final or better". The panel judges it, and SEN25 calls it "ultimately subjective". The panel also has
  discretion on deselection (medical grounds, form), on exceptional circumstances, and on weather contingencies,
  including a top-3 race-off.

**Club points (OFFICIAL, YB25 MacGregor rules).**
- Places score "First 20 points, second 19 points, third 18 points and so on", provided at least 3 crews race.
- A club counts its best 12 K1, 6 K2 and 3 K4 final results.
- Each promotion of a club paddler since the last MacGregor adds 5 points. Penalty points are deducted.
- Composite (multi-club) crews score nothing.

No national club league or ranking table for ordinary regattas was found.

## What is implemented

- **`build_calendar(season_year)`** gives 52 weeks. Week 1 is the Monday whose Thursday falls in October. A week's
  month is the month of its Thursday, as in `engine.build_calendar`. The phase uses the old engine's month mapping.
  There are 8 meets:

  | When | Meet | Type | Represents |
  |---|---|---|---|
  | 2nd Sat of Nov, last Sat of Jan, 2nd Sat of Mar | Winter Time Trials 1–3 | time_trial, 1 day | LWTT and JDS |
  | 2nd weekend of Apr | Paddle UK Selection Regatta | trials, 2 days, 2 rounds | the April selection regatta |
  | last weekend of May | British National Sprint Regatta | regatta, 2 days | the May national regatta |
  | 2nd Sun of Jun | Regional Sprint Regatta | regatta, 1 day | club regional regattas |
  | 2nd weekend of Jul | British National Championships | national_championships, 2 days | the July Nationals |
  | 1st weekend of Sep | Inter-Club MacGregor Paddle Challenge | regatta, 2 days, MacGregor scoring | the MacGregor |

  The date rules (DERIVED) reproduce the real 2025 and 2026 April and May dates and the 2025 July and September
  dates (tested). Each meet has `represents`, `assumption`, `dates`, `programme` (race day → events),
  `categories`, `points_multiplier` and `scoring`.
- **`progression(n)`** covers systems A–G as in the table above.
- **`run_progression(boats, race_fn, rng, schedule=None, min_boats=1, distance_m=None)`**:
  - Draws the heats, applies the place and best-time rules, and races the finals in the order C, B, A.
  - Ranks every boat once: final A, then B, then C, then semi-finalists by time, then heat boats by time.
  - Non-finishers (time `None`) never qualify.
  - Each round records `start_min`, and each boat's `rest_min` (minutes since the start of its previous race).
    If `race_fn` takes a third argument, it receives that list.
  - The default timetable is heats at 0, semis at 120 min and finals at 240 min (GAME). `FINALS_NEXT_DAY` puts the
    finals on day 2. Gaps under 30 min raise an error.
- **`category_for(age, sex, date)`** takes either a birth date (exact) or an integer *racing age*, meaning the age
  reached on 31 December of the race's calendar year. It returns the domestic group and code (e.g. `GU18`, `WU23`,
  `MOK`), the selection category (Junior/U23/Senior), all categories the athlete is eligible for, and the masters
  band.
- **`select_team(results, policy)`** takes results as `{(category, event): [round1, round2]}`.
  - Scoring can be `low_points` (the sum of placings, as in the SEN25 pool), `best_place` or `last_round` (first past
    the post).
  - Options: places, reserves, best-N rounds counted, must race every round, and an optional time standard per event.
  - Presets: `GAME_POLICY` (2 places, 2 rounds, low points, ties go to the better round-2 place),
    `REAL_SENIOR_WORLDS_2025`, `REAL_JUNIOR_2025` and `REAL_JUNIOR_U23_2026_DRAFT`.
- **Points:** `POINTS`/`PRIZES`/`game_points` are kept as GAME assumptions, with championships ×2 and no points at
  trials or time trials. `macgregor_points` and `macgregor_club_scores` implement the real MacGregor rule.

## Where the game differs from reality

- **Places:** the game sends 2 boats per event per category. The ICF allows one boat per nation per event, and the
  real policies select one (plus reserves) or a pool.
- **Format:** the game holds one weekend of trials with all events raced twice. In reality the April regatta covers
  singles only, and crews and final seats are decided later: U23 at the end of May, junior crews at the end of May,
  and senior Worlds in July.
- **Not implementable:**
  - Panel discretion: crew combinations, deselection, exceptional circumstances.
  - Weather-adjusted performance standards against world-leading time. `standard_s` is a crude stand-in.
  - World Cup results feeding the Europeans pick.
- **Racing:** ability classes A–D and masters racing are not raced. The game has one class per category. The time
  trials are K1 1000 m because the real distances were not verified.
- **Progression details:** semi-final allocation is a serpentine draw by heat place and time; the ICF uses fixed
  allocation tables. Ties without times are settled by a seeded draw. The game races fields of 1–2 boats, although
  the ICF needs at least 3 (`min_boats` can be set to 3). British regattas set their own progression, so applying
  the ICF tables to them is an assumption.
- **Timetable:** the default timetable (2 h between rounds, races 6 min apart) is a GAME assumption that respects the
  ICF 30-minute minimum.

## Rules text for the AI coaches' prompt (≤ 1,000 characters; `competition.RULES_TEXT`)

> Competition (British pattern, 52 weekly turns from early October). Winter: three K1 1000 m time trials (Nov, Jan,
> Mar), no points. 2nd weekend of April: Paddle UK Selection Regatta, two rounds (Sat, Sun) in every event; per event
> and category (Junior U18, U23, Senior) the 2 crews with the lowest sum of placings make the national team. Then:
> British National Sprint Regatta (end of May, 2 days), a regional regatta (June, 1 day), British National
> Championships (2nd weekend of July, points x2) and the Inter-Club MacGregor Paddle Challenge (early September; club
> points 20-19-18..., best 12 K1, 6 K2, 3 K4 results). Racing follows ICF 9-lane rules: up to 9 boats a straight
> final; 10-18 two heats (1st-3rd to final, 4th-7th + fastest 8th to a semi, its top 3 to the final); 19-27 three
> heats, two semis, A and B finals. Rounds are 2 h apart, finals 4 h after heats. Regatta points 12-10-8-7-5-4-3-2-1.
> Category = age on 31 Dec.

## Engine integration (for whoever wires it in)

1. Replace `CALENDAR`/`MEETS` with `build_calendar(start_year + season - 1)`. Race on the weeks that have `events`, and
   use `programme` to split day 1 and day 2 loads.
2. Replace `_race_event` with `run_progression(field, race_fn, self.rng("draw", ...))`. Here `race_fn` wraps
   `_round` and returns `(boat, time or None)`. Use `rest_min` for W′ recovery.
3. Trials: race the event twice (once per day), then call `select_team({(category, event): [r1, r2]}, GAME_POLICY)`.
   Get each crew's category from `category_for` using its oldest member's racing age (assumption).
4. Award `game_points(place, meet["points_multiplier"])`. At the MacGregor, use `macgregor_club_scores` instead.
