"""Averages of all teams by month, for the season graph in the Graph tab.

    py -3 v3/tools/timeline.py          all three seasons (a few seconds)

Run by export_app.py after an export. Reads the clean databases (read-only) and writes timeline.js per season.
Leagues are left out, and so is everything that starts after Worlds. An event counts in the month it starts.
One row per month: [month, matches, alliance score, winning margin, team matches in qualification, AWP rate in %,
                    skills scores, skills, driver, programming].

AWP rate    The databases don't store AWPs, but a win gives 2 win points, a tie 1 and an AWP 1 more, so what is left
            of a team's win points after its wins and ties is its AWPs. Divided by its qualification matches.
Skills      A team's best driver plus best programming run at each event. No run of one kind counts as 0 for it.
"""
import sqlite3
from pathlib import Path

from predict_model import DATA, SEASONS, write

DATABASES = Path(__file__).resolve().parent.parent / "data"
EVENTS = """SELECT EventID, substr(EventDate, 1, 7) AS Month FROM Event
            WHERE IsLeague = 0 AND EventDate <= (SELECT max(EndDate) FROM Event WHERE Level = 'World')"""

MATCHES = f"""SELECT Month, count(*), avg((RedScore + BlueScore) / 2.0), avg(abs(RedScore - BlueScore))
              FROM RatedMatch JOIN ({EVENTS}) USING (EventID) GROUP BY Month"""
AWPS = f"""SELECT Month, sum(Wins + Losses + Ties), 100.0 * sum(WP - 2 * Wins - Ties) / sum(Wins + Losses + Ties)
           FROM Ranking JOIN ({EVENTS}) USING (EventID) GROUP BY Month"""
SKILLS = f"""SELECT Month, count(*), avg(Driver + Prog), avg(Driver), avg(Prog) FROM (
               SELECT Month, max(CASE WHEN Type = 'driver' THEN Score ELSE 0 END) AS Driver,
                      max(CASE WHEN Type = 'programming' THEN Score ELSE 0 END) AS Prog
               FROM Skill JOIN ({EVENTS}) USING (EventID) GROUP BY EventID, TeamID) GROUP BY Month"""


def main():
    for season in SEASONS:
        con = sqlite3.connect(f"{(DATABASES / f'{season}-clean.db').as_uri()}?mode=ro", uri=True)
        matches, awps, skills = ({m: row for m, *row in con.execute(q)} for q in (MATCHES, AWPS, SKILLS))
        con.close()
        rows = [[month, *(round(v, 2) if isinstance(v, float) else v
                          for v in matches[month] + awps.get(month, [0, None]) + skills.get(month, [0] + [None] * 3))]
                for month in sorted(matches)]
        write(DATA / season / "timeline.js", "timeline", {"season": season, "months": rows})
        print(f"{season}: {len(rows)} months, {sum(r[1] for r in rows)} matches")


if __name__ == "__main__":
    main()
