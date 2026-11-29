"""Analyse the incremental lab test dataset (Donne et al., Zenodo 10.5281/zenodo.10841412).

Reads data/raw/A<n>.xlsx and Data_Summary.xlsx and prints the aggregates used in
docs/research/athlete-data.md. With --json PATH it also writes the full results.

    python3 -I tools/analyse_lab_data.py [DATA_DIR] [--json out.json]

Standard library plus openpyxl only. Treat the workbooks as untrusted input: values are
parsed defensively and anything that is not a finite number becomes None.
"""
import datetime
import json
import math
import os
import re
import statistics as st
import sys
import warnings
from collections import Counter, defaultdict

import openpyxl

warnings.filterwarnings("ignore")

# Exact duplicates found by comparing step-by-step lactate sequences (the later copy is dropped).
# A11 repeats A1 with a different date and HR changed by 1 bpm at two steps; A4 repeats A12
# (same date); A3035 repeats A3034 with the date moved exactly one year; A28 repeats A29.
DUPLICATES = {"A11.xlsx", "A4.xlsx", "A3035.xlsx", "A28.xlsx"}
# Three cycling tests (one athlete, 3 days apart) with different steps but an identical Sheet3:
# the Sheet3 summary was copied, so their Sheet3 values are not used.
SHEET3_COPIED = {"A3072.xlsx", "A4000.xlsx", "A4001.xlsx"}
MALE, FEMALE = "M", "F"
FIXES = {}


# ---------------------------------------------------------------- parsing
def to_date(v):
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    if isinstance(v, str):
        for fmt in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
            try:
                return datetime.datetime.strptime(v.strip(), fmt).date()
            except ValueError:
                pass
    return None


def to_num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v) if math.isfinite(v) else None
    if isinstance(v, str):
        try:
            x = float(v.strip())
            return x if math.isfinite(x) else None
        except ValueError:
            return None
    return None


def isnum(v):
    return isinstance(v, float)


def load(data_dir):
    problems = Counter()
    wb = openpyxl.load_workbook(os.path.join(data_dir, "Data_Summary.xlsx"), read_only=True, data_only=True)
    rows = list(wb.worksheets[0].iter_rows(values_only=True))
    head = [str(h).strip() if h is not None else None for h in rows[0]]
    summary = {}
    for r in rows[1:]:
        rec = dict(zip(head, r))
        if isinstance(rec.get("DOB"), str):
            problems["summary DOB stored as text"] += 1
        if isinstance(rec.get("gender"), str) and rec["gender"] != rec["gender"].strip():
            problems["gender with trailing space"] += 1
        summary[str(rec["file"])] = rec
    tests = []
    for f in sorted(os.listdir(data_dir)):
        if not re.fullmatch(r"A\d+\.xlsx", f):
            continue
        wb = openpyxl.load_workbook(os.path.join(data_dir, f), read_only=True, data_only=True)
        ws = wb.worksheets
        s1 = {}
        for r in ws[0].iter_rows(values_only=True):
            if r and r[0] is not None:
                s1[str(r[0]).strip().rstrip(":").strip()] = r[1] if len(r) > 1 else None
        s2 = list(ws[1].iter_rows(values_only=True))
        speed = bool(s2) and str(s2[0][0]).strip().lower().startswith("velocity")
        steps = []
        for r in s2[1:]:
            vals = [to_num(x) for x in (list(r) + [None] * 5)[:5]]
            if any(v is not None for v in vals):
                steps.append(vals)
        s3 = {}
        for r in ws[2].iter_rows(values_only=True):
            if r and r[0] is not None:
                key = re.sub(r"\s+", " ", str(r[0]).strip()).replace("Velocity", "Load").replace("@Tlac", "@ Tlac")
                key = key.replace("%VO2 @", "%VO2max @").replace("160bpm", "160 bpm")
                s3[key] = r[1] if len(r) > 1 else None
        rec = summary.get(f, {})
        sport, event = str(rec.get("sport", "")).strip(), str(rec.get("event", "")).strip()
        group = "Kayak" if sport == "Kayak" or event == "Kayaking" else sport
        gender = str(rec.get("gender", s1.get("Gender", ""))).strip()
        dob, td = to_date(s1.get("DOB")), to_date(s1.get("Test Date"))
        for k, v in (("DOB", dob), ("Test Date", td)):
            if v is None:
                problems[f"{k} missing or unparseable"] += 1
        t = {"file": f, "group": group, "sport": sport, "event": event, "gender": gender,
             "dob": dob, "date": td, "speed_protocol": speed or group == "Running",
             "age": (td - dob).days / 365.25 if dob and td else None,
             "aid": (dob.isoformat(), gender, group) if dob else ("file", f),
             "steps": steps}
        for k in ("Height", "Weight", "BMI", "Sum of skinfolds", "Fat", "LBM", "Hb", "Hct", "RBC", "WBC"):
            t[k] = to_num(s1.get(k))
            if s1.get(k) is not None and t[k] is None:
                problems[f"Sheet1 {k} not a number ({str(s1.get(k))[:12]!r})"] += 1
        for k, v in s3.items():
            t["s3:" + k] = None if f in SHEET3_COPIED else to_num(v)
            if v is not None and to_num(v) is None:
                problems[f"Sheet3 {k} not a number ({str(v)[:12]!r})"] += 1
        tests.append(t)
    return tests, problems


# ---------------------------------------------------------------- per-test derived values
def exercise_steps(t):
    """Steps after the 0 W / 0 km/h baseline row, with finite load, HR and lactate."""
    return [s for s in t["steps"][1:] if isnum(s[0]) and isnum(s[1]) and isnum(s[3])]


def baseline(t):
    s = t["steps"][0] if t["steps"] else None
    if s and s[0] == 0:
        return s
    return None


def interp_at_bla(t, target, col):
    """Value of column col where lactate first rises through target and stays above it."""
    ex = exercise_steps(t)
    if len(ex) < 3:
        return None, "too few steps"
    below = [i for i, s in enumerate(ex) if s[3] < target]
    if not below:
        return None, "first step already above"
    j = below[-1]
    if j == len(ex) - 1:
        return None, "never reached"
    a, b = ex[j], ex[j + 1]
    if not (isnum(a[col]) and isnum(b[col])):
        return None, "missing"
    f = (target - a[3]) / (b[3] - a[3])
    return a[col] + f * (b[col] - a[col]), "ok"


def step_increment(t):
    p = [s[0] for s in exercise_steps(t)]
    inc = [b - a for a, b in zip(p, p[1:])]
    if not inc:
        return None
    return st.median(inc[:-1] if len(inc) > 1 else inc)


def peak_loads(t):
    """(last step listed, last completed step). The final step counts as completed only if
    its increment is at least 75% of the usual increment."""
    p = [s[0] for s in exercise_steps(t)]
    if len(p) < 2:
        return (p[-1] if p else None), None
    inc = step_increment(t)
    last = p[-1]
    done = last if (p[-1] - p[-2]) >= 0.75 * inc else p[-2]
    return last, done


def kayak_protocol(t):
    inc = step_increment(t)
    if inc is None:
        return "unknown"
    if inc < 8:
        return "5W-steps (2001-02)"
    if inc < 15:
        return "10W-steps"
    return "20W-steps"


def vo2_cost(t):
    """Slope of absolute VO2 (ml/min) against power over exercise steps, ml/min per W."""
    m = t["Weight"]
    ex = [s for s in exercise_steps(t) if isnum(s[2])]
    if not m or len(ex) < 3:
        return None
    xs = [s[0] for s in ex]
    ys = [s[2] * m for s in ex]
    mx, my = st.mean(xs), st.mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else None


def derive(t):
    ex = exercise_steps(t)
    base = baseline(t)
    for k in list(t):
        if k.startswith("s3:") and t[k] == 0:
            t[k] = None                      # a 0 in Sheet3 means "not reached / not measured"
    hrmax = t.get("s3:Hrmax")
    step_hr_max = max((s[1] for s in ex), default=None)
    if not isnum(hrmax):
        hrmax = step_hr_max
    d = {"hr_base": base[1] if base and isnum(base[1]) else None,
         "bla_base": base[3] if base and isnum(base[3]) else None,
         "hrmax": hrmax, "step_hr_max": step_hr_max,
         "vo2max": t.get("s3:VO2max"), "vo2max_abs": t.get("s3:VO2max (absolute)"),
         "lt_load": t.get("s3:Load @ Tlac"), "lt_hr": t.get("s3:HR @ Tlac"),
         "lt_bla": t.get("s3:Bla @ Tlac"), "lt_pct_vo2": t.get("s3:%VO2max @ Tlac"),
         "lt_pct_hrmax_lab": t.get("s3:%HRmax @ Tlac"), "load_2mmol_lab": t.get("s3:Load @ 2mmol"),
         "height": t["Height"], "mass": t["Weight"], "bmi": None,
         "hb": t["Hb"], "hct": t["Hct"], "age": t["age"], "inc": step_increment(t)}
    if d["height"] and d["mass"]:
        d["bmi"] = d["mass"] / d["height"] ** 2
    # Obvious transcription errors in Sheet3 (see FIXES): HR @ Tlac above HRmax while the lab's own
    # %HRmax @ Tlac is plausible (A605: 190 bpm = the LT load), and %VO2max @ Tlac of 17 (A3038).
    if isnum(d["lt_hr"]) and isnum(hrmax) and d["lt_hr"] > hrmax and isnum(d["lt_pct_hrmax_lab"]):
        d["lt_hr"] = d["lt_pct_hrmax_lab"] / 100 * hrmax
        FIXES[t["file"]] = "HR @ Tlac above HRmax; replaced by %HRmax @ Tlac x HRmax"
    if isnum(d["lt_pct_vo2"]) and d["lt_pct_vo2"] < 40:
        d["lt_pct_vo2"] = None
        FIXES[t["file"]] = "%VO2max @ Tlac below 40%; dropped"
    if isnum(d["vo2max"]) and d["vo2max"] < 20:      # A140, A539: relative and absolute mixed up
        d["vo2max"] = d["vo2max_abs"] = None
        FIXES[t["file"]] = "VO2max below 20 ml/kg/min (columns mixed up); dropped"
    if isnum(d["vo2max"]) and d["mass"]:
        d["vo2max_abs"] = d["vo2max"] * d["mass"] / 1000   # consistent definition; 15 files disagree
    elif isnum(d["vo2max_abs"]) and not 1.5 <= d["vo2max_abs"] <= 8:
        d["vo2max_abs"] = None
    if d["hct"] is not None and not 30 <= d["hct"] <= 60:
        d["hct"] = None                                 # 4.25 / 3.95: decimal point slipped
    if d["hb"] is not None and not 9 <= d["hb"] <= 20:
        d["hb"] = None
    if t["speed_protocol"] and isnum(d["lt_load"]) and not 8 <= d["lt_load"] <= 30:
        d["lt_load"] = None                             # A154: 159 in a km/h column
    d["peak_last"], d["peak_done"] = peak_loads(t)
    if isnum(d["hr_base"]) and not 35 <= d["hr_base"] <= 120:
        d["hr_base"] = None                  # e.g. one baseline HR typed as 7885
    if isnum(d["hrmax"]) and not 150 <= d["hrmax"] <= 225:
        d["hrmax"] = None
    hb, hm = d["hr_base"], d["hrmax"]
    ok = isnum(hb) and isnum(hm) and hm - hb > 40

    def hrr(hr):
        return (hr - hb) / (hm - hb) if ok and isnum(hr) else None

    def hrr55(hr):                           # sensitivity: an assumed true resting HR of 55 bpm
        return (hr - 55) / (hm - 55) if isnum(hm) and isnum(hr) else None

    d["lt_pct_hrmax"] = d["lt_hr"] / hm if isnum(d["lt_hr"]) and isnum(hm) else None
    d["lt_pct_hrr"] = hrr(d["lt_hr"])
    d["lt_pct_hrr_r55"] = hrr55(d["lt_hr"])
    for target in (2.0, 4.0):
        hr, why = interp_at_bla(t, target, 1)
        load_, _ = interp_at_bla(t, target, 0)
        k = f"{int(target)}mmol"
        d[f"hr_{k}"], d[f"why_{k}"], d[f"load_{k}"] = hr, why, load_
        d[f"pct_hrmax_{k}"] = hr / hm if isnum(hr) and isnum(hm) else None
        d[f"pct_hrr_{k}"] = hrr(hr)
        d[f"pct_hrr_{k}_r55"] = hrr55(hr)
    if d["mass"] and isnum(d["lt_load"]) and not t["speed_protocol"]:
        d["lt_wkg"] = d["lt_load"] / d["mass"]
    else:
        d["lt_wkg"] = None
    d["vo2_cost"] = vo2_cost(t)
    return d


# ---------------------------------------------------------------- statistics helpers
def clean(xs):
    return [x for x in xs if isinstance(x, (int, float)) and x is not None and math.isfinite(x)]


def describe(xs, nd=2):
    xs = clean(xs)
    if not xs:
        return {"n": 0}
    out = {"n": len(xs), "mean": round(st.mean(xs), nd), "sd": round(st.stdev(xs), nd) if len(xs) > 1 else None,
           "min": round(min(xs), nd), "max": round(max(xs), nd)}
    if len(xs) >= 5:
        q = st.quantiles(xs, n=10, method="inclusive")
        out["p10"], out["median"], out["p90"] = round(q[0], nd), round(st.median(xs), nd), round(q[-1], nd)
    return out


def ols(xs, ys):
    pts = [(x, y) for x, y in zip(xs, ys) if isinstance(x, float) and isinstance(y, float)]
    n = len(pts)
    if n < 3:
        return None
    mx = st.mean(p[0] for p in pts)
    my = st.mean(p[1] for p in pts)
    sxx = sum((p[0] - mx) ** 2 for p in pts)
    b = sum((p[0] - mx) * (p[1] - my) for p in pts) / sxx
    a = my - b * mx
    res = [p[1] - a - b * p[0] for p in pts]
    s = math.sqrt(sum(r * r for r in res) / (n - 2))
    se_b = s / math.sqrt(sxx)
    return {"n": n, "intercept": round(a, 3), "slope": round(b, 4), "slope_se": round(se_b, 4),
            "resid_sd": round(s, 3), "x_range": [round(min(p[0] for p in pts), 1), round(max(p[0] for p in pts), 1)]}


def corr(xs, ys):
    pts = [(x, y) for x, y in zip(xs, ys) if isinstance(x, float) and isinstance(y, float)]
    if len(pts) < 5:
        return None
    a, b = zip(*pts)
    try:
        return round(st.correlation(a, b), 2)
    except st.StatisticsError:
        return None


def athlete_means(tests, keys):
    """One record per athlete: the mean of each key over that athlete's tests."""
    by = defaultdict(list)
    for t in tests:
        by[t["aid"]].append(t)
    out = []
    for aid, ts in by.items():
        rec = {"aid": aid, "n_tests": len(ts), "gender": ts[0]["gender"], "group": ts[0]["group"]}
        for k in keys:
            v = clean([t["d"].get(k) for t in ts])
            rec[k] = float(st.mean(v)) if v else None
        out.append(rec)
    return out


def variance_components(tests, key):
    """One-way random effects over athletes: between- and within-athlete SD, ICC."""
    by = defaultdict(list)
    for t in tests:
        v = t["d"].get(key)
        if isinstance(v, float):
            by[t["aid"]].append(v)
    groups = [g for g in by.values() if g]
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 3 or n <= k:
        return None
    grand = st.mean(x for g in groups for x in g)
    ssb = sum(len(g) * (st.mean(g) - grand) ** 2 for g in groups)
    ssw = sum((x - st.mean(g)) ** 2 for g in groups for x in g)
    msb, msw = ssb / (k - 1), ssw / (n - k)
    n0 = (n - sum(len(g) ** 2 for g in groups) / n) / (k - 1)
    sb2 = max(0.0, (msb - msw) / n0)
    return {"athletes": k, "tests": n, "mean": round(grand, 4), "sd_between": round(math.sqrt(sb2), 4),
            "sd_within": round(math.sqrt(msw), 4), "icc": round(sb2 / (sb2 + msw), 2) if sb2 + msw else None,
            "sd_athlete_means": round(st.stdev([st.mean(g) for g in groups]), 4)}


# ---------------------------------------------------------------- analyses
def quality(tests, problems):
    q = {"files": len(tests), "parse_problems": dict(problems), "duplicates_dropped": sorted(DUPLICATES),
         "sheet3_copied": sorted(SHEET3_COPIED)}
    flags = Counter()
    kayak_flags = Counter()
    for t in tests:
        d = t["d"]
        fl = []
        if not t["steps"] or t["steps"][0][0] != 0:
            fl.append("no 0-load baseline row")
        if isnum(d["hr_base"]) and not 35 <= d["hr_base"] <= 110:
            fl.append("baseline HR outside 35-110")
        if isnum(d["hrmax"]) and not 150 <= d["hrmax"] <= 225:
            fl.append("HRmax outside 150-225")
        if isnum(d["hrmax"]) and isnum(d["step_hr_max"]) and d["step_hr_max"] > d["hrmax"] + 1:
            fl.append("step HR above Sheet3 HRmax")
        if isnum(d["vo2max"]) and not 25 <= d["vo2max"] <= 90:
            fl.append("VO2max outside 25-90")
        if d["height"] and not 1.45 <= d["height"] <= 2.10:
            fl.append("height outside 1.45-2.10 m")
        if d["mass"] and not 40 <= d["mass"] <= 130:
            fl.append("mass outside 40-130 kg")
        if t["BMI"] and d["bmi"] and abs(t["BMI"] - d["bmi"]) > 0.6:
            fl.append("reported BMI != mass/height^2")
        if isnum(d["vo2max"]) and isnum(d["vo2max_abs"]) and d["mass"]:
            if abs(d["vo2max"] * d["mass"] / 1000 - d["vo2max_abs"]) > 0.15:
                fl.append("VO2max rel x mass != abs (>0.15 L)")
        if d["hb"] and not 10 <= d["hb"] <= 20:
            fl.append("Hb outside 10-20 g/dL")
        if d["hct"] and not 30 <= d["hct"] <= 60:
            fl.append("Hct outside 30-60 %")
        if isnum(d["bla_base"]) and d["bla_base"] >= 2.0:
            fl.append("baseline lactate >= 2 mmol/L")
        p = [s[0] for s in exercise_steps(t)]
        if any(b <= a for a, b in zip(p, p[1:])):
            fl.append("load not increasing")
        if t["age"] is not None and not 12 <= t["age"] <= 70:
            fl.append("age outside 12-70")
        for f in fl:
            flags[f] += 1
            if t["group"] == "Kayak":
                kayak_flags[f] += 1
        t["flags"] = fl
    q["flags_all"] = dict(flags)
    q["flags_kayak"] = dict(kayak_flags)
    miss = {}
    for k in ("hr_base", "hrmax", "vo2max", "vo2max_abs", "lt_load", "lt_hr", "load_2mmol_lab", "height", "mass",
              "hb", "hct"):
        miss[k] = {"all": sum(1 for t in tests if not isinstance(t["d"].get(k), float)),
                   "kayak": sum(1 for t in tests if t["group"] == "Kayak" and not isinstance(t["d"].get(k), float))}
    q["missing"] = miss
    return q


KEYS = ["age", "hr_base", "hrmax", "height", "mass", "bmi", "vo2max", "vo2max_abs", "lt_load", "lt_wkg",
        "load_2mmol_lab", "load_2mmol", "load_4mmol", "peak_done", "peak_last", "lt_pct_hrmax", "lt_pct_hrr",
        "lt_pct_vo2", "lt_bla", "pct_hrr_2mmol", "pct_hrr_4mmol", "pct_hrmax_2mmol", "pct_hrmax_4mmol",
        "bla_base", "hb", "hct", "vo2_cost", "lt_pct_hrr_r55", "pct_hrr_2mmol_r55", "pct_hrr_4mmol_r55"]
POWER_KEYS = {"lt_load", "lt_wkg", "load_2mmol_lab", "load_2mmol", "load_4mmol", "peak_done", "peak_last", "vo2_cost"}


def kayak_analysis(tests):
    K = [t for t in tests if t["group"] == "Kayak" and t["gender"] == MALE]
    out = {"tests": len(K), "athletes": len({t["aid"] for t in K})}
    out["tests_per_athlete"] = sorted(Counter(t["aid"] for t in K).values(), reverse=True)
    out["years"] = dict(sorted(Counter(t["date"].year for t in K if t["date"]).items()))
    # protocol
    proto = defaultdict(list)
    for t in K:
        t["proto"] = kayak_protocol(t)
        proto[t["proto"]].append(t)
    out["protocols"] = {}
    for p, ts in proto.items():
        out["protocols"][p] = {
            "tests": len(ts), "years": sorted({t["date"].year for t in ts if t["date"]}),
            "start_load": describe([exercise_steps(t)[0][0] for t in ts], 0),
            "vo2_cost_ml_min_per_W": describe([t["d"]["vo2_cost"] for t in ts], 1),
            "peak_last": describe([t["d"]["peak_last"] for t in ts], 0),
            "vo2max": describe([t["d"]["vo2max"] for t in ts], 1)}
    starts = defaultdict(list)
    for t in proto["20W-steps"]:
        s0 = exercise_steps(t)[0][0]
        starts[int(round(s0 / 10.0) * 10)].append(t)
    out["start_load_groups_20W"] = {
        str(s): {"tests": len(ts), "years": sorted({t["date"].year for t in ts}),
                 "vo2max": describe([t["d"]["vo2max"] for t in ts], 1),
                 "lt_wkg": describe([t["d"]["lt_wkg"] for t in ts], 2),
                 "vo2_cost": describe([t["d"]["vo2_cost"] for t in ts], 1),
                 "age": describe([t["age"] for t in ts], 1)} for s, ts in sorted(starts.items())}
    by_year = defaultdict(list)
    for t in proto["20W-steps"]:
        by_year[t["date"].year].append(t)
    out["by_year_20W"] = {y: {"tests": len(ts), "vo2_cost": describe([t["d"]["vo2_cost"] for t in ts], 1)["mean"]
                              if describe([t["d"]["vo2_cost"] for t in ts], 1)["n"] else None,
                              "vo2max": describe([t["d"]["vo2max"] for t in ts], 1).get("mean"),
                              "lt_wkg": describe([t["d"]["lt_wkg"] for t in ts], 2).get("mean")}
                          for y, ts in sorted(by_year.items())}
    # blank out power values from the 5 W protocol
    for t in K:
        if t["proto"] != "20W-steps":
            for k in POWER_KEYS:
                t["d"][k] = None
    for t in K:
        d = t["d"]
        d["peak_over_lt"] = d["peak_done"] / d["lt_load"] if d["peak_done"] and d["lt_load"] else None
        d["load2_over_lt"] = d["load_2mmol"] / d["lt_load"] if d["load_2mmol"] and d["lt_load"] else None
        d["load4_over_lt"] = d["load_4mmol"] / d["lt_load"] if d["load_4mmol"] and d["lt_load"] else None
        d["hrr_gap_lt_2mmol"] = (d["lt_pct_hrr"] - d["pct_hrr_2mmol"]
                                 if isnum(d["lt_pct_hrr"]) and isnum(d["pct_hrr_2mmol"]) else None)
    ratio_keys = ["peak_over_lt", "load2_over_lt", "load4_over_lt", "hrr_gap_lt_2mmol"]
    rath = athlete_means(K, ratio_keys + ["vo2max", "lt_pct_hrr", "pct_hrr_2mmol", "pct_hrr_4mmol"])
    out["power_ratios_athlete"] = {k: describe([a[k] for a in rath], 3) for k in ratio_keys}
    out["offset_correlations_athlete"] = {
        "pct_hrr_2mmol~lt_pct_hrr": corr([a["pct_hrr_2mmol"] for a in rath], [a["lt_pct_hrr"] for a in rath]),
        "pct_hrr_4mmol~lt_pct_hrr": corr([a["pct_hrr_4mmol"] for a in rath], [a["lt_pct_hrr"] for a in rath]),
        "pct_hrr_2mmol~vo2max": corr([a["pct_hrr_2mmol"] for a in rath], [a["vo2max"] for a in rath]),
        "lt_pct_hrr~vo2max": corr([a["lt_pct_hrr"] for a in rath], [a["vo2max"] for a in rath])}
    out["lt_bla_minus_baseline"] = describe([t["d"]["lt_bla"] - t["d"]["bla_base"] for t in K
                                             if isnum(t["d"]["lt_bla"]) and isnum(t["d"]["bla_base"])], 2)
    bands = defaultdict(list)
    for t in K:
        hb, hm = t["d"]["hr_base"], t["d"]["hrmax"]
        if isnum(hb) and isnum(hm):
            for s in exercise_steps(t):
                lo = min(int((s[1] - hb) / (hm - hb) * 20) / 20, 0.95)
                bands[f"{lo:.2f}-{lo + .05:.2f}"].append(s[3])
    out["median_lactate_by_hrr_band"] = {k: {"steps": len(v), "median": round(st.median(v), 2)}
                                         for k, v in sorted(bands.items()) if len(v) >= 5}
    out["lt_bla_lab"] = describe([t["d"]["lt_bla"] for t in K], 2)
    out["lt_pct_hrmax_check"] = describe([(t["d"]["lt_pct_hrmax"] or 0) * 100 - (t["d"]["lt_pct_hrmax_lab"] or 0)
                                          for t in K if t["d"]["lt_pct_hrmax_lab"]], 2)
    ath = athlete_means(K, KEYS)
    out["athlete_level"] = {k: describe([a[k] for a in ath], 3 if k.startswith(("pct", "lt_pct")) and k != "lt_pct_vo2" else 2)
                            for k in KEYS}
    out["test_level"] = {k: describe([t["d"][k] for t in K], 3 if k.startswith(("pct", "lt_pct")) and k != "lt_pct_vo2" else 2)
                         for k in KEYS}
    ck = ["age", "hr_base", "hrmax", "height", "mass", "vo2max", "vo2max_abs", "lt_load", "peak_done", "lt_pct_hrr"]
    out["correlations_athlete_level"] = {a: {b: corr([x[a] for x in ath], [x[b] for x in ath]) for b in ck if b != a}
                                         for a in ck}
    out["mass_given_height_athlete"] = ols([a["height"] for a in ath], [a["mass"] for a in ath])
    out["mass_given_height_test"] = ols([t["d"]["height"] for t in K], [t["d"]["mass"] for t in K])
    out["hrmax_vs_age_test"] = ols([t["age"] for t in K], [t["d"]["hrmax"] for t in K])
    out["hrmax_vs_age_athlete"] = ols([a["age"] for a in ath], [a["hrmax"] for a in ath])
    out["vo2abs_given_mass_athlete"] = ols([a["mass"] for a in ath], [a["vo2max_abs"] for a in ath])
    out["lt_load_given_vo2abs_athlete"] = ols([a["vo2max_abs"] for a in ath], [a["lt_load"] for a in ath])
    out["peak_given_vo2abs_athlete"] = ols([a["vo2max_abs"] for a in ath], [a["peak_done"] for a in ath])
    hr_res = []
    for a in ath:
        if isinstance(a["age"], float) and isinstance(a["hrmax"], float):
            hr_res.append({"220-age": a["hrmax"] - (220 - a["age"]), "tanaka": a["hrmax"] - (208 - 0.7 * a["age"])})
    out["hrmax_formula_bias_athlete"] = {k: describe([r[k] for r in hr_res], 1) for k in ("220-age", "tanaka")}
    # zones vs lactate
    out["censoring_2mmol"] = dict(Counter(t["d"]["why_2mmol"] for t in K))
    out["censoring_4mmol"] = dict(Counter(t["d"]["why_4mmol"] for t in K))
    out["varcomp"] = {k: variance_components(K, k) for k in
                      ("lt_pct_hrr", "pct_hrr_2mmol", "pct_hrr_4mmol", "lt_pct_hrmax", "pct_hrmax_2mmol",
                       "pct_hrmax_4mmol", "hr_base", "hrmax", "vo2max", "mass", "lt_pct_vo2", "lt_pct_hrr_r55",
                       "pct_hrr_2mmol_r55", "pct_hrr_4mmol_r55", "lt_load", "vo2max_abs")}
    # where do the toolkit zone mid-points fall in lactate terms? Interpolate each test's lactate
    # at HRR 0.55..0.95 from the step HRs.
    zone_bla = defaultdict(list)
    for t in K:
        hb, hm = t["d"]["hr_base"], t["d"]["hrmax"]
        if not (isnum(hb) and isnum(hm)):
            continue
        ex = exercise_steps(t)
        pts = [((s[1] - hb) / (hm - hb), s[3]) for s in ex]
        for z, f in ((1, .55), (2, .65), (3, .75), (4, .85), (5, .95), ("Z3 top .80", .80), ("Z4 top .90", .90)):
            for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
                if x0 <= f <= x1 and x1 > x0:
                    zone_bla[str(z)].append(y0 + (f - x0) / (x1 - x0) * (y1 - y0))
                    break
    out["lactate_at_hrr"] = {z: describe(v, 2) for z, v in zone_bla.items()}
    # share of tests whose LT lies in each toolkit band
    bands = Counter()
    for a in ath:
        v = a["lt_pct_hrr"]
        if isinstance(v, float):
            bands["<0.70" if v < .7 else "0.70-0.80 (Z3)" if v < .8 else "0.80-0.90 (Z4)" if v < .9 else ">=0.90 (Z5)"] += 1
    out["lt_band_athletes"] = dict(bands)
    return out, K, ath


def longitudinal(K):
    by = defaultdict(list)
    for t in K:
        if t["date"]:
            by[t["aid"]].append(t)
    pairs = []
    ids = {}
    for aid, ts in by.items():
        if len(ts) < 2:
            continue
        ids[aid] = f"K{len(ids) + 1:02d}"
        ts.sort(key=lambda t: t["date"])
        for a, b in zip(ts, ts[1:]):
            dm = (b["date"] - a["date"]).days / 30.44
            p = {"athlete": ids[aid], "from": a["file"], "to": b["file"], "months": dm,
                 "age_mid": (a["age"] + b["age"]) / 2 if a["age"] and b["age"] else None}
            for k in ("vo2max", "vo2max_abs", "mass", "lt_load", "hrmax", "hr_base", "lt_pct_hrr", "peak_done"):
                va, vb = a["d"].get(k), b["d"].get(k)
                if isinstance(va, float) and isinstance(vb, float):
                    p["d_" + k] = vb - va
                    p["pct_" + k] = (vb / va - 1) * 100 if va else None
                    p["log_" + k] = math.log(vb / va) if va > 0 and vb > 0 else None
            p["same_start"] = (exercise_steps(a)[0][0] // 10) == (exercise_steps(b)[0][0] // 10)
            pairs.append(p)
    out = {"athletes_with_repeats": len(ids), "pairs": len(pairs),
           "months_between": describe([p["months"] for p in pairs], 1)}
    for k in ("vo2max", "vo2max_abs", "mass", "lt_load", "hrmax", "hr_base", "lt_pct_hrr", "peak_done"):
        allp = [p for p in pairs if "d_" + k in p]
        long_ = [p for p in allp if p["months"] >= 6]
        out[k] = {"all_pairs_change": describe([p["d_" + k] for p in allp], 3),
                  "all_pairs_pct": describe([p.get("pct_" + k) for p in allp], 2),
                  "per_year_pct_pairs_ge_6mo": describe([p["pct_" + k] * 12 / p["months"] for p in long_
                                                         if p.get("pct_" + k) is not None], 2),
                  "change_vs_months": ols([float(p["months"]) for p in allp], [p["pct_" + k] for p in allp
                                                                               if p.get("pct_" + k) is not None]
                                          if all(p.get("pct_" + k) is not None for p in allp) else []),
                  "change_vs_age": ols([p["age_mid"] for p in long_], [p["pct_" + k] * 12 / p["months"] for p in long_])}
        short = [p for p in allp if p["months"] < 3]
        if short:
            logs = [p["log_" + k] for p in short if p.get("log_" + k) is not None]
            diffs = [p["d_" + k] for p in short]
            out[k]["retest_lt_3mo"] = {
                "pairs": len(short), "athletes": len({p["athlete"] for p in short}),
                "mean_change": round(st.mean(diffs), 3),
                "typical_error": round(math.sqrt(sum(x * x for x in diffs) / len(diffs)) / math.sqrt(2), 3),
                "cv_pct": round(math.sqrt(sum(x * x for x in logs) / len(logs)) / math.sqrt(2) * 100, 2) if logs else None,
                "note": "root-mean-square of differences / sqrt(2); includes any real change"}
    # per-athlete slopes: athletes with >= 3 tests spanning >= 12 months
    slopes = defaultdict(list)
    for aid, ts in by.items():
        if len(ts) < 3:
            continue
        span = (ts[-1]["date"] - ts[0]["date"]).days / 365.25
        if span < 1:
            continue
        for k in ("vo2max", "lt_load", "mass"):
            xs = [(t["date"] - ts[0]["date"]).days / 365.25 for t in ts if isinstance(t["d"].get(k), float)]
            ys = [t["d"][k] for t in ts if isinstance(t["d"].get(k), float)]
            if len(xs) >= 3 and max(xs) - min(xs) >= 1:
                fit = ols(xs, ys)
                slopes[k].append({"athlete": ids[aid], "tests": len(xs), "span_years": round(max(xs) - min(xs), 1),
                                  "age_first": round(ts[0]["age"], 1), "slope_per_year": fit["slope"],
                                  "slope_pct_per_year": round(fit["slope"] / st.mean(ys) * 100, 2)})
    out["athlete_slopes"] = dict(slopes)
    out["pair_table"] = [{k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()
                          if not k.startswith("log_")} for p in pairs]
    return out


def sex_ratios(tests):
    keys = ["age", "vo2max", "vo2max_abs", "hrmax", "hr_base", "mass", "height", "bmi", "lt_load", "lt_wkg",
            "lt_pct_hrmax", "lt_pct_hrr", "lt_pct_vo2", "pct_hrr_2mmol", "pct_hrr_4mmol", "hb", "hct"]
    out = {}
    for sport in ("Rowing", "Cycling", "Running"):
        T = [t for t in tests if t["group"] == sport and t["gender"] in (MALE, FEMALE)]
        ath = athlete_means(T, keys)
        res = {}
        for k in keys:
            m = clean([a[k] for a in ath if a["gender"] == MALE])
            f = clean([a[k] for a in ath if a["gender"] == FEMALE])
            if len(m) >= 5 and len(f) >= 5:
                res[k] = {"M": describe(m, 3), "F": describe(f, 3), "ratio_F_M": round(st.mean(f) / st.mean(m), 3)}
        res["athletes"] = dict(Counter(a["gender"] for a in ath))
        res["tests"] = dict(Counter(t["gender"] for t in T))
        res["lt_load_unit"] = "km/h" if sport == "Running" else "W"
        out[sport] = res
    pooled = {}
    for k in keys:
        rs = [(out[s][k]["ratio_F_M"], out[s][k]["F"]["n"]) for s in out if k in out[s]]
        if rs:
            pooled[k] = {"mean_of_sport_ratios": round(st.mean(r for r, _ in rs), 3),
                         "female_n_weighted": round(sum(r * n for r, n in rs) / sum(n for _, n in rs), 3),
                         "range": [min(r for r, _ in rs), max(r for r, _ in rs)], "sports": len(rs)}
    out["pooled"] = pooled
    return out


def juniors(K):
    keys = ["age", "hr_base", "hrmax", "height", "mass", "bmi", "vo2max", "vo2max_abs", "lt_load", "lt_wkg",
            "peak_done", "lt_pct_hrmax", "lt_pct_hrr", "lt_pct_vo2", "pct_hrr_2mmol", "pct_hrr_4mmol", "hb"]
    out = {}
    for label, sel in (("under19", lambda a: a < 19), ("19plus", lambda a: a >= 19)):
        T = [t for t in K if t["age"] is not None and sel(t["age"])]
        ath = athlete_means(T, keys)
        out[label] = {"tests": len(T), "athletes": len(ath), **{k: describe([a[k] for a in ath], 3) for k in keys}}
    # athletes tested both as U19 and later as 19+: within-athlete change
    return out


def bloods(tests):
    out = {}
    for label, sel in (("all_M", lambda t: t["gender"] == MALE), ("all_F", lambda t: t["gender"] == FEMALE),
                       ("kayak_M", lambda t: t["gender"] == MALE and t["group"] == "Kayak")):
        T = [t for t in tests if sel(t)]
        ath = athlete_means(T, ["hb", "hct"])
        out[label] = {"hb_g_dl": describe([a["hb"] for a in ath], 2), "hct_pct": describe([a["hct"] for a in ath], 2),
                      "tests_with_hb": sum(1 for t in T if t["d"]["hb"]),
                      "within_athlete_hb": variance_components(T, "hb"),
                      "within_athlete_hct": variance_components(T, "hct")}
        hbs = clean([a["hb"] for a in ath])
        out[label]["hb_below_13_athletes"] = sum(1 for x in hbs if x < 13.0)
        out[label]["hb_below_12_athletes"] = sum(1 for x in hbs if x < 12.0)
    return out


def all_male_hrmax(tests):
    M = [t for t in tests if t["gender"] == MALE]
    F = [t for t in tests if t["gender"] == FEMALE]
    am = athlete_means(M, ["age", "hrmax", "hr_base"])
    af = athlete_means(F, ["age", "hrmax", "hr_base"])
    return {"male_all_sports_athlete": ols([a["age"] for a in am], [a["hrmax"] for a in am]),
            "female_all_sports_athlete": ols([a["age"] for a in af], [a["hrmax"] for a in af]),
            "male_age": describe([a["age"] for a in am], 1), "female_age": describe([a["age"] for a in af], 1),
            "male_hr_base": describe([a["hr_base"] for a in am], 1),
            "female_hr_base": describe([a["hr_base"] for a in af], 1)}


def run(data_dir):
    tests, problems = load(data_dir)
    for t in tests:
        t["d"] = derive(t)
    q = quality(tests, problems)
    kept = [t for t in tests if t["file"] not in DUPLICATES]
    q["tests_after_dedup"] = len(kept)
    q["counts"] = {f"{g} {s}": n for (g, s), n in sorted(Counter((t["group"], t["gender"]) for t in kept).items())}
    kay, K, ath = kayak_analysis(kept)
    res = {"quality": q, "kayak": kay, "longitudinal": longitudinal(K), "sex_ratios": sex_ratios(kept),
           "juniors": juniors(K), "bloods": bloods(kept), "hrmax_all": all_male_hrmax(kept),
           "kayak_flagged_tests": {t["file"]: t["flags"] for t in K if t["flags"]}, "fixes": dict(FIXES)}
    return res


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(here, "..", "data", "raw")
    out = None
    args = list(argv)
    if "--json" in args:
        i = args.index("--json")
        out = args[i + 1]
        del args[i:i + 2]
    if args:
        data_dir = args[0]
    res = run(data_dir)
    text = json.dumps(res, indent=1, default=str)
    if out:
        with open(out, "w") as fh:
            fh.write(text)
    else:
        print(text)


if __name__ == "__main__":
    main(sys.argv[1:])
