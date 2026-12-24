# VEX Skill Analyzer

Ratings, records and a match predictor for VEX V5 robotics teams, over three full seasons: 11,293 teams in Over Under (2023-24), 11,650 in High Stakes (2024-25) and 12,175 in Push Back (2025-26). Using only results from before Worlds, its predictor calls 72 to 77% of World Championship matches right, whereas going by win rate alone gets 62 to 65%.

New to VEX? Matches are two teams against two; each pair is an **alliance**. **Skills** are solo runs, one driven and one programmed. **Worlds** is the season's final championship.

**[Open the app](https://cubicobelus.github.io/vex-skill-analyzer/)** (nothing to install)

![The Push Back leaderboard in the app](images/v3.png)

## How it grew

**v1:** Worked out rankings from 10 Oklahoma high school tournaments, with each one's results exported to a CSV file by hand. As a TSA Software Development entry, the project took third at state.

**v2:** Collecting by hand didn't scale, so this one collected the data itself: a scraper pulled the whole season worldwide, 87,210 matches, into a database with a desktop app on top. That went to TSA nationals in Orlando.

**v3:** Asks whether the ratings are any good. It covers three seasons of official data, and its formulas were tested on how many Worlds matches they called right.

Each version has its own folder.

| Version | Folder | What it is |
|---|---|---|
| State, spring 2024 | `v1-state/` | A terminal script in Python with pandas: records, win rate, margin of victory, strength of schedule and an overall ranking |
| Nationals, June 2024 | `v2-nationals/` | A desktop app over a scraped database of the whole season: leaderboards, team stats, a match predictor and the events |
| Now, December 2026 | `v3/` | A website over three seasons from the official VEX Events API: leaderboards, team pages with every match and award, regions, trends, season records and a match predictor |

**Version 1** (its output, shortened)

![Version 1: Oklahoma rankings and one team's stats in a terminal](images/v1.png)

**Version 2**

![Version 2: the leaderboards tab of the desktop app](images/v2.png)

## How well it works

Share of Worlds matches called right, using only what was known the day before Worlds (3,427, 3,405 and 4,178 matches; ties and teams with no earlier matches are left out):

| Method | Over Under | High Stakes | Push Back |
|---|---|---|---|
| Match predictor | 72.4% | 71.6% | 76.6% |
| RSI (the leaderboard rating) | 69.9% | 69.4% | 72.7% |
| TrueSkill win chance (rebuilt here, the rating VEX stats sites often show) | 66.0% | 63.3% | 67.7% |
| Win rate only | 63.7% | 62.0% | 64.6% |

- The predictor's win chances are realistic. When it gave a team a 90% or better chance at Worlds (94% on average), that team won 94% of the time in Over Under, 94% in High Stakes and 98% in Push Back.
- The estimated score is a rough guide. Its margin is off by about 32, 11 and 29 points on average.
- Each season is scored with weights fitted on the other two, but the formula itself was chosen by looking at these three Worlds. Expect it to do slightly worse on a new season.
- Leagues and events where every match was 0-0 are left out, and awards are not part of any rating.
- `python v3/tools/accuracy.py` prints this table from the data in the repo.

## How the numbers work

**RSI** (Robotics Skill Index) ranks the leaderboard. It answers: how many points does this team add to its alliance's winning margin?

1. Everyone starts at 0. Before each match, the ratings of the four teams say what the margin should be.
2. After the match, all four ratings move by how far off that was. Beating a strong alliance by 20 is worth more than beating a weak one by 20. A team's first matches move it a lot, later ones less, and every match of the season counts.
3. Best driver and programming skills scores are added on top.
4. Low skills scores only count partly. If a team's skills are below what its match results suggest, half the gap counts against it. A team that never ran skills gets the score its match results suggest.
5. Teams with few matches are pulled toward the average, so a team can't top the list off one good day.

The app shows RSI on a scale where a typical team is 50 and 10 points is one standard deviation, so seasons can be compared.

**The match predictor** uses its own formula, picked because it called the most Worlds matches right. It combines four things for each team:

- a rating solved from every match of the season at once, where blowouts are capped and older matches count less (half as much every 120 days). It starts from the team's skills scores and last season's strength, and teams share a part with their region and country;
- how strong its schedule was;
- the points scored in its matches;
- the points allowed in its matches.

How the stat graph and the season graph work is in [v3/README.md](v3/README.md).

## Run it

**Version 1:** reads `AllTournaments.csv` (the 10 tournament CSVs combined) and asks whether you want a leaderboard or a team.

```
pip install pandas
cd v1-state
python main.py
```

**Version 2:** run it from its own folder, because it opens the database by relative path.

```
pip install customtkinter
cd v2-nationals
python main.py
```

**Version 3:** open `v3/app/index.html` in a browser. All its data is already in the repo, so there is nothing to rebuild. How that data was made is in [v3/README.md](v3/README.md).

<details>
<summary><b>More about version 2</b> (files, scraper, database)</summary>

| File | What it is |
|---|---|
| `main.py` | The app: Leaderboards (RSI and skills), Team List, Team Stats, Match Predictor and Events tabs |
| `gatherStats.py` | The scraper: Playwright drives Chromium through RobotEvents event and team pages, and BeautifulSoup parses the match, ranking and skills tables into the database |
| `VexStatisticsUpdate.sql` | Run after scraping: cleans out unplayed and practice matches, then fills each team's totals, averages, win rate, qualification wins and AWP rate |
| `VRCv5OUstats.db` | The SQLite database (17.7 MB): 1,438 events, 87,210 matches, 42,650 event rankings, 32,054 skills results, 11,397 teams (7,942 high school, 3,455 middle school) |

The scraper also needs `pip install beautifulsoup4 playwright` and `playwright install`. As left, it only runs `process_teams()` (filling in team names); the other calls are commented out at the bottom of the file. DB Browser for SQLite was used to run the SQL script. Work on a copy of the database: version 3 reads this one too.

The RSI (Robotics Skill Index) values are in the database, but no recovered file computes them.

</details>

## Credits

- By Ethan Holm. TSA teammate: Alex Dosev.
- Data: [VEX Events](https://events.vex.com/). It belongs to its owners and will be taken down on request.
- Font: Barlow, under the SIL Open Font License (`v3/app/fonts/OFL.txt`).
- TrueSkill is Microsoft's method, rebuilt from the 2006 paper. It is for non-commercial use only, whatever the code license says.

Not affiliated with or endorsed by VEX Robotics, the REC Foundation or TSA.

The code is under the [MIT License](LICENSE). The data, the fonts and the TrueSkill method are not covered by it.
