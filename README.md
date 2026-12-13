# Spanish Women's Basketball Analytics

A small web application for exploring, filtering and comparing player statistics from
**Liga Femenina Endesa** (Spain's top women's basketball league), built as a Data Science
and Engineering portfolio project. Data comes from the official Spanish Basketball
Federation (FEB) rankings pages. Target season: **2025/2026 (completed)**.

> ## Data status
> * **This repository contains no FEB data** (`data/raw/` and the SQLite file are git-ignored).
>   Generate it yourself with the scraper and ETL below. Statistics and player photos belong to
>   the Spanish Basketball Federation (FEB); this is an independent, non-commercial student
>   project, not affiliated with FEB or the league. Photos are not stored: if you set
>   `PLAYER_PHOTO_URL` the browser loads them from FEB's servers.
> * **The scraper was run by hand against the live site** for season 2025/2026: 17 categories,
>   163 players, 16 teams, all rows dated up to matchday 30 (25/04/2026). The ETL report showed no
>   consistency warnings (averages = total / games, games played agree across categories).
>   The scraper itself is **not covered by automated tests against the live site** (the tests
>   are offline), so FEB changing its page could break it. It checks its own work: it stops if a
>   drop-down did not change, if pagination does not advance, or if the page's dates fall outside
>   the requested season.
> * **The test suite uses small synthetic fixtures** (season label `TEST-FIXTURE`, names such
>   as "TEAM ALPHA"). They exist only to test code and are never loaded into the app database.
> * Without imported data the app shows a "No data loaded" notice. It never generates
>   placeholder statistics.
> * Format of FEB's percentage rankings (checked on the live page): `Tot` = `made / attempted`
>   (e.g. `12 / 24`), `Part` = games, `Med` = percentage with decimal comma (e.g. `48,57`).
>   Percentage rankings list only players with enough attempts, so the rest stay NULL.

## Problem it solves
FEB publishes player statistics as many separate ranking tables (one per category, paginated).
That makes it hard to ask questions such as *"who scores 10+ PPG, grabs 5+ rebounds and shoots
35%+ from three?"*. This project merges the tables into one clean SQLite database and adds
search, scouting filters, side-by-side comparison and a persistent shortlist.

## Features
1. **Dashboard** – player/team counts, league averages, top-10 leaderboards (scoring, rebounds, assists) with the leader highlighted, and three Plotly charts (points vs minutes, 3-point % vs attempts, points distribution).
2. **Player Database** – search by name, filter by team, sort by any column, switch between per-game averages and season totals.
3. **Scouting Search** – combinable minimum filters (games, MPG, PPG, RPG, APG, 2P%, 3P%, FT%), minimum attempts (2P/3P/FT), team and name.
4. **Player Comparison** – two players from the same season/phase: table, differences, two charts, warnings for small samples and few shot attempts.
5. **Shortlist** – add / remove / annotate players; stored in SQLite and kept across restarts and re-imports.
6. **Player profile** (click any name) – per-game stats with league rank in each category, made/attempted shooting, season totals.

The interface uses initials avatars coloured per team (decorative, not official team colours). Player photos
are **not** included: no verified photo source was available. If you find one you are allowed to use, set
`PLAYER_PHOTO_URL="https://…/{player_id}.jpg"` before `python run.py`; initials remain as the fallback.
Fonts (Barlow) load from Google Fonts when online and fall back to system fonts offline.

Shot **makes and attempts** are available (from the three percentage rankings) and are stored. Not available because FEB's rankings do not publish it: **position**, field-goal attempts from other categories, advanced metrics.
The app does not invent them and does not create composite player ratings.

## Technologies
Python 3.11+, Pandas, Flask, SQLite, SQLAlchemy 2, Plotly (bundled `plotly.js`, no CDN), HTML/CSS/JS, Pytest.
Scraper only: `requests`, `beautifulsoup4`.

## Data source
`https://www.feb.es/lfendesa/rankings.aspx` – *Rankings Acumulados* ("Ranking Acumulado" of the
Liga Regular). 17 category tables, each with columns `Jugador, Equipo, Tot, Part, Med`
(total, games played, per-game average). I also inspected `estadisticas.aspx` (team statistics only,
no players) and `clasificacion.aspx` (standings); neither is used.
Every player and team link on the site carries the FEB id (`Jugador.aspx?i=<team>&c=<player>`);
those ids are the primary keys here.

## Getting the data
Option A – scraper (run successfully on 2025/2026; see *Data status*):
```bash
pip install -r requirements-scraper.txt
python -m scraper.feb_scraper --season 2025/2026 --out data/raw/2025_2026
```
The scraper checks that each drop-down really changed and that the page's last matchday date falls inside the season; if not, it stops instead of writing mislabelled data. If pagination fails it saves a `debug_*.html` file in the output folder.
Option B – build the CSVs yourself (or fix the scraper's output) in this format, one file per
category (`points.csv`, `rebounds.csv`, `assists.csv`, `minutes.csv`, `pct_3p.csv`, …) in `data/raw/`:

```csv
season,phase,category,player_id,player_name,team_id,team_name,total,games,average
2025/2026,Liga Regular Único,points,1234567,"APELLIDO, NOMBRE",1008918,NOMBRE EQUIPO,185,10,"18,5"
```
* `category` is one of: `points, rebounds, rebounds_off, rebounds_def, assists, steals, turnovers,
  blocks_for, blocks_against, dunks, fouls_received, fouls_committed, efficiency, minutes,
  pct_2p, pct_3p, pct_ft` (FEB's Spanish labels such as `Puntos` also work; if the column is
  missing the file name is used). Missing categories are allowed; their columns become NULL.
* Values are kept as raw text: decimal commas, `%` signs and empty cells are fine.
* For `pct_*` rows FEB's layout is: `total` = `made / attempted` (e.g. `12 / 24`), `average` = percentage (e.g. `48,57`). Empty `total` is fine: makes/attempts become NULL.
* FEB's own headers (`Jugador, Equipo, Tot, Part, Med`) are accepted as aliases.

## ETL process
```
data/raw/*.csv ──extract──▶ transform ──▶ load ──▶ SQLite (data/basketball.db)
```
* **Extract** (`etl/extract.py`): reads every CSV as text; clear errors if none found.
* **Transform** (`etl/transform.py`):
  clean column names → resolve category → validate integer FEB ids (bad rows dropped, reported) →
  parse numbers (decimal comma, `%`, `-`/empty → NULL, never 0; `mm:ss` minutes) →
  remove exact duplicates, report conflicting ones → build team/player dimensions
  (names standardised `APELLIDO, NOMBRE` → `Nombre Apellido`, accent-free search key) →
  **join the categories on `(player_id, team_id)`, never on names** →
  `games_played` = max across categories (disagreements reported) →
  per-game average is the source value; derived as total/games *only* when missing, and reported →
  validation (percentages 0–100, made ≤ attempted, published % vs made/attempted, no negative counts except *Valoración*, average vs total/games check).
* **Load** (`etl/load.py`): upsert on natural keys, so re-running never duplicates rows and keeps the shortlist. Season, phase and source are stored on every row.

```bash
python -m etl.run --raw data/raw --dry-run     # inspect the report first
python -m etl.run --raw data/raw               # load into data/basketball.db
```
A player who changed teams has **one row per team** (FEB lists them per team).

## Database structure
| Table | Key | Content |
|---|---|---|
| `teams` | FEB team id | name |
| `players` | FEB player id | official name, display name, search name |
| `player_stats` | id; unique `(player_id, team_id, season, phase)` | `games_played`, `<cat>_total` and `<cat>_avg` for 14 count categories, `pct_2p/3p/ft` each with `_made` and `_att`, season, phase, source, imported_at. All stats nullable. |
| `shortlist` | id; unique `player_id` | note, added_at |

## Installation and running
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m etl.run --raw data/raw
python run.py                                        # http://127.0.0.1:5000
```

## Tests
```bash
python -m pytest
```
Offline; uses synthetic fixtures in `tests/fixtures/` and a temporary SQLite file per test
(never `data/basketball.db`). Covers cleaning, numeric conversion, NULL handling, id-based joins,
statistics, scouting filters, comparison, DB operations, shortlist persistence (incl. app restart) and routes.

## Limitations and future improvements
* The scraper depends on FEB's current page structure (ASP.NET postbacks) and has no live automated test; it may need fixing if the site changes.
* Single season per database view (the latest imported); no season selector yet.
* The percentage rankings appear to list only players with enough attempts (115 of 170 players in the 3P ranking I saw), so some players have NULL percentages. Even so, use the minimum-attempts filters: a 50% from 4 shots is not a 50% from 100.
* League averages are per player-game over players in the ranking tables; they are not official league figures.
* Future: season selector, team standings page, scraper hardening with recorded HTML fixtures, per-36 views (clearly labelled as derived).
