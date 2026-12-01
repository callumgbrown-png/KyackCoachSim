"""Calibration harness: plays demo matches and checks the simulated league against published figures.

    python3 calibrate.py                     200 seeds, 1 season each, all CPUs; writes docs/calibration.md
    python3 calibrate.py --seeds 20          quicker, noisier
    python3 calibrate.py --seasons 2 --workers 2 --json out.json --no-doc

Each seed is one demo match, played exactly like `python3 run.py --demo` (run.new_world and
run.play_turn every week, no AI calls, no files written). While it plays, the harness reads the world
(race results, training minutes, injuries, illnesses, true capacities, race-day form) and then
compares the league with on-water race times, Gao 2025 injury rates, Matzka 2022 training volume and
season change, and the taper literature. `calibration_rows()` returns the rows as data.

Only the harness's own process is touched at run time: World._meet is wrapped on each world
instance to read race-day form before the races; no repository file is changed.
Standard library only; deterministic for a given seed list.
"""
import argparse
import datetime as dt
import json
import math
import multiprocessing
import os
import statistics as st
import subprocess
import sys
import time
from pathlib import Path

import adaptation as ad
import athletes as ath
import physiology as ph

HERE = Path(__file__).resolve().parent
DOC_PATH = HERE / "docs" / "calibration.md"
STATUSES = ("PASS", "FAIL", "INFO", "ERROR")
DIST = (200, 500, 1000)

# ======================================================================== published targets
# Paddle UK Canoe Sprint 2025 Junior Selection Policy (FINAL 16.12.2024), Appendix A Table A (an image in
# the PDF, read for this harness). World-leading time (WLT) = mean of the best 40 times (seniors: World
# Cups, Europeans, Worlds; U23 and juniors: Europeans and Worlds).
PUK_URL = ("https://paddleuk.org.uk/wp-content/uploads/shared-files/british-canoeing-central-documents/"
           "Paddle-UK-Canoe-Sprint-2025-Junior-Selection-Policy-FINAL-16.12.24.pdf")
WLT = {  # (sex, distance): (senior, U23, junior) in seconds
    ("M", 200): (34.01, 34.69, 35.82), ("M", 500): (95.96, 98.40, 99.79), ("M", 1000): (204.00, 209.84, 214.10),
    ("W", 200): (38.93, 40.32, 41.29), ("W", 500): (107.63, 110.75, 113.40), ("W", 1000): (233.54, 238.55, 240.77),
}
# Same policy, Table B: junior A/B-final standard at Holme Pierrepont in good conditions = 1-6% off the
# junior WLT; the highlighted cells are the junior HPP course records.
HPP_JUNIOR_RECORD = {("M", 200): 36.89, ("M", 500): 103.78, ("M", 1000): 220.52,
                     ("W", 200): 42.53, ("W", 500): 115.67, ("W", 1000): 250.40}
# ICF canoe sprint world best times, 31 Oct 2024.
ICF_URL = "https://federations.canoeicf.com/sites/default/files/icf_world_best_times_31102024.pdf"
WORLD_BEST = {("M", 200): 33.38, ("M", 500): 95.04, ("M", 1000): 200.64,
              ("W", 200): 37.89, ("W", 500): 106.19, ("W", 1000): 229.42}
# Paddle UK Canoe Racing Year Book 2025, "Standards for Racing" (p. A10-A11): handicap row HC 0 =
# 3:30 / 1:38 / 35.66 s, each row +4 / +2 / +0.667 s, "perfect weather and water conditions".
# Ability classes A-D read from the chart (docs/research/evidence.md item 15).
YB_URL = "https://canoeingresults.com/wp-content/uploads/2026/05/2025-Canoe-Racing-Year-Book.pdf"
HC0 = {200: 35.66, 500: 98.0, 1000: 210.0}
HC_STEP = {200: (63.0 - 35.66) / 41, 500: 2.0, 1000: 4.0}
CLASS_HC = {("M", "senior"): (0, 24), ("M", "junior"): (5, 34),     # men's kayak A-D; boys' kayak A-D
            ("W", "senior"): (5, 31), ("W", "junior"): (11, 41)}    # women's kayak A-D; girls' kayak A-D
MEN_A_HC = (0, 4)                                                   # men's kayak class A
# Real British national championship winners, 2024 (Paddle UK results), to show how far weather moves
# domestic times: https://canoeingresults.com/wp-content/uploads/2025/02/UKSP2024-07.pdf (July) and
# https://canoeingresults.com/wp-content/uploads/2025/02/UKSP2024-06.pdf (June).
BRITISH_2024 = ("senior men K1 1000 4:06.23 (July) but Men A/B K1 1000 3:50.10 (June); senior men K1 500 1:48.90, "
                "K1 200 39.34; senior women K1 500 2:02.40, K1 200 47.51; U23 men K1 1000 3:58.01; U18 boys K1 500 "
                "1:55.24, K1 200 41.94")
W_OVER_M = {d: WLT[("W", d)][0] / WLT[("M", d)][0] for d in DIST}   # 1.145 / 1.122 / 1.145 (evidence item 17)
GAO = {"M": 0.74, "W": 1.02, "all": 0.90, "share": 53.9}             # Gao et al. 2025, kayak
MATZKA_HOURS = (12.3, 1.8)                                           # Matzka et al. 2022
SEASON_TARGET, SEASON_BAND = -4.0, (-7.0, -2.0)                      # Matzka 2022 paired change
TAPER_TARGET, TAPER_BAND = 2.5, (1.0, 4.0)                           # Mujika & Padilla 2003; Bosquet 2007
# Svendsen IS, Taylor IM, Tonnessen E, Bahr R, Gleeson M (2016), Br J Sports Med 50:809-815: 37 elite
# Norwegian cross-country skiers, 2007-2015: median 3.4 illness events and 19 illness days per athlete-year
# (any symptoms, most without long training loss). https://nih.brage.unit.no/nih-xmlui/bitstream/11250/2418620/1/BahrBJSM2016-2.pdf
SVENDSEN = {"events": 3.4, "days": 19}
SEASON_WEEKS = (9, 48)    # start of December to the championships: Matzka monitored December-August
JUNIOR_MAX, U23_MAX = 18, 22


# ======================================================================== playing one seed
def _fresh_time(a, dist):
    return ph.race_time([ath.capacities(a)], "K1", dist, a["gender"])


def _day_time(a, m, dist=1000):
    return ph.race_time([ad.race_day_capacities(ath.capacities(a), m)], "K1", dist, a["gender"])


def _group(age):
    return "junior" if age <= JUNIOR_MAX else "u23" if age <= U23_MAX else "senior"


def play_seed(args):
    """One demo match, as run.py --demo plays it. Returns compact data for the calibration rows."""
    seed, seasons = args
    import engine
    import run
    world = run.new_world(seed, seasons)
    record = {"seed": seed, "seasons": seasons, "demo": True, "models": dict(run.DEFAULT_MODELS),
              "notebooks": {cid: "" for cid in run.AI_CLUBS}, "log": []}
    out = {"seed": seed, "weeks": [], "injuries": [], "illnesses": [], "races": [], "season_change": [],
           "taper": [], "rank": {}}
    mult = {}                 # (season, turn) -> {athlete id: performance multiplier after training}
    orig_meet = world._meet

    def meet(entries, tactics=None):        # read race-day form after the week's training, before the first race
        key = (world.season, world.turn)
        for cid, events in entries.items():
            ids = {i for boats in events.values() for b in boats for i in b}
            for a in world.clubs[cid]["athletes"]:
                if a["id"] not in ids:
                    continue
                pre = [mult[k][a["id"]] for k in ((key[0], key[1] - 3), (key[0], key[1] - 2))
                       if k in mult and a["id"] in mult[k]]
                if not pre:
                    continue
                m = ad.performance_multiplier(a["ctl"], a["atl"])
                t_meet, t_pre, t_fresh = _day_time(a, m), _day_time(a, st.fmean(pre)), _day_time(a, 1.0)
                out["taper"].append((cid, 100 * (t_pre / t_meet - 1), 100 * (t_meet / t_fresh - 1)))
        return orig_meet(entries, tactics)
    world._meet = meet

    snap = {}
    while not world.finished:
        season, turn = world.season, world.turn
        if turn in SEASON_WEEKS:
            snap[(season, turn)] = {a["id"]: (cid, a["gender"], a["age"], _fresh_time(a, 1000), _fresh_time(a, 500))
                                    for cid, c in world.clubs.items() for a in c["athletes"]}
        record["log"].append(run.play_turn(world, record, True, record["models"]))
        record["log"] = record["log"][-1:]          # keep memory flat; nothing reads old entries
        if turn not in engine.MEETS:
            mult[(season, turn)] = {a["id"]: ad.performance_multiplier(a["ctl"], a["atl"])
                                    for c in world.clubs.values() for a in c["athletes"]}
        for cid, c in world.clubs.items():
            for a in c["athletes"]:
                minutes = (a.get("load_log") or {}).get("minutes", 0)
                out["weeks"].append((season, turn, cid, a["id"], a["gender"], a["age"], minutes))
                if a.get("hurt") == "injured":
                    out["injuries"].append((season, cid, a["id"], a["gender"]))
                elif a.get("hurt") == "ill":
                    out["illnesses"].append((season, cid, a["id"], a["gender"], a["health"]["ill"]))
    for season in range(1, seasons + 1):
        s0, s1 = snap.get((season, SEASON_WEEKS[0])), snap.get((season, SEASON_WEEKS[1]))
        if s0 and s1:
            for aid, (cid, g, age, t1000, t500) in s0.items():
                if aid in s1:
                    out["season_change"].append((cid, g, age, 100 * (s1[aid][3] / t1000 - 1),
                                                 100 * (s1[aid][4] / t500 - 1)))
    for r in world.results:
        factor = ph.CONDITION_FACTORS[r["conditions"]]
        for event, lanes in r["events"].items():
            sex, boat, dist = event.split("_")
            if boat != "K1" or not dist.isdigit():        # sprint races only
                continue
            for x in lanes:
                if x["time"] is not None:
                    out["races"].append((sex, int(dist), r["type"], x["reached"], x["place"], x["time"] / factor,
                                         x["ages"][0], x["club_id"]))
    order = [c["id"] for c in world.standings()]
    out["rank"] = {cid: order.index(cid) + 1 for cid in run.AI_CLUBS}
    out["clubs"] = {cid: c["name"] for cid, c in world.clubs.items()}
    return out


def play_all(seeds, seasons=1, workers=None, first_seed=1, verbose=False):
    jobs = [(s, seasons) for s in range(first_seed, first_seed + seeds)]
    workers = max(1, min(workers or os.cpu_count() or 1, len(jobs)))
    if workers == 1:
        return [play_seed(j) for j in jobs]
    out = []
    with multiprocessing.Pool(workers) as pool:
        for i, res in enumerate(pool.imap(play_seed, jobs, chunksize=1), 1):
            out.append(res)
            if verbose and i % 10 == 0:
                print(f"  {i}/{len(jobs)} seeds", file=sys.stderr, flush=True)
    return out


# ======================================================================== rows
def make_row(rid, name, target, sim, band=None, source="", status=None, note="", fmt="{:.2f}"):
    """band = (lo, hi), either may be None (open). No band -> INFO unless status is given."""
    if status is None:
        if band is None:
            status = "INFO"
        else:
            ok = isinstance(sim, (int, float)) and (band[0] is None or sim >= band[0]) \
                and (band[1] is None or sim <= band[1])
            status = "PASS" if ok else "FAIL"
    return {"id": rid, "name": name, "target": target, "sim": sim, "band": list(band) if band else None,
            "status": status, "source": source, "note": note, "fmt": fmt}


def _fmt(v, fmt):
    if v is None:
        return "-"
    if isinstance(v, (list, tuple)):
        return " / ".join(_fmt(x, fmt) for x in v)
    if isinstance(v, str):
        return v
    try:
        return fmt.format(v)
    except (ValueError, TypeError):
        return str(v)


def row_strings(r):
    lo, hi = r["band"] if r["band"] else (None, None)
    if lo is None and hi is None:
        band = "-"
    elif hi is None:
        band = f">= {_fmt(lo, r['fmt'])}"
    elif lo is None:
        band = f"<= {_fmt(hi, r['fmt'])}"
    else:
        band = f"{_fmt(lo, r['fmt'])} to {_fmt(hi, r['fmt'])}"
    return [r["id"], r["name"], _fmt(r["target"], r["fmt"]), _fmt(r["sim"], r["fmt"]), band, r["status"], r["source"]]


def _hc(dist, hc):
    return HC0[dist] + HC_STEP[dist] * hc


def _pct(v, ref):
    return 100 * (v / ref - 1)


def rows_times(data):
    races = [r for d in data for r in d["races"]]
    rows = []
    a_lo, a_hi = MEN_A_HC
    winners = {}
    for sex in ("M", "W"):
        for dist in DIST:
            wlt = WLT[(sex, dist)][0]
            win = [r[5] for r in races if r[0] == sex and r[1] == dist and r[2] in ("selection", "championships")
                   and r[3] == "final" and r[4] == 1]
            allt = [r[5] for r in races if r[0] == sex and r[1] == dist]
            if not win:
                continue
            winners[(sex, dist)] = st.median(win)
            # Band: men's class A of the Paddle UK chart (HC 0-4) as a share of the men's WLT, applied to both
            # sexes: national-meet winners in a club league should race like domestic A-class paddlers.
            lo, hi = _hc(dist, a_lo) / WLT[("M", dist)][0], _hc(dist, a_hi) / WLT[("M", dist)][0]
            rows.append(make_row(f"time.win.{sex}{dist}", f"National-meet K1 {dist} m winner, {sex} (median, calm-adjusted s)",
                                 wlt, winners[(sex, dist)], (wlt * lo, wlt * hi),
                                 "Paddle UK 2025 WLT; band = men's class A (HC 0-4) relative to WLT",
                                 note=f"{_pct(winners[(sex, dist)], wlt):+.1f}% vs WLT (band {_pct(lo * wlt, wlt):+.1f} to "
                                      f"{_pct(hi * wlt, wlt):+.1f}%); world best {WORLD_BEST[(sex, dist)]:.2f}; "
                                      f"fastest winner {min(win):.2f}; n={len(win)}"))
            hc = CLASS_HC[(sex, "senior")]
            rows.append(make_row(f"time.median.{sex}{dist}", f"All K1 {dist} m boats, {sex}: median (calm-adjusted s)",
                                 f"class A-D (HC {hc[0]}-{hc[1]})", st.median(allt), (_hc(dist, hc[0]), _hc(dist, hc[1])),
                                 "Paddle UK Year Book 2025 standards", fmt="{:.1f}",
                                 note=f"{_pct(st.median(allt), wlt):+.1f}% vs WLT; n={len(allt)}"))
    for sex in ("M", "W"):
        for grp in ("junior", "u23", "senior"):
            key = (sex, "junior" if grp == "junior" else "senior")
            meds, ok, parts = [], True, []
            for dist in DIST:
                v = [r[5] for r in races if r[0] == sex and r[1] == dist and _group(r[6]) == grp]
                if not v:
                    continue
                m = st.median(v)
                lo, hi = _hc(dist, CLASS_HC[key][0]), _hc(dist, CLASS_HC[key][1])
                ok &= lo <= m <= hi
                meds.append(m)
                idx = {"senior": 0, "u23": 1, "junior": 2}[grp]
                parts.append(f"{dist} m {_pct(m, WLT[(sex, dist)][idx]):+.0f}% vs {grp} WLT")
            if meds:
                rows.append(make_row(f"time.age.{sex}.{grp}", f"K1 median 200/500/1000 m, {sex} {grp} (s)",
                                     f"class A-D (HC {CLASS_HC[key][0]}-{CLASS_HC[key][1]})", meds, None,
                                     "Paddle UK Year Book 2025 standards", status="PASS" if ok else "FAIL",
                                     fmt="{:.1f}", note="; ".join(parts)))
    for dist in DIST:
        if ("M", dist) in winners and ("W", dist) in winners:
            ratio = winners[("W", dist)] / winners[("M", dist)]
            allm = st.median(r[5] for r in races if r[0] == "M" and r[1] == dist)
            allw = st.median(r[5] for r in races if r[0] == "W" and r[1] == dist)
            rows.append(make_row(f"time.ratio.{dist}", f"Women/men K1 {dist} m, national-meet winners", W_OVER_M[dist],
                                 ratio, (W_OVER_M[dist] * 0.98, W_OVER_M[dist] * 1.02),
                                 "Paddle UK 2025 WLT ratio (evidence item 17), +-2%", fmt="{:.3f}",
                                 note=f"all boats {allw / allm:.3f}; elite profiles "
                                      f"{ph.race_time([ph.ELITE['W']], 'K1', dist, 'W') / ph.race_time([ph.ELITE['M']], 'K1', dist, 'M'):.3f}"))
    return rows


def rows_health(data):
    rows = []
    hours = {"M": 0.0, "W": 0.0}
    for d in data:
        for w in d["weeks"]:
            hours[w[4]] += w[6] / 60.0
    inj = {"M": 0, "W": 0}
    for d in data:
        for i in d["injuries"]:
            inj[i[3]] += 1
    total_h = hours["M"] + hours["W"]
    rate_all = 1000 * (inj["M"] + inj["W"]) / total_h
    rows.append(make_row("injury.rate.all", "Injuries per 1000 training h, all", GAO["all"], rate_all,
                         (0.8 * GAO["all"], 1.2 * GAO["all"]), "Gao et al. 2025 (+-20%)",
                         note=f"{inj['M'] + inj['W']} injuries in {total_h:,.0f} h"))
    for g in ("M", "W"):
        r = 1000 * inj[g] / hours[g]
        rows.append(make_row(f"injury.rate.{g}", f"Injuries per 1000 training h, {'men' if g == 'M' else 'women'}",
                             GAO[g], r, (0.8 * GAO[g], 1.2 * GAO[g]), "Gao et al. 2025 (+-20%)"))
    # Per athlete-season: share injured, illness count and days.
    seasons = {}
    for d in data:
        for w in d["weeks"]:
            k = (d["seed"], w[0], w[2], w[3])
            s = seasons.setdefault(k, [0.0, 0, 0, 0])
            s[0] += w[6] / 60.0
        for i in d["injuries"]:
            seasons[(d["seed"], i[0], i[1], i[2])][1] += 1
        for i in d["illnesses"]:
            s = seasons[(d["seed"], i[0], i[1], i[2])]
            s[2] += 1
            s[3] += i[4]
    n = len(seasons)
    share = 100 * sum(1 for s in seasons.values() if s[1]) / n
    hpy = st.fmean(s[0] for s in seasons.values())
    consistent = 100 * st.fmean(1 - math.exp(-GAO["all"] / 1000 * s[0]) for s in seasons.values())
    rows.append(make_row("injury.share", "% of athletes injured per season, exposure-adjusted target", consistent, share,
                         (0.8 * consistent, 1.2 * consistent), "Gao 2025 rate x each athlete's hours (+-20%)",
                         fmt="{:.1f}", note=f"mean {hpy:.0f} training h per athlete-season"))
    rows.append(make_row("injury.share.raw", "% injured per season vs Gao's raw figure", GAO["share"], share, None,
                         "Gao et al. 2025 (kayak 48/89)", fmt="{:.1f}",
                         note="Gao's athletes trained about 28-39 h/week (1,400-2,000 h/yr); not reachable at club volume"))
    ill = st.fmean(s[2] for s in seasons.values())
    days = 7 * st.fmean(s[3] for s in seasons.values())
    rows.append(make_row("illness.rate", "Illnesses per athlete-season (each 1-2 weeks off)", "unverified", ill, None,
                         "game assumption (health.py); compare Svendsen 2016", fmt="{:.2f}",
                         note=f"~{days:.0f} days off per athlete-season; Svendsen 2016 elite skiers: median "
                              f"{SVENDSEN['events']} illness events and {SVENDSEN['days']} illness days per year "
                              "(any symptoms, mostly without whole weeks lost), so not a like-for-like target"))
    return rows


def rows_training(data):
    clubs = data[0]["clubs"]
    rows = []
    per, sen = {}, {}
    for d in data:
        for season, turn, cid, aid, g, age, minutes in d["weeks"]:
            if SEASON_WEEKS[0] <= turn < SEASON_WEEKS[1]:
                per.setdefault(cid, []).append(minutes / 60.0)
                if age > JUNIOR_MAX:
                    sen.setdefault(cid, []).append(minutes / 60.0)
    lo, hi = MATZKA_HOURS[0] - MATZKA_HOURS[1], MATZKA_HOURS[0] + MATZKA_HOURS[1]
    league = st.fmean(h for v in per.values() for h in v)
    rows.append(make_row("hours.league", "Training h/week, all athletes, Dec-Aug, league mean", MATZKA_HOURS[0], league,
                         (lo, hi), "Matzka et al. 2022 (12.3 +- 1.8 h, national-level juniors)"))
    for cid in sorted(per, key=lambda c: -st.fmean(per[c])):
        h = st.fmean(per[cid])
        rows.append(make_row(f"hours.{cid}", f"Training h/week, {clubs[cid]} ({cid})", MATZKA_HOURS[0], h, None,
                             "Matzka et al. 2022", note=f"seniors {st.fmean(sen[cid]):.1f} h; "
                                                        + ("inside" if lo <= h <= hi else "OUTSIDE")
                                                        + " 10.5-14.1"))
    return rows, {cid: st.fmean(v) for cid, v in per.items()}


def rows_season(data, club_hours):
    clubs = data[0]["clubs"]
    ch = {}
    for d in data:
        for cid, g, age, c1000, c500 in d["season_change"]:
            ch.setdefault(cid, []).append(c1000)
    lo, hi = MATZKA_HOURS[0] - MATZKA_HOURS[1], MATZKA_HOURS[0] + MATZKA_HOURS[1]
    ref = [cid for cid, h in club_hours.items() if lo <= h <= hi]
    which = f"clubs at 10.5-14.1 h/wk: {', '.join(ref)}"
    if not ref:              # nobody trains like the reference programme: judge the whole league
        ref, which = list(ch), "NO club trains 10.5-14.1 h/wk, so all clubs"
    vals = [v for cid in ref for v in ch.get(cid, [])]
    rows = [make_row("season.reference", "Season change, fresh K1 1000 m (Dec -> champs), reference-like clubs %",
                     SEASON_TARGET, st.fmean(vals) if vals else None, SEASON_BAND, "Matzka et al. 2022 (paired ~-4%)",
                     fmt="{:+.2f}", note=f"{which}; true capacities, no fatigue")]
    for cid in sorted(ch, key=lambda c: st.fmean(ch[c])):
        v = ch[cid]
        rows.append(make_row(f"season.{cid}", f"Season change, fresh K1 1000 m, {clubs[cid]} %", SEASON_TARGET,
                             st.fmean(v), None, "Matzka et al. 2022", fmt="{:+.2f}",
                             note=f"{club_hours[cid]:.1f} h/wk; 10-90th pct {sorted(v)[len(v) // 10]:+.1f} to "
                                  f"{sorted(v)[9 * len(v) // 10]:+.1f}%"))
    return rows


def rows_taper(data):
    clubs = data[0]["clubs"]
    tap = [t for d in data for t in d["taper"]]
    rows = [make_row("taper.gain", "Race-day gain vs 2-3 weeks before (K1 1000 m time) %", TAPER_TARGET,
                     st.fmean(t[1] for t in tap), TAPER_BAND, "Mujika & Padilla 2003 (~3%), Bosquet 2007 design",
                     fmt="{:+.2f}", note=f"{len(tap)} athlete-races; bots' meet-week load shape 0.55-0.95"),
            make_row("taper.fresh", "Race-day time vs fully fresh potential (K1 1000 m) %", 0.0,
                     st.fmean(t[2] for t in tap), None, "adaptation.performance_multiplier", fmt="{:+.2f}",
                     note="0 = all fatigue unmasked; steady training masks 8.5% of power (about +2.8% time)")]
    by = {}
    for cid, gain, fresh in tap:
        by.setdefault(cid, []).append((gain, fresh))
    for cid in sorted(by, key=lambda c: -st.fmean(g for g, _ in by[c])):
        rows.append(make_row(f"taper.{cid}", f"Race-day gain, {clubs[cid]} %", TAPER_TARGET,
                             st.fmean(g for g, _ in by[cid]), None, "Mujika & Padilla 2003", fmt="{:+.2f}",
                             note=f"vs fresh {st.fmean(f for _, f in by[cid]):+.2f}%"))
    return rows


def rows_fairness(data):
    above = [d["rank"]["claude"] < d["rank"]["codex"] for d in data]
    n = len(above)
    half = 100 * 1.96 * 0.5 / math.sqrt(n)
    share = 100 * sum(above) / n
    return [make_row("fairness.seats", "Claude seat finishes above Codex seat (both 'balanced' bot) %", 50.0, share,
                     None, "mirror test (information)", fmt="{:.1f}",
                     note=f"{n} seeds; 95% range for a fair coin {50 - half:.1f}-{50 + half:.1f}; "
                          f"mean places {st.fmean(d['rank']['claude'] for d in data):.2f} / "
                          f"{st.fmean(d['rank']['codex'] for d in data):.2f}")]


def calibration_rows(data):
    """All rows from the played seeds (list of play_seed results)."""
    out = []
    for fn in (rows_times, rows_health):
        try:
            out += fn(data)
        except Exception as e:     # keep the other rows if one group breaks
            out.append(make_row(fn.__name__, fn.__name__, "-", None, status="ERROR", note=f"{type(e).__name__}: {e}"))
    try:
        rows, club_hours = rows_training(data)
        out += rows + rows_season(data, club_hours)
    except Exception as e:
        out.append(make_row("training", "training/season", "-", None, status="ERROR", note=f"{type(e).__name__}: {e}"))
    for fn in (rows_taper, rows_fairness):
        try:
            out += fn(data)
        except Exception as e:
            out.append(make_row(fn.__name__, fn.__name__, "-", None, status="ERROR", note=f"{type(e).__name__}: {e}"))
    return out


# ======================================================================== what to tune
def recommendations(rows):
    """'What to tune and where' lines for every failing or borderline row (within 15% of a band edge)."""
    by = {r["id"]: r for r in rows}
    lines = []

    def border(r):
        if r["status"] != "PASS" or not r["band"] or None in r["band"] or not isinstance(r["sim"], (int, float)):
            return False
        lo, hi = r["band"]
        return min(r["sim"] - lo, hi - r["sim"]) < 0.15 * (hi - lo)

    flag = [r for r in rows if r["status"] in ("FAIL", "ERROR") or border(r)]
    times = [r for r in flag if r["id"].startswith(("time.win", "time.median", "time.age"))]
    if times:
        parts = []
        for r in times:
            sim = r["sim"] if not isinstance(r["sim"], list) else None
            if sim is not None and r["band"]:
                lo, hi = r["band"]
                tgt = (lo + hi) / 2
                power = (sim / tgt) ** 3          # cubic drag: power ratio needed for the band centre
                parts.append(f"`{r['id']}` {sim:.1f} s vs band centre {tgt:.1f} s ({'slower' if sim > tgt else 'faster'}; "
                             f"about {100 * (power - 1):+.0f}% power to reach it)")
            else:
                parts.append(f"`{r['id']}` ({r['status']}: {r['note']})")
        lines.append("- **Race-time level** (" + "; ".join(parts) + "). The level of every club athlete is set by "
                     "`engine.py PHYSIO_POTENTIAL = (22.0, 60/57)` (engine potential 40-97 -> 22-82 on the "
                     "adaptation scale) through `adaptation.py potential_fraction()` (0.6 + 0.45 x potential/100) and "
                     "the start at `engine.py HABITUAL_START` (60% of the reference week). Too slow: raise the "
                     "PHYSIO_POTENTIAL intercept (each +10 points is about +4.5% ceiling power, about -1.5% time); too "
                     "fast: lower it. Juniors only: `athletes.py age_power_factor` / `JUNIOR_REF_AGE` and "
                     "`adaptation.py MATURATION`.")
    gaps = {}
    for sex in ("M", "W"):
        for d in DIST:
            r = by.get(f"time.win.{sex}{d}")
            if r and isinstance(r["sim"], (int, float)):
                gaps.setdefault(d, []).append(_pct(r["sim"], WLT[(sex, d)][0]))
    if 200 in gaps and 1000 in gaps and st.fmean(gaps[200]) - st.fmean(gaps[1000]) > 3:
        lines.append(f"- **Distance profile**: winners are {st.fmean(gaps[200]):+.1f}% off WLT at 200 m but "
                     f"{st.fmean(gaps[1000]):+.1f}% at 1000 m, so sprint capacities (W' and fmax) sit low relative to cp. "
                     "The bots' weeks (`bots.py PHASE_WEEKS`) have one gym and at most one sprint/VO2 session, and "
                     "`adaptation.py FLOOR_FRAC` (W' 0.55, fmax 0.50) with `DOSE_MIX` decide how far W'/fmax fall on "
                     "low sprint doses. Raise the sprint/gym content of the bot weeks, or raise FLOOR_FRAC for wprime/fmax "
                     "(e.g. 0.55 -> 0.65), or give W' a small endurance share in `DOSE_MIX['wprime']` (0.15 -> 0.3).")
    r = next((by[i] for i in ("time.ratio.200", "time.ratio.500", "time.ratio.1000") if by.get(i) in flag), None)
    if r:
        bad = [by[i] for i in ("time.ratio.200", "time.ratio.500", "time.ratio.1000") if by.get(i) in flag]
        txt = "; ".join(f"`{b['id']}` {b['sim']:.3f} vs {b['target']:.3f}" for b in bad)
        lines.append(f"- **Women/men ratio** ({txt}). The elite profiles are fitted to `engine.py BOATS` (copied in "
                     "`physiology.py ELITE_TIMES`): women's K1 1000 232.0 s is only 1.121 x the men's 207.0 s, but the "
                     "Paddle UK WLT ratio is 1.145, so set women's K1 1000 to about 237 s (207 x 1.145) in both tables "
                     "and rerun `python3 physiology.py` to refit `ELITE['W']` and `DRAG`. If club ratios differ from "
                     "the elite ratio, the women's club level comes from the same PHYSIO_POTENTIAL mapping (no "
                     "separate women's constant exists).")
    for rid in ("injury.rate.all", "injury.rate.M", "injury.rate.W", "injury.share"):
        r = by.get(rid)
        if r in flag:
            g = {"injury.rate.M": "M", "injury.rate.W": "W"}.get(rid)
            ratio = r["sim"] / r["target"]
            norm = f"`health.py INJURY_NORMALISER['{g}']`" if g else "`health.py INJURY_NORMALISER` (M 4.83, W 4.67)"
            lines.append(f"- **{rid}** {r['sim']:.2f} vs {r['target']:.2f}: multiply {norm} by about {ratio:.2f} "
                         f"({'fewer' if ratio > 1 else 'more'} injuries). The normalisers were fitted on "
                         "health.REFERENCE_PLANS at about 12 h/week; the bots' different weekly shape (4-week cycle, "
                         "spikes after easy weeks) changes the load multipliers, so refit with health.calibrate() on "
                         "the bots' plans or accept the drift.")
    r = by.get("hours.league")
    if r in flag:
        lines.append(f"- **Training volume** league mean {r['sim']:.1f} h/week vs {r['target']}: scale "
                     "`bots.py PERSONALITIES[...]['volume']` (grinder 1.35 ... cautious 0.95) or the session lengths in "
                     "`bots.py PHASE_WEEKS` (about 14 h planned at load 1.0); missed sessions come from `life.py` "
                     "compliance and timetables.")
    r = by.get("season.reference")
    if r in flag:
        sim = r["sim"]
        hours = by.get("hours.league")
        low = hours and hours["sim"] < MATZKA_HOURS[0] - MATZKA_HOURS[1]
        lines.append(f"- **Season change** {sim if sim is None else f'{sim:+.2f}%'} vs -4%: athletes start at "
                     "equilibrium with `engine.py HABITUAL_START` = 0.6 reference weeks, so a season only improves "
                     "them if its dose is clearly above that. "
                     + ("Here the league trains too little (see hours.league), so first raise the bots' volume; the "
                        "Matzka fit (`adaptation.py PARAMS['rate']['cp']` 0.0711) assumes the full 12 h reference week. "
                        if low else "")
                     + ("Gains too small: lower HABITUAL_START (e.g. 0.6 -> 0.45, more headroom) or raise "
                        "PARAMS['rate']['cp']." if sim is not None and sim > SEASON_BAND[1] else
                        "Gains too large: raise HABITUAL_START or lower PARAMS['rate']['cp']." if sim is not None else ""))
    r = by.get("taper.gain")
    if r in flag:
        lines.append(f"- **Taper** {r['sim']:+.2f}% vs +1 to +4%: the size is `adaptation.py PARAMS['mask']` (0.0854, "
                     "power masked by steady training) and `TAPER_R0` (0.6); the bots' depth is `bots.py TAPER_ARMS` "
                     "and the meet-week shapes in `bots.decide` (0.55 / 0.75, pre-meet 0.8 / 0.9). "
                     + ("Too small: deepen the bots' tapers or raise mask." if r["sim"] < TAPER_BAND[0] else
                        "Too large: lower mask."))
    for r in flag:
        if r["status"] == "ERROR":
            lines.append(f"- `{r['id']}` crashed: {r['note']}")
    if not lines:
        lines.append("- Nothing fails and nothing is within 15% of a band edge.")
    return lines


# ======================================================================== output
def summary(rows):
    return {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}


def table(rows, markdown=False):
    head = ["row", "name", "target", "simulated", "band", "status", "source"]
    body = [row_strings(r) for r in rows]
    if markdown:
        return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                         + ["| " + " | ".join(c.replace("|", "\\|") for c in line) + " |" for line in body])
    widths = [min(60 if i in (1, 6) else 999, max(len(head[i]), *(len(line[i]) for line in body)))
              for i in range(len(head))]
    fit = lambda line: "  ".join((c if len(c) <= widths[i] else c[:widths[i] - 1] + "~").ljust(widths[i])
                                 for i, c in enumerate(line))
    return "\n".join([fit(head), "  ".join("-" * w for w in widths)] + [fit(line) for line in body])


def commit_hash():
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE, capture_output=True, text=True,
                             timeout=10).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=HERE,
                               capture_output=True, text=True, timeout=10).stdout.strip()
        return (sha or "unknown") + (" (with uncommitted changes)" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def write_markdown(rows, meta, path=DOC_PATH):
    s = summary(rows)
    lines = [
        "# Calibration results", "",
        "Generated by `python3 calibrate.py`: demo matches (run.py --demo rules: the 'balanced' bot in both AI seats, "
        "the six learning rival bots elsewhere) checked against published figures. Rerun the script instead of "
        "editing this file.", "",
        f"- Date: {meta['date']}",
        f"- Commit: {meta['commit']}",
        f"- Seeds: {meta['seeds']} (seeds {meta['first_seed']}-{meta['first_seed'] + meta['seeds'] - 1}), "
        f"{meta['seasons']} season(s) each, {meta['workers']} worker(s)",
        f"- Run time: {meta['seconds']:.0f} s",
        f"- Rows: {len(rows)}; " + ", ".join(f"{k} {v}" for k, v in s.items() if v), "",
        "Times are calm-adjusted: each race time is divided by its weather's time factor "
        "(`physiology.CONDITION_FACTORS`), so they compare with the 'perfect conditions' Paddle UK chart. "
        "INFO rows are reported without a pass band.", "",
        table(rows, markdown=True), "",
        "## Notes per row", "",
    ]
    lines += [f"- `{r['id']}`: {r['note']}" for r in rows if r["note"]]
    lines += ["", "## What to tune and where", ""] + recommendations(rows)
    lines += [
        "", "## Targets and bands", "",
        "| K1 | Men senior / U23 / junior WLT (s) | Women senior / U23 / junior WLT (s) | ICF world best M / W (s) | "
        "Junior HPP record M / W (s) | Men's class A (HC 0-4) (s) |",
        "|---|---|---|---|---|---|",
    ]
    for d in DIST:
        lines.append(f"| {d} m | {' / '.join(f'{x:.2f}' for x in WLT[('M', d)])} | {' / '.join(f'{x:.2f}' for x in WLT[('W', d)])}"
                     f" | {WORLD_BEST[('M', d)]:.2f} / {WORLD_BEST[('W', d)]:.2f} | {HPP_JUNIOR_RECORD[('M', d)]:.2f} / "
                     f"{HPP_JUNIOR_RECORD[('W', d)]:.2f} | {_hc(d, 0):.2f}-{_hc(d, 4):.2f} |")
    lines += [
        "",
        "- **National-meet winners** (selection regattas and championships, finals): the league is 8 club squads, "
        "so its winners should race like British domestic class-A paddlers, not like the world's best. Band = the "
        "men's class A times of the Paddle UK chart (HC 0-4) expressed relative to the senior WLT (+2.9 to +10.8% "
        "at 1000 m, +2.1 to +10.5% at 500 m, +4.9 to +12.7% at 200 m), used for both sexes. The lower edge also keeps "
        "winners above the U23 WLT gap (Paddle UK: senior to U23 +2.0-3.6%).",
        "- **All boats, by age**: medians inside the classes A-D of the chart (men HC 0-24, women 5-31, boys 5-34, "
        "girls 11-41). Wide on purpose: club racing spans all four classes.",
        "- **Women/men ratio**: national-meet winners vs the Paddle UK WLT ratio, +-2% as in the realism plan.",
        "- **Injuries**: per 1000 training hours, +-20% (Gao et al. 2025, Front Public Health 13:1608987: kayak 0.90, "
        "men 0.74, women 1.02). % injured per season is checked against 1 - exp(-0.90 x hours/1000) per athlete, "
        "because Gao's 53.9% came from 28-39 h/week of training.",
        "- **Training hours**: Matzka et al. 2022 (12.3 +- 1.8 h/week, German national-level juniors), December to "
        "the championships, all athletes.",
        "- **Season change**: fresh K1 1000 m time from each athlete's true capacities (physiology.race_time, no "
        "fatigue) at the start of week 9 (December) and week 48 (championships), averaged over the clubs that train "
        "10.5-14.1 h/week; target -4% (Matzka 2022 paired change), band -2 to -7%.",
        "- **Taper**: for every athlete entered at a meet, the K1 1000 m time with race-day form "
        "(adaptation.performance_multiplier from CTL/ATL just before the first race) vs the mean form of the 3rd and "
        "2nd weeks before the meet; target +2.5% (Mujika & Padilla 2003: about 3%, 0.5-6%; Bosquet 2007 design), "
        "band +1 to +4%.",
        f"- **British winners for scale**: {BRITISH_2024}. Too weather-dependent to be bands.",
        f"- Sources: Paddle UK WLT and junior records {PUK_URL}; ICF world bests {ICF_URL}; Paddle UK Year Book {YB_URL}.",
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seeds", type=int, default=200)
    ap.add_argument("--seasons", type=int, default=1)
    ap.add_argument("--workers", type=int, default=None, help=f"processes (default os.cpu_count() = {os.cpu_count()})")
    ap.add_argument("--first-seed", type=int, default=1)
    ap.add_argument("--json", type=Path, help="also write rows and meta as JSON")
    ap.add_argument("--no-doc", action="store_true", help="do not write docs/calibration.md")
    args = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    workers = max(1, min(args.workers or os.cpu_count() or 1, args.seeds))
    t0 = time.time()
    data = play_all(args.seeds, args.seasons, workers, args.first_seed, verbose=True)
    rows = calibration_rows(data)
    meta = {"date": dt.date.today().isoformat(), "commit": commit_hash(), "seeds": args.seeds,
            "first_seed": args.first_seed, "seasons": args.seasons, "workers": workers, "seconds": time.time() - t0}
    print(table(rows))
    print("\n" + ", ".join(f"{k} {v}" for k, v in summary(rows).items() if v) + f"  ({meta['seconds']:.0f} s)")
    print("\nWhat to tune and where:\n" + "\n".join(recommendations(rows)))
    if args.json:
        args.json.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf-8")
    if not args.no_doc:
        write_markdown(rows, meta)
        print(f"\nwrote {DOC_PATH.relative_to(HERE)}")
    return 1 if summary(rows)["FAIL"] or summary(rows)["ERROR"] else 0


if __name__ == "__main__":
    sys.exit(main())
