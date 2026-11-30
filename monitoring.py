"""What a real coach can observe (measurement layer, plan item A / Phase 3).

Skill values, capacities, fatigue, potential, fragility, responsiveness and character traits stay
hidden; the coach gets measurements of them, with error. All functions are pure: randomness comes
only from the rng passed in, so a seed replays exactly. Not wired into engine.py yet.

Sources
- wellness_score and its two warning levels (wellness_status) come from the user's Kayak Coaching
  Toolkit and must stay exactly as written.
- Zone offsets, within-athlete HR noise, max HR and lab test-retest numbers: from user's lab dataset
  (data/athlete_norms.json, docs/research/athlete-data.md; loaded through athletes.NORMS).
- Session-RPE as a valid load measure in junior sprint kayak: published: Borges TO, Bullock N,
  Duff C, Coutts AJ (2014), J Strength Cond Res 28(2):474-482 (abstract only; sRPE load vs on-water
  performance r = 0.57-0.75, vs HR methods r = 0.62-0.94; docs/research/evidence.md item 9).
- Time-trial noise: published: Bonetti DL, Hopkins WG (2010), Int J Sports Physiol Perform
  5(2):210-223 (abstract): smallest worthwhile change 0.3-0.6% = 0.3 x within-athlete race-to-race
  variability, so CV about 1-2%; 200 m about 0.75 x as variable as longer races.
- Maturity offset: published: Mirwald RL, Baxter-Jones ADG, Bailey DA, Beunen GP (2002),
  Med Sci Sports Exerc 34(4):689-694, coefficients as reprinted by Kozieł & Malina (2018),
  Sports Med 48:221-236 (docs/research/evidence.md item 12) and checked against two more reprints.
- Everything else is a game assumption and labelled so.
"""
import math

import athletes as ath
import physiology as ph
import training as tr
from training import clamp

HR_BANDS = {1: (.50, .60), 2: (.60, .70), 3: (.70, .80), 4: (.80, .90), 5: (.90, 1.00)}   # toolkit %HRR
TESTS = {
    "tt200": "200 m K1 time trial (seconds)",
    "tt1000": "1000 m K1 time trial (seconds)",
    "strength": "bench pull and bench press, estimated one-rep max (kg)",
}
TEST_TRIMP = {"tt200": 12.0, "tt1000": 22.0, "strength": 20.0}   # game assumption (incl. warm-up)
TEST_SLOTS = 1                   # game rule: a test takes one of the day's session slots
TEST_HISTORY = 4

# ---- measurement constants
_MK = ath.NORMS["male_kayak"]
# Session-to-session HR scatter around the athlete's own offset (fraction of HRR): within-athlete
# test-to-test SD of %HRR at 2 and 4 mmol/L, 0.029 / 0.030: from user's lab dataset (28 athletes, 56 tests).
HR_SESSION_SD = _MK["hrr_offset_sd"]["within_athlete_test_to_test_sd"]["4mmol"]
AEROBIC_HRR, THRESHOLD_HRR = 0.70, 0.85   # from user's lab dataset (n=28): 2 mmol/L at 0.69 HRR,
                                          # LT at 0.83-0.85 HRR; the offset blends between them
TT_CV = {"tt1000": 0.015, "tt200": 0.015 * 0.75}   # published: Bonetti & Hopkins 2010 (see above);
                                                    # mid-range 1.5%, 200 m x 0.75
STRENGTH_CV = 0.025              # game assumption: 1RM test-retest CV
FATIGUE_TEST_PENALTY = 0.003     # game assumption: +0.3% time per 10 fatigue points above 30
PULL_KG_PER_W = 0.125            # game assumption: bench pull kg per W of fmax; a club man with
                                 # fmax ~ 680 W pulls ~85 kg, close to Kristiansen et al. 2023's
                                 # national paddlers (bench pull 84.2 kg; published, abstract)
PRESS_PER_PULL = {"M": 87.3 / 84.2,   # published: Kristiansen et al. 2023 (bench press 87.3 kg,
                  "W": 0.90}          # bench pull 84.2 kg); women: game assumption
HR_PEAK_GAP = (2.0, 1.5)         # game assumption: a 1000 m TT peaks 2 +/- 1.5 bpm below max HR
MORNING_HR_SD = 1.8              # game assumption: day-to-day morning HR scatter (bpm)
MATURITY_MAX_AGE = 18.0          # game rule: maturity offset is reported only for under-18s

# Names that are measurements although they match a hidden key: the self-reported wellness item
# "fatigue" (Toolkit) and the gym test kind "strength".
MEASUREMENT_NAMES = ("fatigue", "strength")
# Hidden true values that a real coach can read with error: morning HR scatters around rest_hr and a
# 1000 m test's HR peak sits just under max_hr, so their whole-bpm values may coincide by chance.
NOISY_OBSERVABLE = ("rest_hr", "max_hr", "mass_kg")
OBSERVABLE = ("id", "name", "gender", "age", "height_cm", "sitting_height_cm")
HIDDEN_KEYS = ath.HIDDEN_KEYS + (
    "potential", "fragility", "fatigue", "morale", "ctl", "atl", "sprint", "endurance", "technique",
    "strength", "niggle", "ill", "load_log", "weeks", "hrr", "k_cp", "k_wprime", "k_fmax", "k_eff")


# ---------------------------------------------------------------- Toolkit wellness (unchanged)
def wellness_score(sleep, fatigue, soreness, stress, mood):
    """Toolkit formula: each item is 1-5; sleep and mood are positive, the rest inverted."""
    return round(((sleep - 1) * 25 + (5 - fatigue) * 25 + (5 - soreness) * 25
                  + (5 - stress) * 25 + (mood - 1) * 25) / 5)


def wellness_status(score):
    if score <= 40:
        return "Coach check-in recommended"
    if score <= 60:
        return "Review before key intensity"
    return "OK"


def _rating(value):
    return int(clamp(round(value), 1, 5))


def check_in(rng, a, exam_week):
    """A weekly self-report. Athletes who do not trust the coach play problems down."""
    hiding = max(0.0, (60 - a["trust"]) / 60) * a["reticence"]
    fatigue = 1.6 + a["fatigue"] / 20
    soreness = 1.5 + max(0.0, a["atl"] - 60) / 35 + (1.4 if a["niggle"] else 0) + (1.8 if a["injured"] else 0)
    stress = 2.0 + (1.6 if exam_week else 0) + max(0.0, 55 - a["morale"]) / 18
    sleep = 4.1 - a["fatigue"] / 40 - (0.8 if exam_week else 0)
    mood = 1.2 + a["morale"] / 23 - a["fatigue"] / 60
    items = {
        "sleep": _rating(sleep + rng.gauss(0, .5)),
        "fatigue": _rating(fatigue - hiding + rng.gauss(0, .5)),
        "soreness": _rating(soreness - hiding * 1.3 + rng.gauss(0, .5)),
        "stress": _rating(stress + rng.gauss(0, .5)),
        "mood": _rating(mood + hiding * .5 + rng.gauss(0, .5)),
    }
    score = wellness_score(**items)
    return {**items, "score": score, "status": wellness_status(score)}


def morning_hr(rng, a):
    """Waking heart rate (game assumption): drifts up with heavy fatigue or illness, noisy."""
    return round(a["rest_hr"] + max(0.0, a["fatigue"] - 35) / 9 + (5 if a.get("ill") else 0)
                 + rng.gauss(0, MORNING_HR_SD))


def zone_bpm(a):
    """Toolkit zone bands in bpm. Uses the TRUE rest and max HR: for engine-side checks only, not
    for a coach view (a coach would compute zones from measured HR; see observation_view)."""
    reserve = a["max_hr"] - a["rest_hr"]
    return {f"Z{z}": [round(a["rest_hr"] + lo * reserve), round(a["rest_hr"] + hi * reserve)]
            for z, (lo, hi) in HR_BANDS.items()}


# ---------------------------------------------------------------- session log
def session_rpe(rng, mean_hrr, minutes, fatigue, bias=0.0):
    """Rated effort 1-10 (game assumption): harder, longer and more tired sessions feel harder;
    bias is the athlete's personal use of the scale (athletes.rpe_bias)."""
    return round(clamp(10 * mean_hrr - 3.6 + minutes / 60 + fatigue / 30 + bias + rng.gauss(0, .6), 1, 10), 1)


def zone_offset(a, hrr):
    """The athlete's own %HRR offset at this intensity: the aerobic offset up to 0.70 HRR, the
    threshold offset from 0.85, linear in between (from user's lab dataset, see constants)."""
    w = clamp((hrr - AEROBIC_HRR) / (THRESHOLD_HRR - AEROBIC_HRR), 0.0, 1.0)
    return (1 - w) * a["hr_offset"] + w * a["hr_offset_thr"]


def measured_hrr(rng, a, hrr):
    """Heart rate actually recorded (fraction of HRR): athletes miss their zones."""
    return clamp(hrr + zone_offset(a, hrr) + rng.gauss(0.0, HR_SESSION_SD), 0.2, 1.0)


def hr_bpm(a, hrr):
    return a["rest_hr"] + hrr * (a["max_hr"] - a["rest_hr"])


def session_log(rng, a, week_result, library=None, load=1.0):
    """One row per planned session of a training.simulate_week result.

    Row: day, name, done, planned min (if library given), min, rpe, srpe (rpe x min), hr (mean bpm)
    and trimp (Banister TRIMP from the MEASURED heart rate). True TRIMP and zone HRR are not shown.
    """
    rows = []
    fatigue = a.get("fatigue", 20.0)
    for s in week_result["sessions"]:
        row = {"day": s["day"], "name": s["name"], "done": s["done"]}
        if library is not None and s["name"] in library:
            row["plan_min"] = round(tr.duration(library[s["name"]]) * load)
        if s["done"]:
            hrr = s["hrr"]
            m_hrr = measured_hrr(rng, a, hrr)
            rpe = session_rpe(rng, hrr, s["minutes"], fatigue, a.get("rpe_bias", 0.0))
            ratio = tr.trimp_rate(m_hrr, a["gender"]) / tr.trimp_rate(hrr, a["gender"])
            row.update(min=round(s["minutes"]), rpe=rpe, srpe=round(rpe * s["minutes"]),
                       hr=round(hr_bpm(a, m_hrr)), trimp=round(s["trimp"] * ratio, 1))
        rows.append(row)
    return rows


def measured_load(rows, ctl, atl, extra=None, atl_days=tr.ATL_DAYS):
    """The coach's CTL / ATL, run on MEASURED TRIMP (same 42/7-day averages as training.py).

    rows: session_log rows of one week; extra: optional {day: TRIMP} (tests, races).
    """
    daily = [0.0] * 7
    for r in rows:
        if r.get("done") and "trimp" in r:
            daily[r["day"]] += r["trimp"]
    for d, t in (extra or {}).items():
        daily[d] += t
    k_ctl, k_atl = 1 - math.exp(-1 / tr.CTL_DAYS), 1 - math.exp(-1 / atl_days)
    for load in daily:
        ctl += (load - ctl) * k_ctl
        atl += (load - atl) * k_atl
    return {"ctl": ctl, "atl": atl, "tsb": ctl - atl, "week_trimp": sum(daily),
            "week_srpe": sum(r.get("srpe", 0) for r in rows)}


# ---------------------------------------------------------------- tests
def bench_numbers(rng, a):
    """Gym test from peak power fmax, with leverage and press/pull balance as hidden distortions."""
    pull = PULL_KG_PER_W * a["fmax"] * a["lever"]
    press = pull * PRESS_PER_PULL[a["gender"]] * a["press_ratio"]
    return {"bench_pull_kg": round(pull * rng.gauss(1, STRENGTH_CV) / 2.5) * 2.5,
            "bench_press_kg": round(press * rng.gauss(1, STRENGTH_CV) / 2.5) * 2.5}


def run_test(rng, a, kind, condition="flat calm"):
    """A test chosen by the coach. Costs TEST_TRIMP[kind] load and TEST_SLOTS session slot(s).

    Time trials: physiology.race_time for a K1 with the hidden capacities, slowed by fatigue,
    times test-retest noise. Returns None if the athlete is injured.
    """
    if kind not in TESTS:
        raise ValueError(f"unknown test {kind!r}")
    if a.get("injured"):
        return None
    out = {"test": kind, "trimp": TEST_TRIMP[kind], "slots": TEST_SLOTS}
    if kind == "strength":
        out.update(bench_numbers(rng, a))
        return out
    dist = 200 if kind == "tt200" else 1000
    t = ph.race_time([ath.capacities(a)], "K1", dist, a["gender"], condition=condition)
    t *= 1 + FATIGUE_TEST_PENALTY * max(0.0, a.get("fatigue", 0.0) - 30) / 10
    out["time_s"] = round(t * rng.gauss(1.0, TT_CV[kind]), 1)
    if kind == "tt1000":
        out["hr_peak"] = round(a["max_hr"] - abs(rng.gauss(*HR_PEAK_GAP)))
    if condition != "flat calm":
        out["condition"] = condition
    return out


def technique_view(rng, a, coaching_level):
    """The coach's own 1-10 judgement of technique. Better coaching staff judge more consistently.
    Uses the old 0-100 'technique' skill if present, else efficiency eff mapped 0.80-1.0 -> 0-100
    (game assumption: a club paddler at eff 0.90 rates about 5, an elite at 0.98 about 9)."""
    tech = a["technique"] if "technique" in a else (a["eff"] - 0.80) / 0.20 * 100
    return int(clamp(round(tech / 10 + rng.gauss(0, 1.2 - 0.18 * coaching_level)), 1, 10))


def maturity_offset(a):
    """Years from peak height velocity (Mirwald et al. 2002), from measurable body size only.
    None at MATURITY_MAX_AGE and above (the equations are for youth)."""
    age, h, sit, m = a["age"], a["height_cm"], a["sitting_height_cm"], a["mass_kg"]
    if age >= MATURITY_MAX_AGE:
        return None
    leg = h - sit
    ratio = m / h * 100
    if a["gender"] == "M":
        return (-9.236 + 0.0002708 * leg * sit - 0.001663 * age * leg + 0.007216 * age * sit
                + 0.02292 * ratio)
    return (-9.376 + 0.0001882 * leg * sit + 0.0022 * age * leg + 0.005841 * age * sit
            - 0.002658 * age * m + 0.07693 * ratio)


# ---------------------------------------------------------------- weekly record and coach view
def weekly_observation(rng, a, week_no, week_result, prev=None, exam_week=False, tests=(),
                       coaching_level=1, rate_technique=False, library=None, load=1.0,
                       start_load=55.0, extra_load=None):
    """Everything measured about one athlete in one week: a history record of measurements only.

    tests: test kinds run this week, each as (day, kind). Their TEST_TRIMP goes into measured load
    (the engine must add the true test load and use up the slot). extra_load: {day: TRIMP} of other
    recorded load outside the plan (races). Draw order is fixed: sessions,
    check-in, morning HR, tests, technique.
    """
    log = session_log(rng, a, week_result, library, load)
    well = check_in(rng, a, exam_week)
    rec = {"wk": week_no, "log": log, "well": well["score"], "status": well["status"],
           "items": {k: well[k] for k in ("sleep", "fatigue", "soreness", "stress", "mood")},
           "mhr": morning_hr(rng, a), "tests": [], "tech": None}
    extra = dict(extra_load or {})
    for day, kind in tests:
        res = run_test(rng, a, kind)
        if res is not None:
            rec["tests"].append(res)
            extra[day] = extra.get(day, 0.0) + res["trimp"]
    if rate_technique:
        rec["tech"] = technique_view(rng, a, coaching_level)
    ctl, atl = (prev["mctl"], prev["matl"]) if prev else (start_load, start_load)
    load_now = measured_load(log, ctl, atl, extra)
    rec.update(mctl=load_now["ctl"], matl=load_now["atl"], trimp=load_now["week_trimp"],
               srpe=load_now["week_srpe"])
    mo = maturity_offset(a)
    if mo is not None:
        rec["mo"] = round(mo, 1)
    return rec


def _fmt_test(t, hr=True):
    if t["test"] == "strength":
        return f"p{t['bench_pull_kg']:g}/{t['bench_press_kg']:g}"
    s = f"{t['test']} {t['time_s']}"
    return s + (f"@{t['hr_peak']}" if hr and "hr_peak" in t else "")


def _row(rec):
    done = sum(1 for r in rec["log"] if r["done"])
    planned = len(rec["log"])
    mins = sum(r.get("min", 0) for r in rec["log"])
    notes = [_fmt_test(t) for t in rec["tests"]]
    if rec["tech"] is not None:
        notes.append(f"t{rec['tech']}")
    sessions = str(done) if done == planned else f"{done}/{planned}"
    return (f"{rec['wk']},{sessions},{mins},{round(rec['srpe'])},{round(rec['trimp'])},"
            f"{rec['well']},{rec['mhr']}" + ("," + ";".join(notes) if notes else ""))


ROW_LEGEND = ("Athlete line: id sex+age, L=CTL/ATL from measured TRIMP, mo=maturity offset y (Mirwald). "
              "Rows: week,sessions done(/planned if any missed),minutes,sRPE load (RPE x min),measured "
              "TRIMP,wellness 0-100 (<=40 check in, <=60 review),morning HR,tests (tt200/tt1000 s@peak HR; "
              "p=bench pull/press kg; t=coach technique 1-10). old=earlier weeks: mean T=TRIMP/wk, "
              "S=sRPE/wk, W=wellness mean m=min, best tests with week.")


def observation_view(athlete, history, weeks=4):
    """Compact per-athlete block for a coach. Reads ONLY public fields of the athlete
    (id, gender, age) and measurement records in history, never hidden values."""
    recent, older = history[-weeks:], history[:-weeks] if len(history) > weeks else []
    view = {"id": athlete["id"], "sex": athlete["gender"], "age": athlete["age"],
            "rows": [_row(r) for r in recent]}
    if older:
        n = len(older)
        best = {}   # test kind -> (score, week, result); fastest time or heaviest pull
        for r in older:
            for t in r["tests"]:
                k = t["test"]
                score = t["bench_pull_kg"] if k == "strength" else -t["time_s"]
                if k not in best or score > best[k][0]:
                    best[k] = (score, r["wk"], t)
        techs = [(r["wk"], r["tech"]) for r in older if r["tech"] is not None]
        parts = [f"{older[0]['wk']}-{older[-1]['wk']}",
                 f"T{round(sum(r['trimp'] for r in older) / n)}",
                 f"S{round(sum(r['srpe'] for r in older) / n)}",
                 f"W{round(sum(r['well'] for r in older) / n)}m{min(r['well'] for r in older)}"]
        parts += [f"{_fmt_test(t, hr=False)}w{wk}" for _, (_, wk, t) in sorted(best.items())]
        if techs:
            parts.append(f"t{techs[-1][1]}w{techs[-1][0]}")
        view["old"] = " ".join(parts)
    if history:
        last = history[-1]
        view["load"] = f"{round(last['mctl'])}/{round(last['matl'])}"
        if "mo" in last:
            view["mo"] = last["mo"]
    return view


def render_view(view):
    head = f"{view['id']} {view['sex']}{view['age']}"
    if "load" in view:
        head += f" L{view['load']}"
    if "mo" in view:
        head += f" mo{view['mo']:+}"
    lines = [head] + view["rows"]
    if "old" in view:
        lines.append("old " + view["old"])
    return "\n".join(lines)


def squad_prompt(views):
    """The squad block of a coach prompt: one legend, then each athlete."""
    return ROW_LEGEND + "\n" + "\n".join(render_view(v) for v in views)
