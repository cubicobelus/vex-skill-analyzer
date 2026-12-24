"""Writes the awards each team won (awards.js, for its team page) and how many (award-counts.js, for the season table
and the season records). Display only: no rating reads them.

Awards without a winning team are left out. Run by export_app.py, or alone (it changes no other file):
    py -3 v3/tools/awards.py
"""
import json
import re
import sqlite3
from pathlib import Path

V3 = Path(__file__).resolve().parents[1]
SEASONS = ("overunder", "highstakes", "pushback")


def read(season, name):
    text = (V3 / "app" / "data" / season / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index("(") + 1:text.rindex(")")])


def write(season, name, call, data):
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    path = V3 / "app" / "data" / season / f"{name}.js"
    path.write_text(f"VSA.{call}({text});\n", encoding="utf-8", newline="\n")
    return path.stat().st_size


def export(season):
    con = sqlite3.connect(f"file:{(V3 / 'data' / f'{season}-clean.db').as_posix()}?mode=ro", uri=True)
    # The same events in the same order as events.js, which names them by position.
    shown = con.execute("""SELECT EventID, Name, EventDate FROM Event WHERE EventID IN
        (SELECT EventID FROM RatedTeamMatch UNION SELECT EventID FROM Skill) ORDER BY EventDate, EventID""").fetchall()
    if [list(r[1:]) for r in shown] != [r[:2] for r in read(season, "events")["events"]]:
        raise SystemExit(f"{season}: events.js doesn't match the database. Run export_app.py first.")
    spot = {r[0]: k for k, r in enumerate(shown)}
    numbers, ids = {}, {}
    for i, r in enumerate(read(season, "teams")["teams"]):
        numbers.setdefault(r[0], []).append(i)
        ids[r[-1]] = i

    titles, extra, teams, no_page = {}, [], {}, 0
    for event, name, day, title, number, team in con.execute("""
            SELECT EventID, e.Name, e.EventDate, a.Title, t.TeamNumber, t.TeamID
            FROM AwardTeam t JOIN Award a USING (AwardID) JOIN Event e USING (EventID)
            ORDER BY e.EventDate, EventID, a.Ord, a.AwardID"""):
        found = numbers.get(number, [])
        i = found[0] if len(found) == 1 else ids.get(team)       # a few numbers were used by two teams
        if i is None:
            no_page += 1
            continue
        if event not in spot:                                   # events without rated matches or skills scores
            spot[event] = len(shown) + len(extra)
            extra.append([name, day])
        title = " ".join(re.sub(r"\((V5|WC)\)", "", title).split())
        teams.setdefault(i, {}).setdefault(spot[event], []).append(titles.setdefault(title, len(titles)))
    con.close()

    data = {"season": season, "titles": list(titles), "first": len(shown), "events": extra,
            "teams": {i: [[k, *won] for k, won in teams[i].items()] for i in sorted(teams)}}
    size = write(season, "awards", "awards", data)
    won = {i: [data["titles"][k] for event in t.values() for k in event] for i, t in teams.items()}
    size += write(season, "award-counts", "awardCounts", {"season": season, "teams": {
        i: [len(won[i]), sum(title.startswith("Excellence") for title in won[i])] for i in sorted(won)}})
    total = sum(map(len, won.values()))
    print(f"{season}: {total} awards for {len(teams)} teams, {no_page} for teams without a page, {size / 1e3:.0f} KB")


def main():
    for season in SEASONS:
        export(season)


if __name__ == "__main__":
    main()
