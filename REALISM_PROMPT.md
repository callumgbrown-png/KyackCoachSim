# Realism prompt

Copy everything below the line into Claude Code or Codex, opened in the `kayak` folder.

---

You are improving an existing sprint kayak club management simulation (Python, standard library only).
Two AI coaches (Claude and Codex) each run a club against rule-based clubs. Make it as realistic as
possible. Read all the code and run the tests before changing anything.

**Keep these rules**
- No transfers. Squads change only through retirement, drop-out and each club's own youth academy.
- Men's and women's events, with separate national team trials and 2 boat places per event.
- Coaches write structured workouts (warm-up, sets, reps, work, rest, zone) and a weekly plan for each athlete.
- Load comes from Banister TRIMP (HR reserve; separate male and female weightings).
- Both AI coaches get the same rulebook, the same kind of information and the same starting strength.
- Hidden values (potential, injury proneness, random seed) never reach a coach.
- A given seed and decision log must replay exactly.

**Method**
- For every number you add or change, say whether it comes from a published source (cite it), from
  official competition rules or results (cite them), or is a game assumption. Never invent a source.
- Check current ICF canoe sprint rules and the national governing body's selection policy before
  modelling racing or trials. Ask me which country and which season year to model.
- Make one area at a time, each with tests, then rerun the balance matches.

**Areas to improve, in priority order**
1. Athletes: individual resting and maximum HR, body mass, height, sex- and age-specific physiology,
   puberty and maturation, training age, and aerobic and anaerobic capacity behind each event's speed.
2. Training load: fit different fitness and fatigue time constants per athlete; add session RPE load for
   gym and sprint work, where heart rate understates it; time of day, two-a-days and recovery between
   sessions; a daily calendar, not a repeated week.
3. Monitoring: coaches see only what real coaches see (training logs, HR, RPE, wellness check-ins, time
   trial results, erg and gym tests), with measurement error, never exact skill numbers.
4. Health: injury types with their own causes, return-to-training progressions, illness, sleep, school and
   work exams, growth-related injuries in juniors, athlete welfare and safeguarding limits for juniors.
5. Technique and boats: stroke rate and distance per stroke, wash riding rules, crew seat order (stroke,
   2, 3, 4), crew timing, boat and paddle fit, water temperature, wind direction by lane.
6. Racing: official progression systems, race timetables with real gaps between rounds, pacing strategy per
   athlete, age categories (U16, U18, U23, senior, masters), photo finishes and boat control.
7. Selection: multi-stage trials, discretionary selection with published criteria, crew boat testing,
   athletes choosing which events to accept, then international regattas against other nations.
8. Club life: volunteers, coaching staff with their own skills and hours, coach-to-athlete ratios, water
   access and winter daylight limits, grants, fundraising, travel and accommodation costs, members
   leaving for university or work.
9. Calibration: compare simulated race times, training volumes, weekly TRIMP and injury rates with
   published ranges, and show the comparison in a report. Say plainly where no good data exists.

**Done means** all tests pass, seat fairness is checked over at least 1,000 matches, no single simple
strategy wins every match, the report page shows each athlete's plan and load history, and you give me a
list of what is still unrealistic.
