"""Player profile: stat lines plus league rank in each per-game category."""
import pandas as pd

from app.services import stats
from app.services.players import latest_season, query_stats
from config import DEFAULT_MIN_GAMES
from models.entities import Player

RANKED = [("ppg", "Points"), ("rpg", "Rebounds"), ("apg", "Assists"), ("mpg", "Minutes"), ("spg", "Steals")]


def build_profile(session, player_id: int, min_games: int = DEFAULT_MIN_GAMES):
    player = session.get(Player, player_id)
    season = latest_season(session)
    if player is None or season is None:
        return None
    rows = query_stats(session, season=season)
    df = pd.DataFrame(rows)
    ranks = {key: stats.add_rank(df, key, min_games) for key, _ in RANKED}

    lines = []
    for i, row in enumerate(rows):
        if row["player_id"] != player_id:
            continue
        line_ranks = {}
        for key, label in RANKED:
            value = ranks[key].iloc[i]
            line_ranks[key] = None if pd.isna(value) else {"rank": int(value), "of": int(ranks[key].notna().sum())}
        lines.append({**row, "ranks": line_ranks})
    if not lines:
        return None
    return {"player": player, "season": season, "lines": lines, "min_games": min_games,
            "ranked": RANKED}
