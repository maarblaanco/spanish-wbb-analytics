"""Statistical calculations on top of the source-provided statistics.

Only simple, transparent aggregates. No composite player ratings.
"""
import pandas as pd


def league_per_game(df: pd.DataFrame, total_col: str, games_col: str = "games"):
    """League average per player-game: sum(totals) / sum(games).

    Rows with a NULL total or NULL games are skipped. Returns None if nothing is usable.
    """
    sub = df[[total_col, games_col]].dropna()
    games = sub[games_col].sum()
    return None if games == 0 else float(sub[total_col].sum() / games)


def top_n(df: pd.DataFrame, col: str, n: int = 10, min_games: int = 0) -> pd.DataFrame:
    """Rank by a per-game column, ignoring NULLs and players below ``min_games``."""
    sub = df[df[col].notna() & (df["games"].fillna(0) >= min_games)]
    return sub.sort_values([col, "name"], ascending=[False, True]).head(n)


def add_rank(df: pd.DataFrame, col: str, min_games: int = 0) -> pd.Series:
    """Rank (1 = highest, ties share a rank) within players with >= min_games; NaN otherwise."""
    eligible = df[col].where(df["games"].fillna(0) >= min_games)
    return eligible.rank(ascending=False, method="min")
