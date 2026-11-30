"""Athletes' lives outside the club: school, university or work timetables, exam weeks and whether a
planned session actually happens. Item E of docs/realism-plan.md. Not wired into the engine yet.

Every function is pure and deterministic given the random.Random passed in. Standard library only.

A life is a plain dict:
    {"role": "school" | "uni" | "work",
     "slots": 7 x [am, pm] booleans (True = the athlete is free to train in that slot),
     "exam_weeks": set of season week numbers}

What the coach sees: the whole life dict (a real coach knows an athlete's timetable and exam dates),
through coach_view(). Trust is hidden: it is an argument to done_matrix() and never stored here.

Constant labels: 'official: <source>' for exam dates, 'game assumption' for everything else.
Sources are listed in docs/research/evidence.md (item 16) and docs/health-and-life.md.
"""
import datetime as dt

DAYS = 7
AM, PM = 0, 1
SLOTS_PER_DAY = 2            # matches training.SESSIONS_PER_DAY (session i -> slot i)
WEEKDAYS = range(5)          # Mon-Fri
WEEKEND = (5, 6)

# ---- calendar -----------------------------------------------------------------------------------

# game assumption: the 2026-27 season is the default (the season the evidence check covers).
DEFAULT_SEASON_YEAR = 2026
SEASON_WEEKS = 52


def season_start(year=DEFAULT_SEASON_YEAR):
    """Monday of week 1: the Monday of the week that holds 1 October of `year` (game rule: the season
    starts in the first week of October)."""
    first = dt.date(year, 10, 1)
    return first - dt.timedelta(days=first.weekday())


def week_monday(week, start=None):
    """Date of the Monday of season week `week` (1-based). `start` is a date or a season year."""
    start = _start(start)
    return start + dt.timedelta(days=7 * (week - 1))


def week_of(day, start=None):
    """Season week number (1-based, may be < 1 or > 52 outside the season) that holds date `day`."""
    return (day - _start(start)).days // 7 + 1


def week_month(week, start=None):
    """Calendar month (1-12) of a season week, using the month that holds its Thursday (ISO rule,
    the same rule engine.build_calendar uses)."""
    return (week_monday(week, start) + dt.timedelta(days=3)).month


def _start(start):
    if start is None:
        return season_start()
    if isinstance(start, int):
        return season_start(start)
    return start


# game assumption: respiratory-illness season. 1.0 in meteorological winter (Dec-Feb), 0.5 in
# November and March, 0 otherwise. Used as the `winter` term of health.illness_chance.
WINTER_BY_MONTH = {12: 1.0, 1: 1.0, 2: 1.0, 11: 0.5, 3: 0.5}


def winter_factor(week, start=None):
    return WINTER_BY_MONTH.get(week_month(week, start), 0.0)


# ---- exams --------------------------------------------------------------------------------------

# official: Ofqual, "What you need to know before your exams" (2026): GCSE, AS and A level exams
#   7 May-23 June 2026, contingency day 24 June 2026.
# official: JCQ Key Dates June 2027: first exam 10 May 2027, last GCE exam 22 June, contingency day
#   23 June 2027.
# official: SQA 2026 22 April-2 June 2026; Qualifications Scotland 2027 timetable 26 April-3 June 2027.
# The window runs to the contingency day where one is published.
SCHOOL_EXAMS = {
    ("ewni", 2026): (dt.date(2026, 5, 7), dt.date(2026, 6, 24)),
    ("ewni", 2027): (dt.date(2027, 5, 10), dt.date(2027, 6, 23)),
    ("scotland", 2026): (dt.date(2026, 4, 22), dt.date(2026, 6, 2)),
    ("scotland", 2027): (dt.date(2027, 4, 26), dt.date(2027, 6, 3)),
}
# game assumption: for years with no published timetable, reuse the 2027 month/day window.
SCHOOL_EXAMS_FALLBACK = {"ewni": ((5, 10), (6, 23)), "scotland": ((4, 26), (6, 3))}


def school_exam_window(exam_year, region="ewni"):
    """(first day, last day) of the summer school exam block in calendar year `exam_year`."""
    got = SCHOOL_EXAMS.get((region, exam_year))
    if got:
        return got
    (m1, d1), (m2, d2) = SCHOOL_EXAMS_FALLBACK[region]
    return dt.date(exam_year, m1, d1), dt.date(exam_year, m2, d2)


def weeks_overlapping(first, last, start=None):
    """Season weeks (1-52) that contain at least one day of [first, last]."""
    a, b = week_of(first, start), week_of(last, start)
    return {w for w in range(a, b + 1) if 1 <= w <= SEASON_WEEKS}


# game assumption: UK university exams are a January block of 2 weeks starting in the 2nd or 3rd
# week of January, and a summer block of 3 weeks starting between the 2nd week of May and the 1st
# week of June (no single official timetable exists; it varies by university).
UNI_JANUARY_WEEKS = 2
UNI_SUMMER_WEEKS = 3


def exam_weeks(rng, role, start=None, region="ewni"):
    """Exam weeks for one athlete in the season that starts at `start` (a date or season year).
    The summer exams fall in the calendar year after the season starts."""
    start = _start(start)
    exam_year = start.year + 1 if start.month >= 9 else start.year
    if role == "school":
        return weeks_overlapping(*school_exam_window(exam_year, region), start)
    if role == "uni":
        jan = week_of(dt.date(exam_year, 1, 8), start) + rng.randint(0, 1)
        may = week_of(dt.date(exam_year, 5, 8), start) + rng.randint(0, 3)
        weeks = set(range(jan, jan + UNI_JANUARY_WEEKS)) | set(range(may, may + UNI_SUMMER_WEEKS))
        return {w for w in weeks if 1 <= w <= SEASON_WEEKS}
    return set()


# ---- roles and timetables -----------------------------------------------------------------------

# game assumptions: age at the start of the season decides the role. 16-17 school (sixth form);
# 18: half still at school (Year 13 / S6), otherwise like 19-22; 19-22: 75% university, else work;
# 23 and over: work.
SCHOOL_AT_18 = 0.5
UNI_19_22 = 0.75

# game assumptions: chance that a slot is closed (busy). School and work close every weekday
# morning; university lectures close each weekday morning with p = 0.6. Evenings are mostly open.
# A weekend part-time job closes one random weekend slot with the given chance.
CLOSED = {
    #          weekday am  weekday pm  weekend job
    "school": (1.0,        0.10,       0.30),
    "uni":    (0.6,        0.15,       0.40),
    "work":   (1.0,        0.10,       0.25),
}


def role_for_age(rng, age):
    if age <= 17:
        return "school"
    if age == 18 and rng.random() < SCHOOL_AT_18:
        return "school"
    if age <= 22:
        return "uni" if rng.random() < UNI_19_22 else "work"
    return "work"


def make_life(rng, age, start=None, region="ewni"):
    """Generate one athlete's life for a season. Draws from rng in a fixed order."""
    role = role_for_age(rng, age)
    am_closed, pm_closed, weekend_job = CLOSED[role]
    slots = [[True, True] for _ in range(DAYS)]
    for d in WEEKDAYS:
        if rng.random() < am_closed:
            slots[d][AM] = False
        if rng.random() < pm_closed:
            slots[d][PM] = False
    if rng.random() < weekend_job:
        slots[rng.choice(WEEKEND)][rng.choice((AM, PM))] = False
    return {"role": role, "slots": slots, "exam_weeks": exam_weeks(rng, role, start, region)}


def coach_view(life):
    """What the coach sees: the timetable is not hidden. (Trust is never part of a life.)"""
    return {"role": life["role"], "slots": [list(s) for s in life["slots"]],
            "exam_weeks": sorted(life["exam_weeks"])}


# ---- compliance ---------------------------------------------------------------------------------

# game assumptions. p(done) for a session in an open slot:
#   BASE_COMPLIANCE + TRUST_SLOPE * (trust - TRUST_PIVOT) / 40 - FATIGUE_SLOPE * max(0, fatigue - 40) / 60
#   then x EXAM_COMPLIANCE in an exam week, clamped to [P_MIN, P_MAX].
# trust and fatigue are on 0-100 scales (monitoring.check_in uses 60 as the trust pivot; fatigue is
# training.fatigue_index). Baseline: about 90% of sessions done by a neutral, fresh athlete.
BASE_COMPLIANCE = 0.90
TRUST_PIVOT = 60.0
TRUST_SLOPE = 0.06           # trust 100 -> 0.96, trust 20 -> 0.84
FATIGUE_SLOPE = 0.20         # fatigue 100 -> 20 points lower
EXAM_COMPLIANCE = 0.80       # exam weeks: 20% fewer sessions done
P_MIN, P_MAX = 0.02, 0.99


def compliance(trust, fatigue, exam_week):
    """Chance that a session in an open slot is done."""
    p = (BASE_COMPLIANCE + TRUST_SLOPE * (trust - TRUST_PIVOT) / 40
         - FATIGUE_SLOPE * max(0.0, fatigue - 40) / 60)
    if exam_week:
        p *= EXAM_COMPLIANCE
    return min(P_MAX, max(P_MIN, p))


def place_sessions(life, day, n_sessions):
    """Which slot each of the day's sessions uses (None = no free slot, so missed).

    Session i is planned for slot i (one session: the morning). A session whose slot is closed moves
    to the other slot that day if that slot is open and no other session is planned there;
    otherwise it is missed.
    """
    slots = life["slots"][day]
    placed, used = [], set()
    for i in range(n_sessions):
        if slots[i] and i not in used:
            placed.append(i)
            used.add(i)
        else:
            placed.append(None)
    for i in range(n_sessions):
        if placed[i] is None:
            other = 1 - i
            planned_there = other < n_sessions
            if slots[other] and other not in used and not planned_there:
                placed[i] = other
                used.add(other)
    return placed


def done_matrix(rng, life, week, plan_week, trust, fatigue):
    """The 7 x 2 matrix training.simulate_week takes as `done`.

    plan_week: a cleaned plan ({"week": [...]}) or its 7-day list of workout-name lists.
    Entries with no planned session are False. One rng.random() is drawn per planned session, in
    day then session order, whatever the slot outcome, so the stream does not depend on the timetable.
    """
    days = plan_week["week"] if isinstance(plan_week, dict) else plan_week
    p = compliance(trust, fatigue, week in life["exam_weeks"])
    out = []
    for d in range(DAYS):
        names = list(days[d])[:SLOTS_PER_DAY]
        placed = place_sessions(life, d, len(names))
        row = [False] * SLOTS_PER_DAY
        for i in range(len(names)):
            u = rng.random()
            row[i] = placed[i] is not None and u < p
        out.append(tuple(row))
    return tuple(out)
