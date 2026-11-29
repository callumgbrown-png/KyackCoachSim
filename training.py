"""Structured workouts, TRIMP and the fitness-fatigue model.

TRIMP is Banister's heart-rate training impulse:  minutes x HRr x a x e^(b x HRr),
where HRr is the fraction of heart-rate reserve (a, b differ for men and women).
Each training zone has a typical HRr. Heart rate understates gym and sprint work,
so injury risk below also counts gym minutes and sprint minutes.

Daily load feeds two running averages:
  CTL "fitness" (42-day), ATL "fatigue" (7-day), and form TSB = CTL - ATL.
A turn is a 4-week block: a 7-day plan repeated with a volume factor for each week.
"""
import math

# Zones 1-5 are the Kayak Coaching Toolkit's %HR-reserve bands (50-60 ... 90-100%), taken at mid-band.
# Zone 6 (sprints) is not really heart-rate led; for load only it is counted as a mid zone 5 effort.
ZONES = {1: 0.55, 2: 0.65, 3: 0.75, 4: 0.85, 5: 0.95, 6: 0.95}
ZONE_NAMES = {1: "recovery", 2: "aerobic base", 3: "tempo", 4: "threshold", 5: "VO2max", 6: "sprint"}
MAX_REP_MIN = {1: 150, 2: 120, 3: 60, 4: 30, 5: 8, 6: 2}          # longest single rep per zone
REST_HRR = 0.50
BANISTER = {"M": (0.64, 1.92), "W": (0.86, 1.67)}
MODES = ("water", "drills", "gym")
MAX_SESSION_MIN = 180
MAX_WORKOUTS = 14
SESSIONS_PER_DAY = 2
WEEK_FACTOR_RANGE = (0.3, 1.4)
CTL_DAYS, ATL_DAYS = 42, 7

# minutes of useful work per block that counts as one full "dose" for each skill
DOSE = {"endurance": 520, "sprint": 40, "technique": 330, "strength": 230}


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
           "sets": sets[:8], "cooldown_min": round(_number(w.get("cooldown_min"), 0, 30, 0), 1)}
    return out if duration(out) <= MAX_SESSION_MIN else None


def duration(w):
    return w["warmup_min"] + w["cooldown_min"] + sum(
        s["reps"] * s["work_min"] + (s["reps"] - 1) * s["rest_min"] for s in w["sets"])


def banister_classic_trimp(duration_min, hrr_fraction, sex_weighting="male"):
    """From the user's Kayak Coaching Toolkit: duration x HRR x A x exp(B x HRR)."""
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
            got["strength"] += minutes
        elif w["mode"] == "drills":
            got["technique"] += minutes * 1.6
            got["endurance"] += minutes * 0.3
        else:
            endurance = {1: 0.5, 2: 1.0, 3: 1.2, 4: 1.5, 5: 1.6, 6: 0.1}[zone]
            got["endurance"] += minutes * endurance
            got["technique"] += minutes * {1: 0.6, 2: 0.55, 3: 0.45, 4: 0.35, 5: 0.25, 6: 0.8}[zone]
            got["sprint"] += minutes * {1: 0, 2: 0, 3: 0, 4: 0.1, 5: 0.5, 6: 1.6}[zone]
            got["strength"] += minutes * (0.5 if zone == 6 else 0.05)
    return got


def tolerance(age, physio):
    """Daily TRIMP an athlete can absorb long-term. Juniors tolerate less."""
    return 68 + min(age - 16, 7) * 6 + (physio - 1) * 3 - max(0, age - 31) * 3


def clean_plan(plan, library):
    """Validate an athlete plan {"week": [7 strings], "load": [4 numbers]}. Returns (plan, problems)."""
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
    raw = plan.get("load") if isinstance(plan.get("load"), list) else []
    load = [round(_number(raw[i] if i < len(raw) else 1.0, *WEEK_FACTOR_RANGE, 1.0), 2) for i in range(4)]
    return {"week": week, "load": load}, problems


def simulate_block(plan, library, gender, ctl, atl, history, atl_days=ATL_DAYS):
    """Run 28 days. Returns the load numbers a coach would see in a training log."""
    k_ctl, k_atl = 1 - math.exp(-1 / CTL_DAYS), 1 - math.exp(-1 / atl_days)
    weekly, ratios, monotony = [], [], []
    previous = list(history)[-3:]
    stim = {k: 0.0 for k in DOSE}
    hard_minutes = gym_minutes = 0.0
    for factor in plan["load"]:
        days = []
        for names in plan["week"]:
            load = 0.0
            for n in names:
                w = library[n]
                load += trimp(w, gender) * factor
                for skill, minutes in stimulus(w).items():
                    stim[skill] += minutes * factor
                for s in w["sets"]:
                    if w["mode"] == "gym":
                        gym_minutes += s["reps"] * s["work_min"] * factor
                    elif s["zone"] == 6:
                        hard_minutes += s["reps"] * s["work_min"] * factor
            ctl += (load - ctl) * k_ctl
            atl += (load - atl) * k_atl
            days.append(load)
        total = sum(days)
        mean = total / 7
        sd = math.sqrt(sum((d - mean) ** 2 for d in days) / 7)
        weekly.append(total)
        # Toolkit's load-trend check: this week against the average of the 3 weeks before it.
        baseline = sum(previous) / len(previous) if previous else total
        ratios.append(total / max(baseline, 150.0))
        previous = (previous + [total])[-3:]
        monotony.append(min(6.0, mean / sd) if sd > 0 else (6.0 if mean else 0.0))
    return {"ctl": ctl, "atl": atl, "weekly_trimp": weekly, "peak_ratio": max(ratios),
            "monotony": sum(monotony) / 4, "history": previous, "mean_daily": sum(weekly) / 28, "stimulus": stim,
            "sprint_minutes": hard_minutes, "gym_minutes": gym_minutes}


def fatigue_index(ctl, atl, tol):
    """0-100 scale used for racing: recent load above fitness, plus load above what the body tolerates."""
    return clamp(18 + (atl - ctl) * 0.9 + max(0.0, atl - tol) * 0.8, 0, 100)


def injury_risk(block, tol, fragility, physio):
    """Monthly chance of an overuse injury."""
    ratio = block["peak_ratio"]
    spike = max(0.0, ratio - 1.25) + max(0.0, ratio - 1.5)   # toolkit thresholds: elevated, high
    overload = max(0.0, block["mean_daily"] / tol - 1.0)
    extra = max(0.0, block["sprint_minutes"] - 70) / 400 + max(0.0, block["gym_minutes"] - 320) / 1500
    risk = 0.008 * (1 + 5 * spike + 7 * overload) + 0.05 * extra
    return min(0.6, risk * fragility * (1.12 - 0.12 * physio))
