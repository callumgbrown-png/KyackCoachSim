# Dilemmas, camps and press statements (`dilemmas.py`)

Added so the AI coaches face real decisions with trade-offs each week, not only training numbers.
All numbers are game assumptions.

## Dilemma cards

- In a week without a meet, `dilemmas.draw` gives a card with chance `CHANCE` (0.45). The draw uses
  only the seed, season and week, and picks the athlete by squad slot using age and timetable role,
  so every club gets the same card about the same slot.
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

Trust is hidden (`athletes.TRUST`, bounds 15-95) and sets how many planned sessions an athlete does
(`life.compliance`). Before dilemmas it never changed; now it moves with these choices.

Rule-based clubs answer from `bots.DILEMMA_CHOICES` by personality (camps only with money to spare).

## Press statements

`"press"` (up to `engine.PRESS_LIMIT` = 160 characters, non-printing characters removed) is published
to every club the next week as `press_last_week` (club codes in the prompt). Rule-based clubs stay
silent. The weekly report shows each AI's statement and dilemma choice.

## Checks

On 12 demo seeds with the balanced bot as baseline, always taking the first option, always the last
option, or always accepting camps, sponsors and TV won 7, 5 and 8 of 12 (mirror: 7 of 12), so no
answer is a free win. Tests: `DilemmaTests` in `test_sim.py`.
