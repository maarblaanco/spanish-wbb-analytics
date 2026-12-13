"""Command line entry point:  python -m etl.run --raw data/raw/2025_2026"""
import argparse
import sys

from config import DEFAULT_DB_PATH, DEFAULT_RAW_DIR, DEFAULT_SEASON
from etl.extract import ETLError, read_raw_csvs
from etl.load import load
from etl.transform import transform
from models.categories import stat_column_names
from models.db import init_db, make_engine, make_session_factory, sqlite_url


def run(raw_path, db_url, expect_season=None, dry_run=False, out=print):
    result = transform(read_raw_csvs(raw_path))
    if expect_season and result.season != expect_season:
        raise ETLError(f"CSV season is '{result.season}' but --expect-season is '{expect_season}'")

    out(f"Season: {result.season} | phase: {result.phase}")
    out(f"Teams: {len(result.teams)} | players: {len(result.players)} | "
        f"player-team stat rows: {len(result.stats)}")
    out("NULL counts per stat column (NULL = not available in source):")
    for col in ["games_played"] + stat_column_names():
        n = int(result.stats[col].isna().sum())
        if n:
            out(f"  {col}: {n}")
    for issue in result.issues:
        out(f"[{issue.level.upper()}] {issue.code}: {issue.message}")

    if dry_run:
        out("Dry run: database not modified.")
        return result, None
    engine = make_engine(db_url)
    init_db(engine)
    with make_session_factory(engine)() as session:
        counts = load(result, session)
    out(f"Loaded: {counts}")
    return result, counts


def main(argv=None):
    p = argparse.ArgumentParser(description="Import FEB ranking CSVs into SQLite.")
    p.add_argument("--raw", default=str(DEFAULT_RAW_DIR), help="CSV file or directory")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite file")
    p.add_argument("--expect-season", default=DEFAULT_SEASON,
                   help="abort if the CSVs contain another season (default: %(default)s)")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    try:
        run(args.raw, sqlite_url(args.db), args.expect_season, args.dry_run)
    except ETLError as e:
        print(f"ETL error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
