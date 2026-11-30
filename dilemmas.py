"""Weekly dilemma cards: real coaching decisions with trade-offs and hidden consequences.

Most weeks without a meet, every club gets the SAME card about the athlete in the SAME squad slot (so
no club gets an easier dilemma by luck). The card is in the observation as "dilemma"; the coach answers
with "dilemma": "<option>" in the same week's decision. No answer, or an unknown option, means the
card's default. Effects use only engine state: hidden trust (life.compliance), morale, money,
reputation, load for a few weeks, niggles (health.py) and timetables (life.py).

All numbers here are game assumptions, chosen to make each option a real trade-off. The ideas are
common club situations: athletes asking for rest, exam pressure, sponsors with strings attached,
media days, warm-weather camps (British clubs often go to southern Europe in spring), juniors asking
to train with seniors, and a sore shoulder before a race.
"""

CHANCE = 0.45                 # chance of a card in a week without a meet
TRUST_RANGE = (15.0, 95.0)    # same bounds as athletes.TRUST
CAMP_COST = 350               # per athlete, for a 2-week camp
CAMP_DOSE = 1.10              # camp weeks: training dose x1.10 (full-time training, coaching on hand)
CAMP_WEEKS = (14, 30)         # camps are offered from January to April
SCAN_COST = 300
SPONSOR_MONEY, SPONSOR_PENALTY, SPONSOR_BOATS = 2500, 3000, 14
MEDIA_REPUTATION, MEDIA_MONEY = 4.0, 600
NIGGLE_IS_REAL = 0.6          # the sore shoulder is a real niggle 60% of the time

CARDS = {
    "rest_request": {
        "text": "{name} ({id}) says they feel flat and asks for this week off.",
        "options": {"grant": "rest this week (trust +8, morale +5; a hidden niggle would clear)",
                    "easy": "half volume this week (trust +3)",
                    "refuse": "train as planned (trust -6, morale -4)"},
        "default": "easy"},
    "exam_stress": {
        "text": "{name} ({id})'s school or university asks you to cut their training for the next 3 weeks "
                "so they can study.",
        "options": {"agree": "60% volume for 3 weeks (trust +6, morale +3)",
                    "refuse": "no change (trust -8, they skip more sessions anyway)"},
        "default": "agree"},
    "sponsor_deal": {
        "text": "A local sponsor offers {money} now if your club enters at least {boats} boats at the next meet. "
                "Enter fewer and you repay {penalty} and lose reputation.",
        "options": {"accept": "take the money and the obligation", "decline": "no deal"},
        "default": "decline"},
    "media_day": {
        "text": "Regional TV wants a feature on your club this Saturday: no Saturday training for anyone this week.",
        "options": {"accept": f"reputation +{MEDIA_REPUTATION:g} and {MEDIA_MONEY} fee, Saturday sessions lost",
                    "decline": "train as normal"},
        "default": "decline"},
    "camp_offer": {
        "text": "A 2-week warm-weather training camp in Spain is available from this week, {cost} per athlete. "
                "At camp there is no school or work, exams are ignored and training counts x{dose}.",
        "options": {"all": "take the whole available squad", "seniors": "only athletes aged 19 and over",
                    "juniors": "only athletes aged 18 and under", "none": "stay home"},
        "default": "none"},
    "race_up": {
        "text": "Junior {name} ({id}) asks to train with the senior group for the next 4 weeks.",
        "options": {"yes": "volume x1.15 for 4 weeks (morale +6, trust +5; more load, more risk)",
                    "no": "keep them with the juniors (morale -5, trust -3)"},
        "default": "no"},
    "sore_shoulder": {
        "text": "{name} ({id}) mentions a sore shoulder. It may be nothing, or the start of an injury.",
        "options": {"scan": f"pay {SCAN_COST} for a physio assessment (you learn the truth; no training change)",
                    "rest": "rest this week (a real problem would clear; trust +2)",
                    "push_on": "carry on as planned (trust -2)"},
        "default": "push_on"},
}


def _slot(rng, squad, test):
    """A squad slot whose athlete passes test. Tests use only age and timetable role, which are the same in
    every club for the original squad, so every club gets the same slot (one rng draw either way)."""
    slots = [i for i, a in enumerate(squad) if test(a)]
    if not slots:
        return None
    return slots[int(rng.random() * len(slots))]


def draw(world, club):
    """This week's card for a club, or None. Uses only (seed, season, week) and squad slots, so every
    club gets the same card about the same slot."""
    turn = world.turn
    from engine import MEETS, TURNS_PER_SEASON
    if turn in MEETS or turn > TURNS_PER_SEASON:
        return None
    rng = world.rng("dilemma", world.season, turn)
    if rng.random() >= CHANCE:
        return None
    upcoming = [t for t in MEETS if t > turn]
    kinds = ["rest_request", "exam_stress", "media_day", "race_up"]
    if upcoming and upcoming[0] - turn <= 3:
        kinds += ["sponsor_deal", "sore_shoulder", "sore_shoulder"]
    if CAMP_WEEKS[0] <= turn <= CAMP_WEEKS[1]:
        kinds += ["camp_offer", "camp_offer"]
    kind = kinds[int(rng.random() * len(kinds))]
    squad = club["athletes"]
    card = {"kind": kind, "athlete": None}
    if kind in ("rest_request", "sore_shoulder"):
        slot = _slot(rng, squad, lambda a: True)
    elif kind == "exam_stress":
        slot = _slot(rng, squad, lambda a: a["life"]["role"] != "work")
    elif kind == "race_up":
        slot = _slot(rng, squad, lambda a: a["age"] <= 17)
    else:
        slot = -1
    if slot is None:
        return None
    if slot >= 0:
        card["athlete"] = squad[slot]["id"]
        card["name"] = squad[slot]["name"]
    if kind == "sore_shoulder":
        card["real"] = rng.random() < NIGGLE_IS_REAL
    if kind == "sponsor_deal":
        card["meet"] = upcoming[0]
    return card


def view(card):
    """What the coach sees (never the hidden 'real' flag)."""
    spec = CARDS[card["kind"]]
    text = spec["text"].format(name=card.get("name"), id=card.get("athlete"), money=SPONSOR_MONEY,
                               boats=SPONSOR_BOATS, penalty=SPONSOR_PENALTY, cost=CAMP_COST, dose=CAMP_DOSE)
    return {"card": card["kind"], "text": text, "options": dict(spec["options"]), "default": spec["default"]}


def _trust(a, change):
    a["trust"] = max(TRUST_RANGE[0], min(TRUST_RANGE[1], a["trust"] + change))


def _morale(a, change):
    a["morale"] = max(0.0, min(100.0, a["morale"] + change))


def _effect(a, kind, start, weeks, value=None):
    a.setdefault("effects", []).append({"kind": kind, "from": start, "to": start + weeks - 1, "value": value})


def apply(world, club, card, choice):
    """Apply the coach's answer before this week's training. Returns the chosen option."""
    spec = CARDS[card["kind"]]
    if choice not in spec["options"]:
        choice = spec["default"]
    now = world.week_index()
    by_id = {a["id"]: a for a in club["athletes"]}
    a = by_id.get(card["athlete"]) if card["athlete"] else None
    kind, news = card["kind"], club["news"]
    if kind == "rest_request":
        if choice == "grant":
            _effect(a, "rest", now, 1)
            _trust(a, 8), _morale(a, 5)
            a["health"]["niggle"] = None
        elif choice == "easy":
            _effect(a, "load", now, 1, 0.5)
            _trust(a, 3)
        else:
            _trust(a, -6), _morale(a, -4)
        news.append(f"Decision: {a['name']}'s request for a week off - {choice}.")
    elif kind == "exam_stress":
        if choice == "agree":
            _effect(a, "load", now, 3, 0.6)
            _trust(a, 6), _morale(a, 3)
        else:
            _trust(a, -8)
        news.append(f"Decision: study time for {a['name']} - {choice}.")
    elif kind == "sponsor_deal":
        if choice == "accept":
            club["money"] += SPONSOR_MONEY
            club["obligation"] = {"meet": card["meet"], "season": world.season, "boats": SPONSOR_BOATS}
        news.append(f"Decision: sponsor deal - {choice}.")
    elif kind == "media_day":
        if choice == "accept":
            club["reputation"] = min(100.0, club["reputation"] + MEDIA_REPUTATION)
            club["money"] += MEDIA_MONEY
            for x in club["athletes"]:
                _effect(x, "no_saturday", now, 1)
        news.append(f"Decision: TV feature - {choice}.")
    elif kind == "camp_offer":
        going = [x for x in club["athletes"] if not x["injured"] and (
            choice == "all" or (choice == "seniors" and x["age"] >= 19) or (choice == "juniors" and x["age"] <= 18))]
        cost = CAMP_COST * len(going)
        if going and club["money"] < cost:
            news.append(f"Camp refused: it costs {cost} and you have {club['money']}.")
            going = []
        club["money"] -= CAMP_COST * len(going)
        for x in going:
            _effect(x, "camp", now, 2, CAMP_DOSE)
            _trust(x, 2), _morale(x, 4)
        news.append(f"Decision: training camp - {choice} ({len(going)} athletes, cost {CAMP_COST * len(going)}).")
    elif kind == "race_up":
        if choice == "yes":
            _effect(a, "load", now, 4, 1.15)
            _trust(a, 5), _morale(a, 6)
        else:
            _trust(a, -3), _morale(a, -5)
        news.append(f"Decision: {a['name']} training with the seniors - {choice}.")
    elif kind == "sore_shoulder":
        h = a["health"]
        if card["real"] and not h["niggle"] and not h["injury"]:
            h["niggle"] = {"site": "shoulder", "weeks": 1}
        if choice == "scan":
            club["money"] -= SCAN_COST
            news.append(f"Physio: {a['name']}'s shoulder is "
                        + ("an early strain: rest or lighter work is advised." if h["niggle"] else "fine."))
        elif choice == "rest":
            _effect(a, "rest", now, 1)
            h["niggle"] = None
            _trust(a, 2)
            news.append(f"Decision: {a['name']} rests the sore shoulder this week.")
        else:
            _trust(a, -2)
            news.append(f"Decision: {a['name']} carries on with the sore shoulder.")
    return choice


def active(a, kind, week_index):
    """The effects of this kind active this week."""
    return [e for e in a.get("effects", []) if e["kind"] == kind and e["from"] <= week_index <= e["to"]]


def prune(a, week_index):
    a["effects"] = [e for e in a.get("effects", []) if e["to"] >= week_index]


def check_obligation(world, club, entered_boats):
    """After a meet: a sponsor deal that asked for more boats than were entered costs money and reputation."""
    ob = club.get("obligation")
    if not ob or (ob["season"], ob["meet"]) != (world.season, world.turn):
        return
    club["obligation"] = None
    if entered_boats >= ob["boats"]:
        club["news"].append(f"Sponsor deal kept: {entered_boats} boats entered.")
    else:
        club["money"] -= SPONSOR_PENALTY
        club["reputation"] = max(0.0, club["reputation"] - 3)
        club["news"].append(f"Sponsor deal broken: {entered_boats} of {ob['boats']} boats. Repaid {SPONSOR_PENALTY}.")
