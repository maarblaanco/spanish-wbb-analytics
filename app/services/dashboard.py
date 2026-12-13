"""Dashboard numbers (pandas on top of the same query layer)."""
import pandas as pd

from app.services import stats
from app.services.players import latest_season, query_stats
from config import DEFAULT_MIN_GAMES

CATEGORIES = [("ppg", "Points per game"), ("rpg", "Rebounds per game"), ("apg", "Assists per game")]


def build_dashboard(session, min_games=DEFAULT_MIN_GAMES):
    season = latest_season(session)
    if season is None:
        return None
    rows = query_stats(session, season=season)
    df = pd.DataFrame(rows)
    return {
        "season": season, "phase": rows[0]["phase"], "min_games": min_games,
        "n_players": int(df["player_id"].nunique()),
        "n_teams": int(df["team_id"].nunique()),
        "league_avg": {
            "ppg": stats.league_per_game(df, "pts_total"),
            "rpg": stats.league_per_game(df, "reb_total"),
            "apg": stats.league_per_game(df, "ast_total"),
        },
        "top": {k: stats.top_n(df, k, 10, min_games).to_dict("records") for k, _ in CATEGORIES},
        "all_rows": rows,
    }
