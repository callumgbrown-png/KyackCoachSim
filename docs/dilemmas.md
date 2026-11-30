# Dilemmas, camps and press statements (`dilemmas.py`)

Added so the AI coaches face real decisions with trade-offs each week, not only training numbers.
All numbers are game assumptions.

## Dilemma cards

- In a week without a meet, there are cards with chance `CHANCE` (0.55), in the same weeks for every
  club. `dilemmas.draw` deals three different cards (`HANDS`), so no two AI coaches get the same one;
  the dealing order rotates and the five rivals share those three cards. No club gets a kind again
  until it has had `COOLDOWN` (7) other cards. The deal uses only the seed, season and week. Clubs
  dealt the same kind get the athlete in the same squad slot.
- Because coaches now face different cards, one can have an easier week than another. The rotation
  spreads this out but does not guarantee equal luck over a season.
- The card is in the observation as `dilemma` (`card`, `text`, `options`, `default`). Hidden facts
  (whether a sore shoulder is real) are never shown.
- The coach answers `"dilemma": "<option>"` in the same week's decision. `World.step` draws the card
  again and calls `dilemmas.apply` before training. A missing or unknown answer takes the default.
- Effects are stored on the athlete as `effects` (`rest`, `load` factor, `no_saturday`, `camp`)
  with a first and last week (`World.week_index`), read in `World._training` and `World._adapt`,
  and pruned each week.

| Card | When | Options and effects |
|---|---|---|
| rest_request | any week | grant: rest the week, trust +8, morale +5, clears a niggle; easy: half volume, trust +3; refuse: trust -6, morale -4 |
| exam_stress | athletes at school or uni | agree: 60% volume for 3 weeks, trust +6, morale +3; refuse: trust -8 |
| sponsor_deal | 1-3 weeks before a meet | accept: +2,500 now, enter at least 14 boats at the next meet or repay 3,000 and lose 3 reputation |
| media_day | any week | accept: reputation +4, +600, no Saturday sessions for anyone |
| camp_offer | weeks 14-30 | all / seniors (19+) / juniors (18 and under) / none: 350 per athlete, 2 weeks with every timetable slot open, no exam effect, dose x1.10, trust +2, morale +4; refused if the club cannot pay |
| race_up | juniors aged 17 or under | yes: volume x1.15 for 4 weeks, morale +6, trust +5; no: morale -5, trust -3 |
| sore_shoulder | 1-3 weeks before a meet | real 60% of the time (a niggle). scan: 300, news tells the truth; rest: rest the week, clears it, trust +2; push_on: trust -2 |
| boat_damage | any week | repair: 900; share: 80% volume for 2 weeks, morale -2 |
| lake_closed | any week | hire: 700; gym: 75% volume this week; push: morale -5, trust -2 |
| extra_sessions | any week | all_in: x1.2 for 3 weeks; measured: x1.08 for 3 weeks; no: morale -4 |
| parents_worry | any week | agree: juniors lose Saturdays for 3 weeks, trust +6; meet: 300; refuse: junior trust -6, reputation -2 |
| squad_fund | any week | pay: 1,000; half: 500; refuse: morale -4, trust -2 |
| coach_course | any week | send: 800, 85% volume this week then x1.06 for 6 weeks; skip: nothing |
| open_day | any week | whole squad or juniors lose Saturday for money and reputation; decline: reputation -1 |
| squad_row | any week | back the athlete, back the squad, or team talks at 90% volume |
| virus_scare | any week | isolate, cancel group sessions, pay 400 for tests, or ignore (half the time it spreads) |

A paid option the club cannot afford falls back to the card's free default (`COSTS`). Granting a
week off within `PRECEDENT_WEEKS` (8) of the last one costs everyone else 3 morale.

Trust is hidden (`athletes.TRUST`, bounds 15-95) and sets how many planned sessions an athlete does
(`life.compliance`). Before dilemmas it never changed; now it moves with these choices.

Rule-based clubs answer from `bots.DILEMMA_CHOICES` by personality (camps only with money to spare).

## Press statements

`"press"` (up to `engine.PRESS_LIMIT` = 160 characters, non-printing characters removed) is published
to every club the next week as `press_last_week` (club codes in the prompt). Rule-based clubs stay
silent. The weekly report shows each AI's statement and dilemma choice.

## Checks

Tests: `DilemmaTests` in `test_sim.py`. The earlier 12-seed "no answer is a free win" check was run on the
seven original cards and has not been repeated for this version.
