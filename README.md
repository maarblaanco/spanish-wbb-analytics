# Spanish Women's Basketball Analytics

A web app to explore, filter and compare player statistics from **Liga Femenina Endesa**
(Spain's top women's basketball league), season **2025/2026**. Built as a Data Science and
Engineering portfolio project with Python, Pandas, Flask, SQLite, SQLAlchemy and Plotly.

## Why
FEB publishes player statistics as 17 separate, paginated ranking tables. That makes questions
like *"who scores 10+ points, grabs 5+ rebounds and shoots 35%+ from three on 20+ attempts?"*
hard to answer. This project merges the tables into one clean SQLite database and adds search,
scouting filters, comparison and a persistent shortlist.

## Features
* **Dashboard**: leaders in points, rebounds and assists, league averages and three charts.
* **Player Database**: search by name, filter by team, sort any column, per-game or season totals.
* **Scouting Search**: combine minimums for stats, shooting percentages and shot attempts.
* **Player Comparison**: two players side by side, with warnings for small samples.
* **Shortlist**: save players with notes; stored in SQLite and kept across restarts.
* **Player profile**: league rank per category, made/attempted shots, season totals.

Position is not published in FEB's rankings, so it is not shown. The app creates no player
ratings and no advanced metrics.

## Data (read this)
* **The repository contains no FEB data.** The CSVs and the database are git-ignored. You
  generate them yourself with the scraper below. Statistics and photos belong to the Spanish
  Basketball Federation (FEB); this is an independent, non-commercial student project.
* The scraper was **run by hand** on the live site for 2025/2026 (17 categories, 163 players,
  16 teams, up to matchday 30). Automated tests are offline and use **synthetic fixtures**
  (season `TEST-FIXTURE`, names like "TEAM ALPHA"), so FEB changing its pages could break the scraper.
* Missing values stay `NULL` and appear as "–" in the app, never as zero.

Source: `https://www.feb.es/lfendesa/rankings.aspx` ("Ranking Acumulado"). FEB's player and
team ids are the primary keys, and the categories are joined by id, never by name.

## Quick start
```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt -r requirements-scraper.txt

python -m scraper.feb_scraper --season 2025/2026 --out data/raw/2025_2026   # download
python -m etl.run --raw data/raw/2025_2026 --dry-run                        # check the report
python -m etl.run --raw data/raw/2025_2026                                  # load into SQLite
python run.py                                                               # http://127.0.0.1:5000
```
Tests: `python -m pytest`

**Optional photos.** Not stored in the repo. If you want them, the browser can load them from
FEB's servers (check FEB's terms first). Set `PLAYER_PHOTO_URL` before `python run.py`, e.g.
`set PLAYER_PHOTO_URL=https://imagenes.feb.es/Foto.aspx?c={player_id}` on Windows. Initials
are shown if a photo does not load.

## How it works
```
scraper (optional) ─▶ data/raw/*.csv ─▶ ETL (extract, transform, load) ─▶ SQLite ─▶ Flask app
```
* **Scraper** (`scraper/`): downloads one CSV per category. It stops if a drop-down did not change,
  pagination does not advance, or the page dates fall outside the requested season.
* **Transform** (`etl/transform.py`): cleans names and numbers (decimal commas, `%`), removes
  duplicates, validates (percentages 0-100, made ≤ attempted, average ≈ total/games) and reports
  problems. Shooting rankings give `made / attempted` in `Tot` and the percentage in `Med`.
* **Load** (`etl/load.py`): upserts on natural keys, so re-running never duplicates rows and keeps the shortlist.

Tables: `teams` and `players` (FEB ids), `player_stats` (one row per player, team, season and
phase; totals and per-game averages in separate columns; shooting made/attempted), `shortlist`.
A player who changed teams has one row per team.

Project layout: `app/` (Flask and services), `etl/`, `models/`, `scraper/`, `templates/`,
`static/`, `tests/`, `data/`.

### CSV format (if you build the files yourself)
One file per category (`points.csv`, `pct_3p.csv`, ...) in `data/raw/`:
```csv
season,phase,category,player_id,player_name,team_id,team_name,total,games,average
2025/2026,Liga Regular,points,1234567,"APELLIDO, NOMBRE",1008918,NOMBRE EQUIPO,185,10,"18,5"
```
Categories: `points, rebounds, rebounds_off, rebounds_def, assists, steals, turnovers, blocks_for,
blocks_against, dunks, fouls_received, fouls_committed, efficiency, minutes, pct_2p, pct_3p, pct_ft`.
For `pct_*` rows, `total` is `made / attempted` and `average` is the percentage.

## Limitations and ideas
* Depends on FEB's current page structure; no live automated test.
* One season at a time (the latest imported); no season selector yet.
* Shooting percentages exist only for players with enough attempts (e.g. 118 of 163 for 3-pointers),
  so others are `NULL`. Use the minimum-attempts filters: 50% from 4 shots is not 50% from 100.
* League averages come from the ranking tables, not official league figures.
* Ideas: player position and height from each player page, season selector, team standings,
  recorded-HTML tests for the scraper.
