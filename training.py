"""Structured workouts, TRIMP, the fitness-fatigue model and injury risk. One turn is one week.

TRIMP is Banister's heart-rate training impulse:  minutes x HRR x a x e^(b x HRR),
where HRR is the fraction of heart-rate reserve (a, b differ for men and women).
Daily load feeds two running averages: CTL "fitness" (42-day) and ATL "fatigue" (7-day);
form TSB = CTL - ATL.

Sources (see docs/research.md):
- TRIMP formula, the zone 1-5 HR-reserve bands and the 1.25 / 1.5 load-trend levels come from
  the author's Kayak Coaching Toolkit.
- Base injury rates per 1000 training hours and injury sites: Gao et al. 2025 (elite adolescent
  flat-water kayakers, self-reported, training exposure only).
- Everything else here is a game assumption.
"""
import math

# Zones 1-5 are the toolkit's %HR-reserve bands (50-60 ... 90-100%), taken at mid-band.
# Zone 6 (sprints) is not heart-rate led; for load only it is counted as a mid zone 5 effort.
ZONES = {1: 0.55, 2: 0.65, 3: 0.75, 4: 0.85, 5: 0.95, 6: 0.95}
ZONE_NAMES = {1: "recovery", 2: "aerobic base", 3: "tempo", 4: "threshold", 5: "VO2max", 6: "sprint"}
MAX_REP_MIN = {1: 150, 2: 120, 3: 60, 4: 30, 5: 8, 6: 2}          # longest single rep per zone
REST_HRR = 0.50
BANISTER = {"M": (0.64, 1.92), "W": (0.86, 1.67)}
MODES = ("water", "drills", "gym")
MAX_SESSION_MIN = 180
MAX_SETS = 8
MAX_WORKOUTS = 16
SESSIONS_PER_DAY = 2
LOAD_RANGE = (0.3, 1.4)
CTL_DAYS, ATL_DAYS = 42, 7
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
BASELINE_FLOOR = 150.0       # weekly TRIMP floor for the load-trend baseline

# Weekly minutes of useful work that make one full "dose" for each skill (game assumption).
DOSE = {"endurance": 130, "sprint": 10, "technique": 82, "strength": 58}
# Gym skill stimulus by zone: heavier gym work builds more strength (game assumption).
GYM_ZONE = {1: 0.45, 2: 0.7, 3: 1.0, 4: 1.15}

# Gao et al. 2025, kayak athletes: injuries per 1000 training hours, male 0.74, female 1.02.
INJURY_PER_1000H = {"M": 0.74, "W": 1.02}
# Gao et al. 2025, share of kayak injuries by site (male / female); the remainder is "other".
INJURY_SITES = {
    "M": {"lower back": 27.1, "shoulder": 20.8, "knee": 14.6, "wrist": 8.0},
    "W": {"lower back": 18.9, "shoulder": 15.6, "wrist": 12.2, "knee": 7.0},
}
OTHER_SITES = ("elbow", "neck", "ribs", "upper back")
# Time lost was not reported in the studies found, so injury length is an assumption (weeks: weight).
INJURY_WEEKS = {1: 30, 2: 25, 3: 17, 4: 12, 6: 10, 8: 6}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _number(v, lo, hi, default):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return default
    try:
        if not math.isfinite(v):
            return default
    except OverflowError:   # an integer too big to be a float
        return default
    return clamp(v, lo, hi)


def clean_workout(w):
    """Validate one untrusted workout definition. Returns a safe copy or None."""
    if not isinstance(w, dict) or not isinstance(w.get("mode"), str) or w["mode"] not in MODES:
        return None
    sets = []
    for s in w.get("sets") if isinstance(w.get("sets"), list) else []:
        if not isinstance(s, dict):
            continue
        zone = int(_number(s.get("zone"), 1, 6, 2))
        if w["mode"] == "gym":
            zone = min(zone, 4)
        elif w["mode"] == "drills":
            zone = min(zone, 3)
        sets.append({"reps": int(_number(s.get("reps"), 1, 40, 1)),
                     "work_min": round(_number(s.get("work_min"), 0.1, MAX_REP_MIN[zone], 1), 2),
                     "rest_min": round(_number(s.get("rest_min"), 0, 15, 0), 2), "zone": zone})
    if not sets:
        return None
    out = {"mode": w["mode"], "warmup_min": round(_number(w.get("warmup_min"), 0, 40, 0), 1),
           "sets": sets[:MAX_SETS], "cooldown_min": round(_number(w.get("cooldown_min"), 0, 30, 0), 1)}
    return out if duration(out) <= MAX_SESSION_MIN else None


def duration(w):
    return w["warmup_min"] + w["cooldown_min"] + sum(
        s["reps"] * s["work_min"] + (s["reps"] - 1) * s["rest_min"] for s in w["sets"])


def banister_classic_trimp(duration_min, hrr_fraction, sex_weighting="male"):
    """From the author's Kayak Coaching Toolkit: duration x HRR x A x exp(B x HRR)."""
    a, b = BANISTER["W" if str(sex_weighting).lower().startswith("f") else "M"]
    return duration_min * hrr_fraction * a * math.exp(b * hrr_fraction)


def trimp_rate(hrr, gender):
    return banister_classic_trimp(1.0, hrr, "female" if gender == "W" else "male")


def trimp(w, gender):
    total = (w["warmup_min"] + w["cooldown_min"]) * trimp_rate(ZONES[1], gender)
    for s in w["sets"]:
        total += s["reps"] * s["work_min"] * trimp_rate(ZONES[s["zone"]], gender)
        total += (s["reps"] - 1) * s["rest_min"] * trimp_rate(REST_HRR, gender)
    return total


def mean_hrr(w):
    """Time-weighted heart-rate reserve fraction for a whole session."""
    minutes = w["warmup_min"] + w["cooldown_min"]
    weighted = minutes * ZONES[1]
    for s in w["sets"]:
        work, rest = s["reps"] * s["work_min"], (s["reps"] - 1) * s["rest_min"]
        minutes += work + rest
        weighted += work * ZONES[s["zone"]] + rest * REST_HRR
    return weighted / minutes if minutes else 0.0


def stimulus(w):
    """Useful work minutes per skill from one session."""
    got = {k: 0.0 for k in DOSE}
    easy = w["warmup_min"] + w["cooldown_min"]
    if w["mode"] != "gym":
        got["endurance"] += easy * 0.4
        got["technique"] += easy * 0.3
    for s in w["sets"]:
        minutes, zone = s["reps"] * s["work_min"], s["zone"]
        if w["mode"] == "gym":
            got["strength"] += minutes * GYM_ZONE[zone]
        elif w["mode"] == "drills":
            got["technique"] += minutes * 1.6
            got["endurance"] += minutes * 0.3
        else:
            got["endurance"] += minutes * {1: 0.5, 2: 1.0, 3: 1.2, 4: 1.5, 5: 1.6, 6: 0.1}[zone]
            got["technique"] += minutes * {1: 0.6, 2: 0.55, 3: 0.45, 4: 0.35, 5: 0.25, 6: 0.8}[zone]
            got["sprint"] += minutes * {1: 0, 2: 0, 3: 0, 4: 0.1, 5: 0.5, 6: 1.6}[zone]
            got["strength"] += minutes * (0.5 if zone == 6 else 0.05)
    return got


# The same session gives women about 14% more TRIMP than men (Banister's coefficients), so
# tolerance is scaled by the same ratio at a typical aerobic intensity.
SEX_LOAD = {"M": 1.0, "W": trimp_rate(0.65, "W") / trimp_rate(0.65, "M")}


def tolerance(age, physio, gender="M"):
    """Daily TRIMP an athlete can absorb long-term (game assumption). Juniors tolerate less."""
    base = 95 + min(age - 16, 7) * 7 + (physio - 1) * 3 - max(0, age - 31) * 3
    return base * SEX_LOAD[gender]


def clean_plan(plan, library):
    """Validate an athlete plan {"week": [7 strings], "load": number}. Returns (plan, problems)."""
    if not isinstance(plan, dict) or not isinstance(plan.get("week"), list) or len(plan["week"]) != 7:
        return None, ["week must list exactly 7 days"]
    week, problems = [], []
    for day in plan["week"]:
        names = [n.strip() for n in day.split("+")] if isinstance(day, str) else ["rest"]
        names = [n for n in names if n and n != "rest"]
        for n in names:
            if n not in library:
                problems.append(f"unknown workout '{n[:30]}'")
        week.append([n for n in names if n in library][:SESSIONS_PER_DAY])
    load = plan.get("load")
    if isinstance(load, list):          # older format: a list of factors; use the first
        load = load[0] if load else 1.0
    return {"week": week, "load": round(_number(load, *LOAD_RANGE, 1.0), 2)}, problems


def simulate_week(plan, library, gender, ctl, atl, history, done, atl_days=ATL_DAYS):
    """Run 7 days. done[d][i] says whether session i on day d actually happened.

    Returns the numbers a coach's training log would show, plus the stimulus for adaptation.
    """
    k_ctl, k_atl = 1 - math.exp(-1 / CTL_DAYS), 1 - math.exp(-1 / atl_days)
    stim = {k: 0.0 for k in DOSE}
    days, sessions = [], []
    minutes = sprint_minutes = gym_minutes = 0.0
    for d, names in enumerate(plan["week"]):
        load = 0.0
        for i, name in enumerate(names):
            w = library[name]
            if not done[d][i]:
                sessions.append({"day": d, "name": name, "done": False})
                continue
            f = plan["load"]
            load += trimp(w, gender) * f
            minutes += duration(w) * f
            for skill, m in stimulus(w).items():
                stim[skill] += m * f
            for s in w["sets"]:
                if w["mode"] == "gym":
                    gym_minutes += s["reps"] * s["work_min"] * f
                elif s["zone"] == 6:
                    sprint_minutes += s["reps"] * s["work_min"] * f
            sessions.append({"day": d, "name": name, "done": True, "minutes": duration(w) * f,
                             "hrr": mean_hrr(w), "trimp": trimp(w, gender) * f})
        ctl += (load - ctl) * k_ctl
        atl += (load - atl) * k_atl
        days.append(load)
    total = sum(days)
    mean = total / 7
    sd = math.sqrt(sum((d - mean) ** 2 for d in days) / 7)
    previous = list(history)[-3:]
    # Toolkit load-trend check: this week against the average of the 3 weeks before it.
    baseline = sum(previous) / len(previous) if previous else total
    return {"ctl": ctl, "atl": atl, "days": days, "weekly_trimp": total,
            "ratio": total / max(baseline, BASELINE_FLOOR),
            "monotony": min(6.0, mean / sd) if sd > 0 else (6.0 if mean else 0.0),
            "history": (previous + [total])[-3:], "mean_daily": mean, "stimulus": stim,
            "minutes": minutes, "sprint_minutes": sprint_minutes, "gym_minutes": gym_minutes,
            "sessions": sessions}


def add_load(ctl, atl, load, atl_days=ATL_DAYS):
    """Add one day's extra load (a race or a test) to the running averages."""
    return (ctl + (load - ctl) * (1 - math.exp(-1 / CTL_DAYS)) + ctl * (1 - math.exp(-1 / CTL_DAYS)),
            atl + (load - atl) * (1 - math.exp(-1 / atl_days)) + atl * (1 - math.exp(-1 / atl_days)))


def fatigue_index(ctl, atl, tol):
    """0-100 scale: recent load above fitness, plus load above what the body tolerates."""
    return clamp(18 + (atl - ctl) * 0.9 + max(0.0, atl - tol) * 0.8, 0, 100)


def injury_risk(week, tol, fragility, physio, gender, niggle):
    """Chance of an overuse injury this week.

    Base: Gao et al. 2025 rate per training hour. Multipliers for load spikes, overload, heavy
    sprint or gym volume, an ignored niggle, fragility and physio are game assumptions.
    """
    base = INJURY_PER_1000H[gender] / 1000 * week["minutes"] / 60
    ratio = week["ratio"]
    spike = max(0.0, ratio - 1.25) + max(0.0, ratio - 1.5)   # toolkit levels: elevated, high
    overload = max(0.0, week["mean_daily"] / tol - 1.0)
    extra = max(0.0, week["sprint_minutes"] - 25) / 60 + max(0.0, week["gym_minutes"] - 240) / 400
    risk = base * (1 + 3 * spike) * (1 + 4 * overload) * (1 + extra) * (3.0 if niggle else 1.0)
    return min(0.25, risk * fragility * (1.12 - 0.12 * physio))


def injury_site(rng, gender):
    sites = INJURY_SITES[gender]
    other = 100 - sum(sites.values())
    pick = rng.uniform(0, 100)
    for site, share in sites.items():
        if pick < share:
            return site
        pick -= share
    return rng.choice(OTHER_SITES) if other > 0 else "shoulder"


def injury_length(rng, physio):
    weeks = rng.choices(list(INJURY_WEEKS), weights=list(INJURY_WEEKS.values()))[0]
    return max(1, weeks - (1 if physio >= 3 and weeks > 1 else 0))
