# Version 3 details

## The graphs

**The stat graph** plots any stat against any other. OPR, DPR and CCWM are solved at each event from its qualification matches, the same way as the VEX app, then averaged over the season by matches played. TrueSkill is rebuilt from Microsoft's published method, which is licensed for non-commercial use only; it goes through every match in order and shows skill minus three times its uncertainty.

**The season graph** is the average of all teams by month: alliance score, winning margin, skills and AWP rate. AWPs aren't in the data, so they are what is left of a team's win points after 2 per win and 1 per tie. Leagues and events after Worlds are left out.

## Changing something

The page is plain HTML, CSS and JavaScript with no build step: edit a file in `v3/app/` and reload. The screens are in `v3/app/js/`:

| File | Screen |
|---|---|
| `main.js` | Picks the screen from the address |
| `data.js` | Loads the data files and names their columns |
| `leaderboard.js` | Leaderboard and Skills |
| `team.js`, `charts.js` | Team pages and their charts |
| `regions.js`, `records.js`, `predictor.js` | Regions, Records and Predictor |
| `graph.js`, `timeline.js` | Trends: the stat graph and the season graph |

The leaderboard rating is set at the top of `v3/tools/export_app.py`, the predictor at the top of `v3/tools/predict_model.py`. Changing the leaderboard rating takes a new export, so it needs the databases (next section).

These work from a fresh clone, with only Python and `pip install numpy`:

```
python v3/tools/check_app_data.py
python v3/tools/accuracy.py
python v3/tools/predict_model.py
```

The first checks the data files, the second prints the accuracy table in the main README, and the third works the predictor out again and rewrites its data files.

## How the data is made

The app works as it is: its data is in `v3/app/data/`. These steps are only for making that data again from scratch.

This needs Python with numpy (`pip install numpy`), and your own VEX Events API token in `~/.config/vex-events-token.txt`. From the repo root, for each season (`overunder`, `highstakes`, `pushback`):

```
python v3/tools/pull_official.py --season <season> all
python v3/tools/build_clean.py --season <season>
```

An export needs all three seasons. The pull waits between requests on purpose: about 80 minutes for Over Under and 3 hours for each of the others. Then, once:

```
python v3/tools/export_app.py
python v3/tools/check_app_data.py
```

| Script in `v3/tools/` | What it does |
|---|---|
| `pull_official.py` | Pulls a season from the VEX Events API into a database |
| `build_clean.py` | Builds the clean database the ratings read |
| `rating_test.py` | The rating methods, and the test that compares them |
| `export_app.py` | Works out RSI and the season records, writes the app's data and runs `predict_model.py` to `awards.py` below |
| `predict_model.py` | The match predictor, skills averages and more records |
| `team_regions.py` | Places teams from split states and China in a region |
| `graph_stats.py` | OPR, DPR, CCWM and TrueSkill |
| `timeline.py` | Averages by month |
| `awards.py` | Awards per team |
| `accuracy.py` | How many Worlds matches each method calls right |
| `check_app_data.py` | Checks that the data files are whole and agree with each other |

Version 3 takes some team names, grades and event regions from version 2's 2024 database, so don't scrape over `v2-nationals/VRCv5OUstats.db`.
