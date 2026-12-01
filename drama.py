"""Athlete stories, the knockout Club Cup and shared surprises.

Everything is drawn from the match seed, so replays are exact. Fairness: surprises, breakthroughs and
slumps hit every club in the same week, on the athlete in the same squad slot. All numbers are game
assumptions.
"""

CUP_WEEKS = (7, 14, 21)                       # the three winter races: quarter-finals, semi-finals, final
CUP_ROUNDS = ("quarter-final", "semi-final", "final")
CUP_MONEY, CUP_REPUTATION, CUP_POINTS = 3000, 6.0, 20
SURPRISE_CHANCE = 0.12                        # a shared event, in weeks without a meet
FORM_CHANCE = 0.16                            # a breakthrough or slump, in weeks without a meet
BREAKTHROUGH_CP, SLUMP_CP = 1.015, 0.99
CLOSE_FINISH = 0.4                            # seconds: a K1 finish this close can start a rivalry
COMEBACK_WEEKS = 10
EXCHANGES_KEPT = 12                           # recent statements aimed at a rival
PLAYOFF_BONUS = (15, 10, 5, 0)               # Grand Final head start for the 1st to 4th qualifier
STAKE = 600                                   # money that changes hands on a call-out
CALLOUT_REPUTATION, PICK_REPUTATION = 2.0, 1.5

PERSONALITIES = {
    "big-race performer": "lifts for championships and selection races",
    "nervous starter": "feels the pressure at championships and selection races",
    "showman": "medals bring the club extra attention",
    "quiet worker": "grows to trust the coach",
    "fiery competitor": "takes defeats hard and wins well",
    "steady": "rarely rattled",
}


def personality(world, club, athlete):
    """An athlete's visible personality, worked out from the seed alone. Original squads share it by squad
    slot; juniors who join later draw their own."""
    number, squad = int(athlete["id"][1:]), len(club["athletes"])
    key = ((number - 1) % squad,) if number <= squad * len(world.clubs) else ("junior", athlete["id"])
    return world.rng("personality", *key).choice(list(PERSONALITIES))


def _bump(athlete, key, change, low=0.0, high=100.0):
    athlete[key] = max(low, min(high, athlete[key] + change))


def _headline(world, text):
    world.headlines.append(text)


def weekly(world):
    """Before this week's training: perhaps a surprise and perhaps a breakthrough or slump."""
    from engine import MEETS
    if world.turn in MEETS:
        return
    rng = world.rng("surprise", world.season, world.turn)
    clubs = list(world.clubs.values())
    now = world.week_index()
    if rng.random() < SURPRISE_CHANCE:
        summer = 31 <= world.turn <= 48
        kind = rng.choice(["storm", "funding_cut", "windfall", "visit"] + (["heatwave"] * 2 if summer else []))
        for club in clubs:
            if kind in ("storm", "heatwave"):
                for a in club["athletes"]:
                    a.setdefault("effects", []).append({"kind": "load", "from": now, "to": now,
                                                        "value": 0.75 if kind == "storm" else 0.85})
            elif kind == "funding_cut":
                club["money"] -= min(600, max(0, club["money"]))
            elif kind == "windfall":
                club["money"] += 900
            else:
                for a in club["athletes"]:
                    _bump(a, "morale", 6)
        _headline(world, {
            "storm": "STORM: gales batter every club's water, and training is cut by a quarter this week.",
            "heatwave": "HEATWAVE: every club shortens training this week.",
            "funding_cut": "FUNDING CUT: the regional grant shrinks and every club loses up to 600.",
            "windfall": "WINDFALL: a lottery grant gives every club 900.",
            "visit": "INSPIRATION: a retired champion tours the clubs and lifts every squad.",
        }[kind])
    if rng.random() < FORM_CHANCE:
        slot = int(rng.random() * min(len(c["athletes"]) for c in clubs))
        up = rng.random() < 0.6
        for club in clubs:
            a = club["athletes"][slot]
            a["cp"] *= BREAKTHROUGH_CP if up else SLUMP_CP
            _bump(a, "morale", 14 if up else -14)
            club["news"].append(f"{a['name']} has {'a breakthrough in training' if up else 'hit a slump'}.")
        named = ", ".join(c["athletes"][slot]["name"] for c in clubs[:3])
        _headline(world, (f"BREAKTHROUGH week: {named} and their rivals in the same squad place take a step forward."
                          if up else f"SLUMP week: {named} and their rivals in the same squad place lose form."))


def _club_id(world, name, own):
    """The rival a coach named (full club name, any case), or None."""
    wanted = " ".join(str(name or "").split()).lower()
    return next((cid for cid, c in world.clubs.items() if cid != own and c["name"].lower() == wanted), None)


def banter(world, clean):
    """Press statements a coach aims at one rival ("reply_to"), so the rival can answer next week."""
    for cid, club in world.clubs.items():
        target = _club_id(world, clean[cid]["reply_to"], cid)
        if target and clean[cid]["press"]:
            world.exchanges.append({"season": world.season, "turn": world.turn, "week": world.week_index(),
                                    "from": club["name"], "to": world.clubs[target]["name"],
                                    "text": clean[cid]["press"]})
    del world.exchanges[:-EXCHANGES_KEPT]


def aimed_at(world, cid):
    """What rivals said to this club last week, as [who, words]."""
    name = world.clubs[cid]["name"]
    return [[x["from"], x["text"]] for x in world.exchanges
            if x["to"] == name and x["week"] == world.week_index() - 1]


def declare(world, clean):
    """Call-outs and predictions for the next meet. A call-out stands until that meet; the latest
    prediction counts."""
    for cid, club in world.clubs.items():
        target = _club_id(world, clean[cid]["challenge"], cid)
        if target and cid not in world.challenges and club["money"] >= STAKE:
            world.challenges[cid] = target
            _headline(world, f"CALL-OUT: {club['name']} challenge {world.clubs[target]['name']} to beat them "
                             f"at the next race, with {STAKE} on the line.")
        pick = _club_id(world, clean[cid]["prediction"], None)
        if pick:
            world.picks[cid] = pick


def _settle(world, earned, only=None):
    """After a meet: pay out call-outs and mark predictions."""
    name = lambda cid: world.clubs[cid]["name"]
    for cid, target in sorted(world.challenges.items()):
        if only is not None and not {cid, target} <= set(only):
            _headline(world, f"CALL-OUT VOID: {name(cid)} and {name(target)} do not both race; no money moves.")
            continue
        mine, theirs = earned.get(cid, 0), earned.get(target, 0)
        if mine == theirs:
            _headline(world, f"CALL-OUT DRAWN: {name(cid)} and {name(target)} both score {mine}; no money moves.")
            continue
        winner, loser = (cid, target) if mine > theirs else (target, cid)
        paid = min(STAKE, max(0, world.clubs[loser]["money"]))
        world.clubs[loser]["money"] -= paid
        world.clubs[winner]["money"] += paid
        for who, change in ((winner, CALLOUT_REPUTATION), (loser, -CALLOUT_REPUTATION / 2)):
            world.clubs[who]["reputation"] = max(0.0, min(100.0, world.clubs[who]["reputation"] + change))
        _headline(world, f"CALL-OUT SETTLED: {name(winner)} beat {name(loser)} {max(mine, theirs)}-{min(mine, theirs)} "
                         f"and take {paid}.")
    world.challenges = {}
    best = max(earned.values(), default=0)
    right = []
    for cid, pick in sorted(world.picks.items()):
        record = world.pick_record.setdefault(cid, [0, 0])
        record[1] += 1
        if best > 0 and earned.get(pick, 0) == best:
            record[0] += 1
            world.clubs[cid]["reputation"] = min(100.0, world.clubs[cid]["reputation"] + PICK_REPUTATION)
            right.append(f"{name(cid)} ({record[0]} of {record[1]})")
    if right:
        _headline(world, "CALLED IT: " + ", ".join(right) + " predicted the top scorer.")
    world.picks = {}


def duel_view(world):
    """Open call-outs and everyone's prediction record, with club names. Open predictions stay private."""
    name = lambda cid: world.clubs[cid]["name"]
    return {"open_callouts": [[name(a), name(b)] for a, b in sorted(world.challenges.items())],
            "prediction_records": {name(c): f"{r[0]} of {r[1]}" for c, r in sorted(world.pick_record.items())},
            "stake": STAKE}


def before_meet(world, meet_type):
    """Personalities show when the pressure is on."""
    if meet_type not in ("selection", "championships", "grand_final"):
        return
    clubs = world.clubs.values()
    if meet_type == "grand_final":                 # only the qualifiers feel it
        seed_playoff(world)
        clubs = [world.clubs[c] for c in world.playoff["seeds"]]
    for club in clubs:
        for a in club["athletes"]:
            kind = personality(world, club, a)
            if kind == "big-race performer":
                _bump(a, "morale", 5)
            elif kind == "nervous starter":
                _bump(a, "morale", -5)


def playoff_order(world):
    """Clubs in the order they would qualify for the Grand Final today."""
    return sorted(world.clubs, key=lambda c: (-world.clubs[c]["season_points"], -world.clubs[c]["reputation"],
                                              world.rng("seed-tie", world.season, c).random()))


def seed_playoff(world):
    """Fix this season's qualifiers (once)."""
    if world.playoff is None or world.playoff["season"] != world.season:
        world.playoff = {"season": world.season, "seeds": playoff_order(world)[:len(PLAYOFF_BONUS)],
                         "scores": {}, "winner": None}


def _grand_final(world, earned):
    """Head start plus Grand Final points decides the season champion."""
    final = world.playoff
    seeds = final["seeds"]
    final["scores"] = {cid: PLAYOFF_BONUS[i] + earned.get(cid, 0) for i, cid in enumerate(seeds)}
    final["winner"] = max(seeds, key=lambda c: (final["scores"][c], -seeds.index(c)))   # a tie goes to the higher seed
    line = ", ".join(f"{world.clubs[c]['name']} {final['scores'][c]}"
                     for c in sorted(seeds, key=lambda c: -final["scores"][c]))
    _headline(world, f"{world.clubs[final['winner']]['name']} WIN THE GRAND FINAL and the season title! {line}.")


def playoff_view(world):
    """The race to the Grand Final as plain data, with club names."""
    from engine import MEETS
    week = next(w for w, m in MEETS.items() if m[1] == "grand_final")
    final = world.playoff if world.playoff and world.playoff["season"] == world.season else None
    order = final["seeds"] if final else playoff_order(world)[:len(PLAYOFF_BONUS)]
    name = lambda cid: world.clubs[cid]["name"]
    cut = playoff_order(world)[len(PLAYOFF_BONUS) - 1:len(PLAYOFF_BONUS) + 1]
    return {"week": week, "places": len(PLAYOFF_BONUS), "confirmed": bool(final),
            "qualifiers": [{"club": name(c), "season_points": world.clubs[c]["season_points"],
                            "head_start": PLAYOFF_BONUS[i]} for i, c in enumerate(order)],
            "first_club_out": None if final or len(cut) < 2 else
                              {"club": name(cut[1]), "points_behind":
                               world.clubs[cut[0]]["season_points"] - world.clubs[cut[1]]["season_points"]},
            "scores": {name(c): s for c, s in (final["scores"].items() if final else [])},
            "winner": name(final["winner"]) if final and final["winner"] else None}


def new_cup(world):
    ids = list(world.clubs)
    world.rng("cup-draw", world.season).shuffle(ids)
    return {"season": world.season, "round": 0, "ties": [ids[i:i + 2] for i in range(0, len(ids) - 1, 2)],
            "results": [], "winner": None}


def _cup_round(world, report, earned):
    if world.cup is None or world.cup["season"] != world.season:
        world.cup = new_cup(world)
    cup = world.cup
    if cup["winner"] or report["turn"] not in CUP_WEEKS or CUP_WEEKS.index(report["turn"]) != cup["round"]:
        return
    finals = {cid: sum(x["club_id"] == cid and x["reached"] == "final" for lanes in report["events"].values()
                       for x in lanes) for cid in world.clubs}
    name = lambda cid: world.clubs[cid]["name"]
    winners = []
    for a, b in cup["ties"]:
        score = lambda cid: (earned.get(cid, 0), finals[cid], world.clubs[cid]["reputation"], name(cid))
        win, lose = (a, b) if score(a) >= score(b) else (b, a)
        winners.append(win)
        how = f"{earned.get(win, 0)} pts to {earned.get(lose, 0)}"
        if earned.get(win, 0) == earned.get(lose, 0):
            how += f", {finals[win]} finalists to {finals[lose]}"
        line = f"CLUB CUP {CUP_ROUNDS[cup['round']]}: {name(win)} knock out {name(lose)} ({how})."
        cup["results"].append(line)
        _headline(world, line)
    cup["round"] += 1
    if len(winners) == 1:
        cup["winner"] = winners[0]
        club = world.clubs[winners[0]]
        club["money"] += CUP_MONEY
        club["reputation"] = min(100.0, club["reputation"] + CUP_REPUTATION)
        club["points"] += CUP_POINTS
        club["season_points"] += CUP_POINTS
        _headline(world, f"{club['name']} WIN THE CLUB CUP: {CUP_POINTS} league points and {CUP_MONEY}!")
    else:
        cup["ties"] = [winners[i:i + 2] for i in range(0, len(winners) - 1, 2)]


def after_meet(world, report, earned):
    """Cup ties, comebacks, rivalries and what medals mean to each personality."""
    _cup_round(world, report, earned)
    grand = report["type"] == "grand_final"
    _settle(world, earned, world.playoff["seeds"] if grand else None)
    if grand:
        _grand_final(world, earned)
    elif report["type"] == "championships":
        seed_playoff(world)
        _headline(world, "GRAND FINAL line-up: " + ", ".join(
            f"{world.clubs[c]['name']} (+{PLAYOFF_BONUS[i]})" for i, c in enumerate(world.playoff["seeds"])) + ".")
    now = world.week_index()
    people = {a["name"]: (club, a) for club in world.clubs.values() for a in club["athletes"]}
    for event, lanes in report["events"].items():
        final = sorted((x for x in lanes if x["reached"] == "final" and x["time"] is not None), key=lambda x: x["place"])
        for lane in final:
            for crew_name in lane["crew"]:
                if crew_name not in people:
                    continue
                club, a = people[crew_name]
                kind = personality(world, club, a)
                if lane["place"] <= 3:
                    if kind == "showman":
                        club["reputation"] = min(100.0, club["reputation"] + 0.3)
                    if kind == "fiery competitor" and lane["place"] == 1:
                        _bump(a, "morale", 4)
                    out = a.get("last_out")
                    if out is not None and now - out <= COMEBACK_WEEKS:
                        _headline(world, f"COMEBACK: {crew_name} of {club['name']} is back from injury and on the podium.")
                        _bump(a, "morale", 6)
                        a["last_out"] = None
                elif kind == "fiery competitor":
                    _bump(a, "morale", -2)
                if kind == "quiet worker":
                    _bump(a, "trust", 1, 15.0, 95.0)
        if len(final) >= 2 and len(final[0]["crew"]) == 1 and final[0]["club_id"] != final[1]["club_id"] \
                and final[1]["time"] - final[0]["time"] <= CLOSE_FINISH:
            winner, loser = final[0]["crew"][0], final[1]["crew"][0]
            key = " | ".join(sorted((winner, loser)))
            record = world.rivalries.setdefault(key, {})
            record[winner] = record.get(winner, 0) + 1
            if sum(record.values()) >= 2:
                _headline(world, f"RIVALRY: {winner} beats {loser} by {final[1]['time'] - final[0]['time']:.2f} s; "
                                 f"close finishes now {record.get(winner, 0)}-{record.get(loser, 0)}.")


def note_absences(world):
    for club in world.clubs.values():
        for a in club["athletes"]:
            if a["injured"] > 0 and not (a["health"]["ill"] and not a["health"]["injury"]):
                a["last_out"] = world.week_index()


def cup_view(world):
    """The cup as plain data, with club names."""
    cup = world.cup if world.cup and world.cup["season"] == world.season else new_cup(world)
    name = lambda cid: world.clubs[cid]["name"]
    return {"next_round": None if cup["winner"] else CUP_ROUNDS[cup["round"]],
            "week": None if cup["winner"] else CUP_WEEKS[cup["round"]],
            "ties": [] if cup["winner"] else [[name(c) for c in tie] for tie in cup["ties"]],
            "winner": name(cup["winner"]) if cup["winner"] else None}
