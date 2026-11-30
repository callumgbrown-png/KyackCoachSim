# Code review findings

**Fixed in the weekly version:** 1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, the facility news limit and
the trailing-space workout names in 17. **Still open:** 3 (documented in the rules; a return-to-training ramp is
planned), 9 (judge coaches over many matches), 15, 16 and the Windows timeout point in 17.
A 300-season mirror test of the weekly version gave Claude 157 vs Codex 143, mean gap 7.8 points
(standard error 8.5): no measurable seat bias.

From a read-only review of the monthly version. Line numbers may drift; search for the function.
Items already fixed before the review finished are left out.

## Correctness

1. **Valid replies rejected** (`coaches.extract_json`). A reply with only `entries`, `upgrades` or
   `reasoning` and no `plans` or `workouts` is rejected, although the rules say to send only what
   changed. Two rejections stop the match. (Very deeply nested JSON raises `RecursionError`, but that
   is a subclass of `RuntimeError`, so `ai_decide` does catch it and retries.) Fix: accept any of the
   decision keys and cap reply length.
2. **Injury countdown off by one** (`World._training`, `World._entries`, `_view_athlete`). Training
   decrements `injured` before entries are checked, so an athlete the observation still shows as
   unavailable can race. An injury in this turn's training also rejects an entry the coach could not
   know was invalid. Fix: one explicit rule for when the countdown moves.
3. **Return from injury** (`training.simulate_block`, `injury_risk`). After three zero weeks the
   baseline floor of 150 makes a normal week read as a 2.5x spike, about 10% monthly injury risk.
   Plausible, but undocumented. Fix: document it or add a return-to-training ramp.
4. **Same tolerance for men and women** (`training.tolerance`). Banister's female coefficients give
   women 6-19% more TRIMP per minute depending on zone (13-17% for the default workouts), so identical plans overload women more.

## Fairness between the AI seats

5. **Ties favour Claude.** Equal rounded race times and equal season totals are broken by dictionary
   order, where Claude comes first. Fix: a seeded random tie-break.
6. **Free retry.** When one coach fails, both coaches are asked again on resume, so the coach that
   answered gets a second try. Fix: keep the successful answer and retry only the failed seat.
7. **Scouting leak.** The same random offset is used at every scouting level, so two readings at
   different levels reveal the exact hidden potential.
8. **Club names reveal the rival** ("Claude's Otters", "Codex Kingfishers"). Symmetric, but needless.
9. Mirror test: balanced bot in both seats over 300 seeds gave 152 vs 148 wins, no measurable bias.
   One match is mostly luck (standard deviation of the points gap about 300), so judge coaches over
   many paired, seat-swapped matches.

## Rules text that does not match the engine

10. Morale affects race speed (up to about 7%) but the rules never mention it or what changes it.
11. The skill-gain description is incomplete: Z5 gives the most endurance per minute, Z6 gives some
    strength, and gym and drills ignore the zone for skill gains.
12. The forecast is said to be right 70% of the time; it is about 77.5% (the random fallback can
    also be right).
13. The 150 baseline floor, value clamps and the 4-week turn are not fully explained.

## Model weaknesses

14. Gym zone changes TRIMP but not strength gain, so low-zone gym work is best.
15. Entering every possible boat is always right; the entry fee is negligible.
16. One repeated week per month; race fatigue is discarded next turn; races add little load;
    illness ignores load; detraining may be steep.
17. Minor: unlimited "unknown facility" news lines; workout names cut to 30 characters can end in a
    space; on Windows a timed-out CLI may leave a child process running.

Exploit check: always resting, maximum load every day, identical days and sprint-only plans all
scored far below the balanced bot, so the injury and illness rules block the obvious exploits.
