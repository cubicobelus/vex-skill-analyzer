"""Build v3's clean SQLite database from the raw official pull.

Reads ../data/<season>-official.db (read-only), builds ../data/<season>-clean.db.tmp from scratch, then
replaces ../data/<season>-clean.db. The raw database is never written. Same input gives the same output
(except the built_at row in Meta).

What the clean database adds over the raw one: declared foreign keys and CHECK constraints, every time in UTC
('YYYY-MM-DDTHH:MM:SSZ'), the local event calendar date, event flags (league, scrimmage, has matches, has
skills), team details joined in, and two views the rating test reads:
  RatedMatch      one row per match the ratings use, with Seq = the replay order (no leagues, practice matches or
                  events where every match was 0-0)
  RatedTeamMatch  the same matches, one row per team

Awards are for display only; the ratings don't read them.

Usage (from the repo root):
    py -3 -I v3/tools/build_clean.py [--season overunder|highstakes|pushback]
"""
import argparse, os, sqlite3, sys
from datetime import datetime, timezone
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# One-day tournaments whose names contain "league" but which are not leagues.
NOT_LEAGUE = {
    "overunder": ("RE-VRC-23-2658", "RE-VRC-23-2866", "RE-VRC-23-3674", "RE-VRC-23-4371"),
    "highstakes": ("RE-V5RC-24-6730", "RE-V5RC-24-6731", "RE-V5RC-25-6837", "RE-V5RC-24-8549"),
    "pushback": ("RE-V5RC-25-1208", "RE-V5RC-25-2090", "RE-V5RC-25-2240", "RE-V5RC-25-2283", "RE-V5RC-25-2323"),
}

# Events played days after their listed date (every match started then): the real date, for the replay order.
PLAYED_ON = {
    "overunder": {},
    "highstakes": {"RE-V5RC-24-8739": "2025-02-16"},
    "pushback": {"RE-V5RC-25-3071": "2026-02-09"},
}

# Teams VEX files under two IDs, matches under one and skills under the other: {ID on the skills: ID on the matches}.
# A number used twice is not enough to join two IDs: in Over Under, 74177E is two teams that played the same events.
SKILLS_ID = {
    "overunder": {},
    "highstakes": {},
    "pushback": {107635: 153993, 70332: 128386},     # 74177E, 7983X
}

ROUNDS = [(1, "Practice", 0, 0), (2, "Qualification", 0, 1), (7, "Elimination (round 7)", 1, 2),
          (6, "Round of 16", 1, 3), (3, "Quarterfinal", 1, 4), (4, "Semifinal", 1, 5), (5, "Final", 1, 6)]


def schema(grades):
    grade_check = "CHECK (Grade IS NULL OR Grade IN (%s))" % ", ".join("'%s'" % g.replace("'", "''") for g in grades)
    return f"""
CREATE TABLE Meta (Key TEXT PRIMARY KEY, Value TEXT);
CREATE TABLE Round (
  Round INTEGER PRIMARY KEY, Name TEXT NOT NULL, IsElim INTEGER NOT NULL CHECK (IsElim IN (0,1)),
  StageOrder INTEGER NOT NULL);
CREATE TABLE Event (
  EventID INTEGER PRIMARY KEY, Sku TEXT NOT NULL UNIQUE, Name TEXT NOT NULL, EventDate TEXT NOT NULL, EndDate TEXT,
  StartUTC TEXT, EndUTC TEXT,
  Level TEXT CHECK (Level IN ('World','Signature','National','Regional','State','Other')),
  Venue TEXT, City TEXT, Region TEXT, Country TEXT, Lat REAL, Lon REAL,
  IsLeague INTEGER NOT NULL CHECK (IsLeague IN (0,1)), IsScrimmage INTEGER NOT NULL CHECK (IsScrimmage IN (0,1)),
  HasMatches INTEGER NOT NULL CHECK (HasMatches IN (0,1)), HasSkills INTEGER NOT NULL CHECK (HasSkills IN (0,1)));
CREATE TABLE Division (
  EventID INTEGER NOT NULL REFERENCES Event, DivisionID INTEGER NOT NULL, Name TEXT, Ord INTEGER,
  PRIMARY KEY (EventID, DivisionID));
CREATE TABLE Team (
  TeamID INTEGER PRIMARY KEY, TeamNumber TEXT NOT NULL, IsPlaceholder INTEGER NOT NULL CHECK (IsPlaceholder IN (0,1)),
  TeamName TEXT, Organization TEXT, City TEXT, Region TEXT, Country TEXT, Grade TEXT {grade_check}, Program TEXT);
CREATE TABLE Match (
  MatchID INTEGER PRIMARY KEY, EventID INTEGER NOT NULL REFERENCES Event, DivisionID INTEGER NOT NULL,
  Round INTEGER NOT NULL REFERENCES Round, Instance INTEGER, MatchNum INTEGER, Name TEXT,
  ScheduledUTC TEXT, StartedUTC TEXT, Field TEXT, RedScore INTEGER, BlueScore INTEGER,
  Played INTEGER NOT NULL CHECK (Played IN (0,1)),
  FOREIGN KEY (EventID, DivisionID) REFERENCES Division (EventID, DivisionID));
CREATE TABLE MatchTeam (
  MatchID INTEGER NOT NULL REFERENCES Match, Color TEXT NOT NULL CHECK (Color IN ('red','blue')),
  Slot INTEGER NOT NULL CHECK (Slot >= 1), TeamID INTEGER NOT NULL REFERENCES Team,
  Sitting INTEGER NOT NULL CHECK (Sitting IN (0,1)), PRIMARY KEY (MatchID, Color, Slot));
CREATE TABLE Ranking (
  EventID INTEGER NOT NULL REFERENCES Event, DivisionID INTEGER NOT NULL, TeamID INTEGER NOT NULL REFERENCES Team,
  Rank INTEGER, Wins INTEGER CHECK (Wins >= 0), Losses INTEGER CHECK (Losses >= 0), Ties INTEGER CHECK (Ties >= 0),
  WP INTEGER, AP INTEGER, SP INTEGER, HighScore INTEGER, AvgPoints REAL, TotalPoints INTEGER,
  PRIMARY KEY (EventID, DivisionID, TeamID),
  FOREIGN KEY (EventID, DivisionID) REFERENCES Division (EventID, DivisionID));
CREATE TABLE Skill (
  SkillID INTEGER PRIMARY KEY, EventID INTEGER NOT NULL REFERENCES Event, DivisionID INTEGER,
  TeamID INTEGER NOT NULL REFERENCES Team, Type TEXT NOT NULL CHECK (Type IN ('driver','programming')),
  Rank INTEGER, Score INTEGER NOT NULL CHECK (Score >= 0), Attempts INTEGER CHECK (Attempts >= 0));
CREATE TABLE Award (
  AwardID INTEGER PRIMARY KEY, EventID INTEGER NOT NULL REFERENCES Event, Ord INTEGER, Title TEXT NOT NULL,
  Designation TEXT CHECK (Designation IN ('tournament','division')),
  Classification TEXT CHECK (Classification IN ('champion','finalist','semifinalist','quarterfinalist')),
  IndividualWinners INTEGER NOT NULL CHECK (IndividualWinners >= 0));
-- TeamID has no foreign key: a team can win an award without a match, ranking or skills row, so it may not be in Team.
CREATE TABLE AwardTeam (
  AwardID INTEGER NOT NULL REFERENCES Award, Slot INTEGER NOT NULL CHECK (Slot >= 1), DivisionID INTEGER,
  TeamID INTEGER NOT NULL, TeamNumber TEXT NOT NULL, PRIMARY KEY (AwardID, Slot));
CREATE TABLE AwardQualification (
  AwardID INTEGER NOT NULL REFERENCES Award, Slot INTEGER NOT NULL CHECK (Slot >= 1), Qualification TEXT NOT NULL,
  PRIMARY KEY (AwardID, Slot));
CREATE INDEX MatchEvent ON Match (EventID, DivisionID);
CREATE INDEX MatchTeamTeam ON MatchTeam (TeamID);
CREATE INDEX SkillTeam ON Skill (TeamID);
CREATE INDEX SkillEvent ON Skill (EventID);
CREATE INDEX RankingTeam ON Ranking (TeamID);
CREATE INDEX AwardEvent ON Award (EventID);
CREATE INDEX AwardTeamTeam ON AwardTeam (TeamID);
"""


VIEWS = """
CREATE VIEW RatedMatch AS
WITH act AS (
  SELECT mt.MatchID, mt.Color, mt.TeamID, t.IsPlaceholder,
         ROW_NUMBER() OVER (PARTITION BY mt.MatchID, mt.Color ORDER BY mt.Slot) AS rn
  FROM MatchTeam mt JOIN Team t ON t.TeamID = mt.TeamID
  WHERE mt.Sitting = 0),
ok AS (
  SELECT MatchID FROM act GROUP BY MatchID
  HAVING SUM(Color = 'red') = 2 AND SUM(Color = 'blue') = 2 AND SUM(IsPlaceholder) = 0),
base AS (
  SELECT m.MatchID, m.EventID, m.DivisionID, e.EventDate, m.Round, r.IsElim, r.StageOrder, m.Instance, m.MatchNum,
         m.StartedUTC, m.RedScore, m.BlueScore,
         (SELECT TeamID FROM act WHERE MatchID = m.MatchID AND Color = 'red' AND rn = 1) AS Red1,
         (SELECT TeamID FROM act WHERE MatchID = m.MatchID AND Color = 'red' AND rn = 2) AS Red2,
         (SELECT TeamID FROM act WHERE MatchID = m.MatchID AND Color = 'blue' AND rn = 1) AS Blue1,
         (SELECT TeamID FROM act WHERE MatchID = m.MatchID AND Color = 'blue' AND rn = 2) AS Blue2
  FROM Match m JOIN Event e ON e.EventID = m.EventID JOIN Round r ON r.Round = m.Round
  WHERE m.Played = 1 AND e.IsLeague = 0 AND m.Round <> 1 AND m.MatchID IN (SELECT MatchID FROM ok)
    AND m.EventID IN (SELECT EventID FROM Match WHERE RedScore + BlueScore > 0))
SELECT MatchID, EventID, DivisionID, EventDate, Round, IsElim, StageOrder, Instance, MatchNum, StartedUTC,
       RedScore, BlueScore, Red1, Red2, Blue1, Blue2,
       ROW_NUMBER() OVER (ORDER BY EventDate, EventID, DivisionID, StageOrder, MatchNum, Instance, MatchID) AS Seq
FROM base;

CREATE VIEW RatedTeamMatch AS
SELECT Seq, MatchID, EventID, EventDate, Round, IsElim, TeamID, Color, Partner, Score, OppScore,
       CASE WHEN Score > OppScore THEN 'W' WHEN Score < OppScore THEN 'L' ELSE 'T' END AS Result
FROM (
  SELECT Seq, MatchID, EventID, EventDate, Round, IsElim, Red1 AS TeamID, 'red' AS Color, Red2 AS Partner,
         RedScore AS Score, BlueScore AS OppScore FROM RatedMatch
  UNION ALL
  SELECT Seq, MatchID, EventID, EventDate, Round, IsElim, Red2, 'red', Red1, RedScore, BlueScore FROM RatedMatch
  UNION ALL
  SELECT Seq, MatchID, EventID, EventDate, Round, IsElim, Blue1, 'blue', Blue2, BlueScore, RedScore FROM RatedMatch
  UNION ALL
  SELECT Seq, MatchID, EventID, EventDate, Round, IsElim, Blue2, 'blue', Blue1, BlueScore, RedScore FROM RatedMatch);
"""


def utc(s):
    """ISO timestamp with an offset -> 'YYYY-MM-DDTHH:MM:SSZ'; None stays None."""
    if not s:
        return None
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


skipped = []


def insert(db, table, sql, rows):
    """Insert row by row; a row that breaks a constraint is skipped, counted and listed, never silent."""
    n = 0
    for row in rows:
        try:
            db.execute(sql, row)
            n += 1
        except sqlite3.IntegrityError as e:
            skipped.append((table, row, str(e)))
    return n


def main():
    ap = argparse.ArgumentParser(description="Build one season's clean database from its raw official pull.")
    ap.add_argument("--season", choices=sorted(NOT_LEAGUE), default="overunder")
    season = ap.parse_args().season
    RAW, OUT, TMP = (DATA / f"{season}-{end}" for end in ("official.db", "clean.db", "clean.db.tmp"))
    if not RAW.exists():
        sys.exit(f"No raw database at {RAW}")
    if TMP.exists():
        TMP.unlink()
    raw = sqlite3.connect(f"file:{RAW.as_posix()}?mode=ro", uri=True)
    if not raw.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'Award'").fetchone():
        sys.exit(f"{RAW.name} has no awards. Run pull_official.py awards --season {season} first.")
    grades = [r[0] for r in raw.execute("SELECT DISTINCT Grade FROM TeamInfo WHERE Grade IS NOT NULL ORDER BY Grade")]
    print("distinct Grade values:", grades)

    db = sqlite3.connect(TMP)
    db.executescript(schema(grades))
    db.execute("PRAGMA foreign_keys = ON")

    insert(db, "Meta", "INSERT INTO Meta VALUES (?,?)", raw.execute("SELECT Key, Value FROM Meta ORDER BY Key"))
    insert(db, "Meta", "INSERT INTO Meta VALUES (?,?)", [
        ("built_at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")), ("built_from", RAW.name)])
    insert(db, "Round", "INSERT INTO Round VALUES (?,?,?,?)", ROUNDS)

    played_events = {r[0] for r in raw.execute(
        "SELECT DISTINCT EventID FROM Match WHERE Started IS NOT NULL OR COALESCE(RedScore,0) + COALESCE(BlueScore,0) > 0")}
    skill_events = {r[0] for r in raw.execute("SELECT DISTINCT EventID FROM Skill")}

    def events():
        for (eid, sku, name, start, end, level, venue, city, region, country, lat, lon) in raw.execute(
                "SELECT EventID, Sku, Name, Start, End, Level, Venue, City, Region, Country, Lat, Lon FROM Event ORDER BY EventID"):
            low = (name or "").lower()
            league = int("league" in low and sku not in NOT_LEAGUE[season])
            yield (eid, sku, name, PLAYED_ON[season].get(sku, (start or "")[:10]), (end or "")[:10] or None, utc(start), utc(end), level, venue,
                   city, region, country, lat, lon, league, int("scrimmage" in low),
                   int(eid in played_events), int(eid in skill_events))
    insert(db, "Event", "INSERT INTO Event VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", events())

    insert(db, "Division", "INSERT INTO Division VALUES (?,?,?,?)",
           raw.execute("SELECT EventID, DivisionID, Name, Ord FROM Division ORDER BY EventID, DivisionID"))

    insert(db, "Team", "INSERT INTO Team VALUES (?,?,?,?,?,?,?,?,?,?)", raw.execute(
        """SELECT t.TeamID, t.TeamNumber, t.TeamNumber = 'Missing', i.TeamName, i.Organization, i.City, i.Region,
                  i.Country, i.Grade, i.Program
           FROM Team t LEFT JOIN TeamInfo i ON i.TeamID = t.TeamID ORDER BY t.TeamID"""))

    def matches():
        for (mid, eid, did, rnd, inst, num, name, sched, started, field, rs, bs) in raw.execute(
                """SELECT MatchID, EventID, DivisionID, Round, Instance, MatchNum, Name, Scheduled, Started, Field,
                          RedScore, BlueScore FROM Match ORDER BY MatchID"""):
            played = int(started is not None or (rs or 0) + (bs or 0) > 0)
            yield (mid, eid, did, rnd, inst, num, name, utc(sched), utc(started), field, rs, bs, played)
    insert(db, "Match", "INSERT INTO Match VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", matches())

    insert(db, "MatchTeam", "INSERT INTO MatchTeam VALUES (?,?,?,?,?)",
           raw.execute("SELECT MatchID, Color, Slot, TeamID, Sitting FROM MatchTeam ORDER BY MatchID, Color, Slot"))
    insert(db, "Ranking", "INSERT INTO Ranking VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", raw.execute(
        """SELECT EventID, DivisionID, TeamID, Rank, Wins, Losses, Ties, WP, AP, SP, HighScore, AvgPoints, TotalPoints
           FROM Ranking ORDER BY EventID, DivisionID, TeamID"""))
    insert(db, "Skill", "INSERT INTO Skill VALUES (?,?,?,?,?,?,?,?)", (
        (*r[:3], SKILLS_ID[season].get(r[3], r[3]), *r[4:]) for r in raw.execute(
            "SELECT SkillID, EventID, DivisionID, TeamID, Type, Rank, Score, Attempts FROM Skill ORDER BY SkillID")))
    insert(db, "Award", "INSERT INTO Award VALUES (?,?,?,?,?,?,?)", raw.execute(
        """SELECT AwardID, EventID, Ord, TRIM(Title), Designation, Classification, IndividualWinners
           FROM Award ORDER BY AwardID"""))
    insert(db, "AwardTeam", "INSERT INTO AwardTeam VALUES (?,?,?,?,?)", raw.execute(
        "SELECT AwardID, Slot, DivisionID, TeamID, TeamNumber FROM AwardTeam ORDER BY AwardID, Slot"))
    insert(db, "AwardQualification", "INSERT INTO AwardQualification VALUES (?,?,?)", raw.execute(
        "SELECT AwardID, Slot, Qualification FROM AwardQualification ORDER BY AwardID, Slot"))
    db.commit()
    raw.close()

    db.executescript(VIEWS)
    db.commit()

    print("\nRows skipped for breaking a constraint:", len(skipped))
    for t, row, err in skipped[:50]:
        print(" ", t, row, err)
    print()
    for t in ("Meta", "Round", "Event", "Division", "Team", "Match", "MatchTeam", "Ranking", "Skill", "Award", "AwardTeam",
              "AwardQualification", "RatedMatch", "RatedTeamMatch"):
        print(f"{t}: {db.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]}")
    print("IsLeague = 1:", db.execute("SELECT COUNT(*) FROM Event WHERE IsLeague = 1").fetchone()[0])
    print("IsScrimmage = 1:", db.execute("SELECT COUNT(*) FROM Event WHERE IsScrimmage = 1").fetchone()[0])
    print("foreign_key_check:", db.execute("PRAGMA foreign_key_check").fetchall())
    print("integrity_check:", db.execute("PRAGMA integrity_check").fetchall())
    db.close()
    os.replace(TMP, OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
