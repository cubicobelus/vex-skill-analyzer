"""Checks that the app's data files are whole and agree with each other.

    py -3 v3/tools/check_app_data.py          all three seasons (under a minute)

Run it after export_app.py. It needs no database, only v3/app/data/, and changes nothing. It checks that every row has
the right length, that every team and event it points at exists, that each team's totals are what its match lists add up
to, and it works out the season records again from those lists. A wrong score that doesn't change who won only shows if it is a record.
Prints what is wrong and exits with 1 if anything is.
"""
import sys
from collections import Counter, defaultdict
from itertools import combinations

from predict_model import DATA, RECORDS, SEASONS, read

SINGLE = ("awards", "award-counts", "areas", "chances", "events", "graph", "records", "stats", "teams", "timeline")
WIDTH = {"teams": 15, "events": 6, "history": 13, "matches": 10, "stats": 3, "graph": 6, "timeline": 10}
LISTS = {"high", "lost", "streak", "improved", "wins", "rate", "upset", "combined", "duo", "rivalry", "seed"}


class Season:
    def __init__(self, season):
        self.season, self.folder, self.problems = season, DATA / season, []
        self.files = {name: read(self.folder / f"{name}.js") for name in SINGLE}
        self.teams, self.events = self.files["teams"]["teams"], self.files["events"]["events"]
        self.history = self.parts("history", "rows", self.files["teams"]["shard"], len(self.teams))
        self.matches = self.parts("matches", "events", self.files["teams"]["eventShard"], len(self.events))

    def expect(self, ok, text):
        if not ok:
            self.problems.append(text)

    def parts(self, kind, field, size, total):
        """The rows of a list that is split over numbered files."""
        found = {int(p.stem.split("-")[1]) for p in self.folder.glob(f"{kind}-*.js")}
        self.expect(found == set(range(-(-total // size))), f"{kind} files: found {sorted(found)}")
        rows = []
        for k in sorted(found):
            part = read(self.folder / f"{kind}-{k}.js")
            self.expect((part["season"], part["part"]) == (self.season, k), f"{kind}-{k}.js says it is another part")
            rows += part[field]
        self.expect(len(rows) == total, f"{kind}: {len(rows)} rows for {total}")
        return rows

    def shapes(self):
        for name, data in self.files.items():
            self.expect(data["season"] == self.season, f"{name}.js says it is another season")
        for name, rows in {"teams": self.teams, "events": self.events, "stats": self.files["stats"]["teams"],
                           "graph": self.files["graph"]["teams"], "timeline": self.files["timeline"]["months"],
                           "history": [r for rows in self.history for r in rows],
                           "matches": [r for rows in self.matches for r in rows]}.items():
            bad = sum(len(r) != WIDTH[name] for r in rows)
            self.expect(not bad, f"{name}: {bad} rows of the wrong length")
        for name in ("stats", "graph"):
            self.expect(len(self.files[name]["teams"]) == len(self.teams), f"{name}: not one row per team")
        self.expect(all(a[6] >= b[6] for a, b in zip(self.teams, self.teams[1:])), "teams are not in rating order")
        self.expect(len({t[14] for t in self.teams}) == len(self.teams), "a team id is used twice")
        dates = [e[1] for e in self.events]
        self.expect(dates == sorted(dates), "events are not in date order")
        self.expect(dates[-1] == self.files["teams"]["last"], "the season's last day is not the last event's")
        self.expect(sum(map(len, self.matches)) == self.files["teams"]["matches"], "the season's match count is off")
        chances = self.files["chances"]["events"]
        self.expect([len(e) for e in chances] == [len(e) for e in self.matches], "chances don't line up with the matches")
        self.expect(all(0 <= p <= 100 for e in chances for p in e), "a chance is not between 0 and 100")

    def positions(self):
        teams, events = range(len(self.teams)), range(len(self.events))
        self.expect(all(t in teams for e in self.matches for r in e for t in r[3:7]), "a match has a team that isn't there")
        self.expect(all(r[0] in events for rows in self.history for r in rows), "a history row has an event that isn't there")
        areas, awards, counts = self.files["areas"], self.files["awards"], self.files["award-counts"]["teams"]
        self.expect(all(int(t) in teams and a in range(len(areas["names"])) for t, a in areas["teams"].items()), "areas: unknown team or area")
        self.expect(awards["first"] == len(self.events), "awards: extra events don't start after the season's own")
        spots, titles = range(awards["first"] + len(awards["events"])), awards["titles"]
        self.expect(all(int(t) in teams and spot in spots and won and all(k in range(len(titles)) for k in won)
                        for t, rows in awards["teams"].items() for spot, *won in rows), "awards: unknown team, event or title")
        won = {t: [titles[k] for _, *ks in rows for k in ks] for t, rows in awards["teams"].items()}
        self.expect(counts == {t: [len(w), sum(x.startswith("Excellence") for x in w)] for t, w in won.items()}, "award counts don't match the awards")

    def totals(self):
        """Every team's record, event by event and for the season, against its match lists."""
        played = defaultdict(Counter)
        for spot, rows in enumerate(self.matches):
            for r in rows:
                for own, other, side in ((r[7], r[8], r[3:5]), (r[8], r[7], r[5:7])):
                    for t in side:
                        played[t, spot]["W" if own > other else "L" if own < other else "T"] += 1
        wrong = Counter()
        for t, (team, rows) in enumerate(zip(self.teams, self.history)):
            for r in rows:
                c = played.pop((t, r[0]), Counter())
                wrong["event records"] += [c["W"], c["L"], c["T"]] != r[3:6]
            wrong["season records"] += [sum(r[k] for r in rows) for k in (3, 4, 5)] != team[7:10]
            runs = [r for r in rows if r[7] is not None]
            best = [max(r[k] for r in runs) for k in (7, 8)] if runs else [None, None]
            wrong["best skills scores"] += best != team[10:12]
            wrong["event wins"] += sum(r[6] == 1 for r in rows) != team[12]
            wrong["skills wins"] += sum(r[9] == 1 and r[7] + r[8] > 0 for r in runs) != team[13]
        wrong["events missing from a team's page"] = len(played)
        for what, n in wrong.items():
            self.expect(not n, f"{what}: {n} don't match the match lists")

    def recount(self, grade):
        """The values of each record list, worked out from the match lists and team pages."""
        ours = {t for t, team in enumerate(self.teams) if grade == "" or team[5] == int(grade)}
        best = {name: {} for name in ("high", "lost", "combined", "upset")}
        run, streak, before, pairs, rivals = Counter(), Counter(), Counter(), defaultdict(Counter), Counter()
        new_year = f"{SEASONS[self.season]}-01-01"

        def keep(name, who, value):
            if who <= ours:
                best[name][who] = max(value, best[name].get(who, value))

        for spot, rows in enumerate(self.matches):
            for r, chance in zip(rows, self.files["chances"]["events"][spot]):
                red, blue = r[3:5], r[5:7]
                won, lost = (red, blue) if r[7] > r[8] else (blue, red)
                keep("combined", frozenset(r[3:7]), r[7] + r[8])
                if r[7] != r[8]:
                    keep("high", frozenset(won), max(r[7:9]))
                    keep("lost", frozenset(lost), min(r[7:9]))
                    if min(r[7:9]) > 0:
                        keep("upset", frozenset(won), -(chance if won is red else 100 - chance))
                for t in r[3:7]:
                    run[t] = run[t] + 1 if r[7] != r[8] and t in won else 0
                    streak[t] = max(streak[t], run[t])
                    before[t] += self.events[spot][1] < new_year
                if set(red) & set(blue):                            # a team on both sides is bad data
                    continue
                for side in (red, blue):
                    if len(set(side)) == 2 and set(side) <= ours:
                        pairs[frozenset(side)]["won" if r[7] != r[8] and side is won else "not"] += 1
                rivals.update(frozenset((a, b)) for a in set(red) & ours for b in set(blue) & ours)
        found = {name: list(values.values()) for name, values in best.items()}
        found["upset"] = [-v for v in sorted(found["upset"], reverse=True)]
        found["streak"] = [streak[t] for t in ours]
        found["duo"] = [c["won"] for c in pairs.values()]
        found["rivalry"] = list(rivals.values())
        found["wins"] = [self.teams[t][12] for t in ours]
        rate = lambda w, l, t: round((w + t / 2) / (w + l + t), 4)
        limits = self.files["records"]
        found["rate"] = [rate(*self.teams[t][7:10]) for t in ours if sum(self.teams[t][7:10]) >= limits["rateFrom"]]
        found["seed"], found["improved"] = [], []
        for t in ours:
            rows = self.history[t]
            ranks = [r[1] for r in rows if r[6] == 1 and r[1] is not None]
            found["seed"] += [max(ranks)] if ranks else []
            fall = [r for r in rows if self.events[r[0]][1] < new_year]
            if fall and before[t] >= limits["improvedFrom"] and len(fall) < len(rows):
                found["improved"].append(round(rows[-1][10] - fall[-1][10], 1))
        return {name: values[:RECORDS] if name == "upset" else sorted(values, reverse=True)[:RECORDS] for name, values in found.items()}

    def records(self):
        lists = self.files["records"]["lists"]
        self.expect(set(lists) == {"", "0", "1"}, "records: not one set per grade")
        for grade, ours in lists.items():
            self.expect(set(ours) == LISTS, f"records {grade or 'all'}: lists are {sorted(ours)}")
            for name, values in self.recount(grade).items():
                shown = [row[0] for row in ours[name]]
                if name == "upset":                                 # the chances file is rounded to whole percents
                    ok = len(shown) == len(values) and all(abs(100 * a - b) <= 1 for a, b in zip(shown, values))
                else:
                    ok = shown == values
                self.expect(ok, f"records {grade or 'all'}, {name}: shows {shown[:5]}..., the match lists give {values[:5]}...")
            for name in ("high", "lost", "combined", "upset"):
                self.expect(all(row in self.matches[spot] for _, spot, row in ours[name]), f"records {grade or 'all'}, {name}: a match isn't in its event")


def main():
    failed = False
    for season in sys.argv[1:] or SEASONS:
        s = Season(season)
        s.shapes()
        s.positions()
        s.totals()
        s.records()
        failed |= bool(s.problems)
        print(f"{season}: {len(s.teams)} teams, {len(s.events)} events, {sum(map(len, s.matches))} matches: "
              + (f"{len(s.problems)} PROBLEMS" if s.problems else "all checks pass"))
        for p in s.problems:
            print("  " + p)
    sys.exit(failed)


if __name__ == "__main__":
    main()
