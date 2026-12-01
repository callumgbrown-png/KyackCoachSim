"""Weekly reports: a short summary of what each AI-coached club did, for the person watching the match.

Built from the match log and the world after each week. Like the HTML report, this is for the user,
not for the coaches: never put it in a prompt.
"""
from engine import MEETS, week_info

PLACE = {1: "gold", 2: "silver", 3: "bronze"}


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _event_name(event):
    gender, boat, distance = event.split("_")
    race = {"MAR": "marathon", "WWS": "wild water sprint", "WWC": "wild water classic"}.get(distance, f"{distance} m")
    return f"{'Men' if gender == 'M' else 'Women'}'s {boat} {race}"


def _league(world):
    """Place by points; clubs on equal points share a place (shown as joint)."""
    clubs = world.history[-1]["clubs"]
    return {cid: 1 + sum(1 for o in clubs.values() if o["points"] > c["points"]) for cid, c in clubs.items()}


def place_text(world, cid):
    clubs = world.history[-1]["clubs"]
    place = _league(world)[cid]
    joint = sum(1 for o in clubs.values() if o["points"] == clubs[cid]["points"]) > 1
    return f"{'joint ' if joint else ''}{ordinal(place)} of {len(clubs)}"


def club_summary(world, entry, cid, name):
    """Plain facts about one AI club's week, as a dict (used for the text and by tests)."""
    now = world.history[-1]["clubs"][cid]
    before = world.history[-2]["clubs"][cid] if len(world.history) > 1 else {"points": 0, "money": now["money"]}
    snap = entry.get("training", {}).get(cid, {"athletes": []})
    squad = snap["athletes"]
    trained = [a for a in squad if a["source"] != "out"]
    decision = entry.get("decisions", {}).get(cid) or {}
    races = []
    result = world.results[-1] if world.results else None
    if result and (result["season"], result["turn"]) == (entry["season"], entry["turn"]):
        for event, lanes in result["events"].items():
            for lane in lanes:
                if lane["club_id"] == cid:
                    races.append({"event": event, "place": lane["place"], "reached": lane["reached"],
                                  "crew": lane["crew"], "time": lane["time"], "status": lane["status"],
                                  "points": lane["points"]})
    return {
        "club": name, "position": _league(world)[cid], "points": now["points"],
        "points_this_week": now["points"] - before["points"], "money": now["money"],
        "money_change": now["money"] - before["money"],
        "reasoning": str(decision.get("reasoning") or "").strip(),
        "workouts_sent": len(decision.get("workouts") or {}) if isinstance(decision.get("workouts"), dict) else 0,
        "plans_sent": len(decision.get("plans") or {}) if isinstance(decision.get("plans"), dict) else 0,
        "upgrades": [u for u in decision.get("upgrades") or [] if isinstance(u, str)]
                    if isinstance(decision.get("upgrades"), list) else [],
        "athletes_training": len(trained), "athletes_out": len(squad) - len(trained),
        "hours": round(sum(a["minutes"] for a in trained) / 60, 1),
        "mean_week_trimp": round(sum(a["weekly_trimp"] for a in trained) / len(trained)) if trained else 0,
        "sessions_missed": sum(a["missed"] or 0 for a in squad),
        "mean_load_factor": round(sum(a["load"] for a in trained) / len(trained), 2) if trained else 0,
        "mean_fatigue": round(sum(a["fatigue"] for a in squad) / len(squad)) if squad else 0,
        "mean_form": round(sum(a["tsb"] for a in squad) / len(squad), 1) if squad else 0,
        "on_default_plan": sum(1 for a in squad if a["source"] == "default"),
        "races": races,
        "news": list(entry.get("news", {}).get(cid, [])),
    }


def decision_choice(entry, cid, card):
    """The option that was applied: the coach's answer if it is one of the options, else the default."""
    choice = (entry.get("decisions", {}).get(cid) or {}).get("dilemma")
    return choice if choice in card["options"] else card["default"]


def week_report(world, entry, ai_clubs):
    """Markdown for one week, covering every AI club."""
    season, turn = entry["season"], entry["turn"]
    monday, race_day, phase = week_info(season, turn)
    meet = MEETS.get(turn)
    lines = [f"## Season {season}, week {turn} ({monday:%d %b %Y}) - {phase}"]
    if entry.get("models"):
        lines.append("Models: " + ", ".join(f"{ai_clubs[c]} = {m or 'tool default'}" for c, m in entry["models"].items()))
    if meet:
        result = world.results[-1]
        lines.append(f"Meet: **{meet[0]}** on {race_day:%a %d %b}, {result['conditions']}.")
    for cid, name in ai_clubs.items():
        s = club_summary(world, entry, cid, name)
        sign = "+" if s["money_change"] >= 0 else ""
        lines += ["", f"### {name}",
                  f"- League: {place_text(world, cid)}, {s['points']} points"
                  f" ({'+' + str(s['points_this_week']) if s['points_this_week'] else 'none'} this week). "
                  f"Money {s['money']:,} ({sign}{s['money_change']:,})."]
        if s["reasoning"]:
            lines.append(f"- Coach's reasoning: {s['reasoning'][:400]}")
        card = entry.get("dilemmas", {}).get(cid)
        if card:
            choice = decision_choice(entry, cid, card)
            lines.append(f"- Dilemma: {card['text']} Chose **{choice}** ({card['options'][choice]}).")
        press = str((entry.get("decisions", {}).get(cid) or {}).get("press") or "").strip()
        if press:
            lines.append(f"- Press statement: \"{press[:160]}\"")
        decided = []
        if s["plans_sent"]:
            decided.append(f"changed {s['plans_sent']} plan(s)")
        if s["workouts_sent"]:
            decided.append(f"sent {s['workouts_sent']} workout(s)")
        if s["upgrades"]:
            decided.append(f"asked to upgrade {', '.join(s['upgrades'])}")
        lines.append(f"- Decisions: {', '.join(decided) if decided else 'kept last week’s plans'}"
                     + (f"; {s['on_default_plan']} athlete(s) still on the default plan" if s["on_default_plan"] else "")
                     + ".")
        lines.append(f"- Training: {s['athletes_training']} training, {s['athletes_out']} out; "
                     f"{s['hours']} squad hours, mean {s['mean_week_trimp']} TRIMP per athlete, "
                     f"load factor {s['mean_load_factor']}, {s['sessions_missed']} session(s) missed. "
                     f"Mean fatigue {s['mean_fatigue']}/100, mean form (TSB) {s['mean_form']}.")
        if s["races"]:
            medals = [r for r in s["races"] if r["reached"] == "final" and r["place"] <= 3 and r["status"] is None]
            finals = sum(1 for r in s["races"] if r["reached"] == "final")
            lines.append(f"- Racing: {len(s['races'])} boat(s), {finals} in finals, {len(medals)} medal(s), "
                         f"{sum(r['points'] for r in s['races'])} points.")
            for r in sorted(medals, key=lambda r: r["place"]):
                lines.append(f"  - {PLACE[r['place']].title()}: {_event_name(r['event'])}, "
                             f"{', '.join(r['crew'])} ({r['time']:.2f} s)")
            for r in s["races"]:
                if r["status"]:
                    lines.append(f"  - {_event_name(r['event'])}: {', '.join(r['crew'])} {r['status']}.")
        if s["news"]:
            lines.append("- News: " + " ".join(s["news"][:12]) + (" ..." if len(s["news"]) > 12 else ""))
    rivals = [(c["name"], text) for cid, c in world.clubs.items() if cid not in ai_clubs
              for s_, w, text in getattr(world, "bot_memory", {}).get(cid, {}).get("story", [])
              if (s_, w) == (season, turn)]
    if rivals:
        lines += ["", "### Rival clubs (learning machines)"] + [f"- {name}: {text}" for name, text in rivals]
    return "\n".join(lines) + "\n"


def console_lines(world, entry, ai_clubs):
    """One or two short lines per AI club for the terminal."""
    out = []
    for cid, name in ai_clubs.items():
        s = club_summary(world, entry, cid, name)
        text = (f"  {name}: {place_text(world, cid)}, {s['points']} pts"
                f" (+{s['points_this_week']}), {s['hours']} h, {s['athletes_out']} out, fatigue {s['mean_fatigue']}")
        if s["races"]:
            medals = sum(1 for r in s["races"] if r["reached"] == "final" and r["place"] <= 3 and r["status"] is None)
            text += f", {medals} medal(s)"
        out.append(text)
    return out
