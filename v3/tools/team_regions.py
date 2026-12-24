"""Places teams from split states (California, Texas, Florida, New York, Pennsylvania) and from China in a VEX event region.

VEX gives no region for a team, only for events, so this is worked out from where the team plays. An event's region comes
from its championship name, or from its city: the 2024 database (v2-nationals) has VEX's own region for every Over Under
event, and the region a city had there holds for later seasons. A city still unknown gets the region most teams that
played there won their place in. A team belongs where it played its region championship,
otherwise where it played most events.
China is simpler: VEX does give a team's province there, and both of its event series (the Asian championship selection
and the Asia Open) hold the same four regional championships every season. CHINA lists the provinces that go to each,
from who played in them; the run prints how many teams that fits. Shandong has only one such team, so it is placed by
geography.
Reads the app's data and the 2024 database. Run by export_app.py, or alone after an export:
    py -3 v3/tools/team_regions.py
"""
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "v3" / "app" / "data"
SEASONS = ("overunder", "highstakes", "pushback")
SIDES = {"Florida": {"north": "North/Central", "south": "South"}, "New York": {"north": "North", "south": "South"},
         "Pennsylvania": {"east": "East", "west": "West"}}
NUMBERED = {"California": 4, "Texas": 6}
CHINA = {"North China": ("Beijing", "Tianjin", "Hebei", "Liaoning", "Jilin", "Heilongjiang", "Neimenggu"),
         "East China": ("Shanghai", "Jiangsu", "Zhejiang", "Shandong"),
         "South China": ("Guangdong", "Fujian", "Guangxi", "Hainan"),
         "Central & West China": ("Shaanxi", "Shanxi", "Sichuan", "Chongqing", "Yunnan", "Guizhou", "Anhui", "Hubei", "Hunan", "Henan",
                                  "Jiangxi", "Gansu", "Xinjiang", "Ningxia", "Qinghai", "Xizang")}
CHINA_OF = {province: part for part, provinces in CHINA.items() for province in provinces}
CHINA_NAMES = {"North China": r"North China|华北.*区赛", "East China": r"East China|华东.*区赛",
               "South China": r"South(ern)?\s+China|华南.*区赛", "Central & West China": r"\bWest China|中西.*区赛"}


def read(season, name):
    text = (APP / season / f"{name}.js").read_text(encoding="utf-8")
    return json.loads(text[text.index("(") + 1:text.rindex(")")])


def official(label):
    """'Texas - Region 3' or 'New York-North' in the 2024 database, as (state, part) or None."""
    state, _, part = (s.strip() for s in label.partition("-"))
    return (state, part) if part and (state in SIDES or state in NUMBERED) else None


def from_name(name, state):
    """The region a championship's own name gives, or None."""
    low = name.lower()
    if "champ" not in low:
        return None
    if state in NUMBERED:
        m = re.search(r"region[\s-]*(\d+)", low)
        return f"Region {m[1]}" if m and 1 <= int(m[1]) <= NUMBERED[state] else None
    found = {part for word, part in SIDES.get(state, {}).items() if word in low}
    return found.pop() if len(found) == 1 else None


def china_championship(name):
    return next((part for part, words in CHINA_NAMES.items() if re.search(words, name)), None)


def key(name):
    return re.sub(r"\W+", "", name.lower())


def main():
    data = {s: {"events": read(s, "events")["events"], "teams": read(s, "teams")["teams"], "history": [
        row for k in range(len(list((APP / s).glob("history-*.js")))) for row in read(s, f"history-{k}")["rows"]]} for s in SEASONS}
    db = sqlite3.connect(f"file:{(REPO / 'v2-nationals' / 'VRCv5OUstats.db').as_posix()}?mode=ro", uri=True)
    db.text_factory = lambda b: b.decode("utf-8", "replace")
    known = {key(n): official(r) for n, r in db.execute("SELECT EventName, EventRegion FROM Event")}
    db.close()

    city = defaultdict(Counter)
    for s in SEASONS:
        for name, _, _, town, state, country in data[s]["events"]:
            if country == "United States" and (state in SIDES or state in NUMBERED):
                exact = known.get(key(name)) if s == "overunder" else None
                part = exact[1] if exact and exact[0] == state else from_name(name, state)
                if part:
                    city[state, (town or "").strip().lower()][part] += 1
    # Cities no source names: the region of the teams there that played a region championship, if they mostly agree.
    crowd = defaultdict(Counter)
    for s in SEASONS:
        d = data[s]
        for team, rows in zip(d["teams"], d["history"]):
            spots = [d["events"][r[0]] for r in rows]
            titles = {from_name(e[0], e[4]) for e in spots if e[4] == team[3] and e[5] == "United States"} - {None}
            if len(titles) == 1:
                title = titles.pop()
                for place in {(e[4], (e[3] or "").strip().lower()) for e in spots if e[4] == team[3]}:
                    crowd[place][title] += 1
    sure = {k: v.most_common(1)[0][0] for k, v in crowd.items() if sum(v.values()) >= 3 and v.most_common(1)[0][1] >= .7 * sum(v.values())}
    both = [k for k in sure if k in city]
    same = sum(sure[k] == city[k].most_common(1)[0][0] for k in both)
    new = {k: v for k, v in sure.items() if k not in city}
    for k, v in new.items():
        city[k][v] += 1
    mixed = {k: dict(v) for k, v in city.items() if len(v) > 1}

    right = tested = china_right = china_tested = 0
    for s in SEASONS:
        d = data[s]
        part_of, champ = {}, {}
        for i, (name, _, _, town, state, country) in enumerate(d["events"]):
            if country == "United States" and (state in SIDES or state in NUMBERED):
                champ[i] = from_name(name, state)
                votes = city.get((state, (town or "").strip().lower()))
                part_of[i] = champ[i] or (votes.most_common(1)[0][0] if votes else None)
        placed, areas, total, by_champ = {}, {}, Counter(), 0
        for t, (team, rows) in enumerate(zip(d["teams"], d["history"])):
            state = team[3]
            if team[4] == "China" and state in CHINA_OF:
                placed[t] = areas.setdefault(CHINA_OF[state], len(areas))
                went = {china_championship(d["events"][r[0]][0]) for r in rows if d["events"][r[0]][5] == "China"} - {None}
                if len(went) == 1:
                    china_tested += 1
                    china_right += went == {CHINA_OF[state]}
            if team[4] != "United States" or not (state in SIDES or state in NUMBERED):
                continue
            total[state] += 1
            spots = [r[0] for r in rows if d["events"][r[0]][4] == state]
            titles = {champ[i] for i in spots if champ.get(i)}
            votes = Counter(part_of[i] for i in spots if part_of.get(i) and not champ.get(i))
            usual = votes.most_common(1)[0][0] if votes else None
            if len(titles) == 1:
                title = titles.pop()
                by_champ += 1
                if usual:                                  # how often the everyday events alone give the same answer
                    tested += 1
                    right += usual == title
                usual = title
            if usual:
                placed[t] = areas.setdefault(f"{state} {usual}", len(areas))
        names = list(areas)
        out = "VSA.areas(" + json.dumps({"season": s, "names": list(areas), "teams": placed}, separators=(",", ":")) + ");\n"
        (APP / s / "areas.js").write_text(out, encoding="utf-8", newline="\n")
        count = Counter(names[a] for a in placed.values())
        print(f"{s}: {sum(names[a] not in CHINA for a in placed.values())} of {sum(total.values())} teams placed, {by_champ} by their championship; "
              f"events without a region: {sum(v is None for v in part_of.values())} of {len(part_of)}")
        print("  " + ", ".join(f"{k} {v}" for k, v in sorted(count.items())))
    print(f"check: everyday events alone agree with the championship for {right} of {tested} teams ({right / tested:.1%})")
    print(f"check: China's provinces give the championship the team went to for {china_right} of {china_tested} teams ({china_right / china_tested:.1%})")
    print(f"check: the teams' answer matches the known region for {same} of {len(both)} cities; {len(new)} new cities filled in")
    print("cities with more than one region:", mixed)


if __name__ == "__main__":
    main()
