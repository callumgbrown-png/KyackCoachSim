"""Spoken commentary for the live stream, written from the week's events (no AI calls, no cost).

week_lines() gives a few sentences per week: the week and what is next, each AI club's position, its
press statement and dilemma choice, its injuries and medals, and one thing a learning rival club did.
race_lines() gives, per final of the last meet, an intro (said when the 3D replay starts) and a
result (said when the boats finish). Viewer-facing only: never part of a coach's prompt.
"""
from engine import MEETS, TURNS_PER_SEASON, week_info
from reports import place_text

COACH = {"claude": "Claude", "codex": "Codex"}
MAX_REASON = 170     # characters of a coach's reasoning read out


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def event_words(event):
    gender, boat, distance = event.split("_")
    crew = {"K1": "K one", "K2": "K two", "K4": "K four"}[boat]
    return f"{'men' if gender == 'M' else 'women'}'s {crew} {distance} metres"


def time_words(seconds):
    """101.23 -> '1 minute 41.2'; 38.5 -> '38.5 seconds'."""
    if seconds is None:
        return "no time"
    minutes, rest = divmod(seconds, 60)
    if minutes:
        return f"{int(minutes)} minute{'s' if minutes >= 2 else ''} {rest:.1f}"
    return f"{rest:.1f} seconds"


def _first_sentence(text, limit=MAX_REASON):
    text = " ".join(str(text or "").split())
    for end in (". ", "! ", "? "):
        if end in text[:limit]:
            return text[:text.index(end, 0) + 1]
    return text[:limit].rsplit(" ", 1)[0] + ("..." if len(text) > limit else "")


def week_lines(world, entry, ai_clubs):
    """Sentences for one played week (entry is the match-log entry run.play_turn returned)."""
    season, turn = entry["season"], entry["turn"]
    lines = []
    meet = MEETS.get(turn)
    monday = week_info(season, turn)[0]
    intro = f"Season {season}, week {turn}, the week of {monday:%d %B}."
    if meet:
        intro += f" Race day: the {meet[0]}."
    else:
        upcoming = [t for t in sorted(MEETS) if t > turn]
        if upcoming:
            away = upcoming[0] - turn
            intro += f" The {MEETS[upcoming[0]][0]} is {away} week{'s' if away > 1 else ''} away."
    lines.append(intro)
    for cid, club_name in ai_clubs.items():
        who, club = COACH[cid], world.clubs[cid]
        place = place_text(world, cid).replace(" of ", " out of ")      # joint places, as in the reports
        line = f"{who}'s {club_name} are {place} on {club['points']} points."
        decision = (entry.get("decisions") or {}).get(cid) or {}
        card = (entry.get("dilemmas") or {}).get(cid)
        if card:
            choice = decision.get("dilemma") if decision.get("dilemma") in card["options"] else card["default"]
            line += f" Dilemma of the week: {card['text']} {who} chose {choice.replace('_', ' ')}."
        press = " ".join(str(decision.get("press") or "").split())
        if press:
            line += f" {who} told the press: {press}"
            if press[-1] not in ".!?":
                line += "."
        elif decision.get("reasoning"):
            line += f" {who}'s thinking: {_first_sentence(decision['reasoning'])}"
        for n in (entry.get("news") or {}).get(cid, []):
            if "injury in training" in n:
                line += f" Bad news for {who}: {n.split(':')[0]} is injured."
                break
        lines.append(line)
    rivals = [(world.clubs[cid]["name"], text) for cid, mem in sorted(getattr(world, "bot_memory", {}).items())
              for s, w, text in mem.get("story", []) if (s, w) == (season, turn)]
    for name, text in rivals:
        if "forgot" in text or "mix-up" in text or "random" in text:
            lines.append(f"Meanwhile the learning machine at {name}: {text}.")
            break
    if turn == TURNS_PER_SEASON and world.champions:
        champ = world.champions[-1]
        lines.append(f"The season is over. {champ['club']} are champions with {champ['points']} points!")
    return lines


def race_lines(result, ai_names):
    """{event: {"intro": text, "result": text}} for every final of a meet result."""
    out = {}
    for event, lanes in result["events"].items():
        final = [x for x in lanes if x["reached"] == "final"]
        if not any(x["time"] is not None for x in final):
            continue
        intro = f"The {event_words(event)} final at the {result['name']}, {result['conditions']}."
        ai_in = [ai_names[x["club"]] for x in final if x["club"] in ai_names]
        if ai_in:
            intro += " " + " and ".join(sorted(set(ai_in))) + (" are" if len(set(ai_in)) > 1 else " is") + " in this one."
        intro += " And they're away!"
        podium = [x for x in final if x["time"] is not None][:3]
        win = podium[0]
        text = f"{win['club']} win it in {time_words(win['time'])}!"
        if len(podium) > 1:
            text += f" {podium[1]['club']} second"
        if len(podium) > 2:
            text += f", {podium[2]['club']} third"
        text += "."
        for x in final:
            if x["club"] in ai_names and x not in podium:
                text += f" {ai_names[x['club']]} finish {ordinal(x['place'])}."
            if x["status"]:
                text += f" Drama: {x['club']} {x['status']}!"
        out[event] = {"intro": intro, "result": text}
    return out
