"""Load: upsert the transformed data into SQLite.

Natural keys are used, so running the import twice never creates duplicates and
existing rows (and the shortlist that points to them) are updated in place.
"""
import math
from datetime import datetime, timezone

from sqlalchemy import select

from models.entities import Player, PlayerStats, Team
from models.categories import stat_column_names


def _py(value):
    """numpy/NaN -> plain Python / None, so NULL is stored for missing values."""
    if value is None:
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def load(result, session) -> dict:
    counts = {"teams_new": 0, "players_new": 0, "stats_new": 0, "stats_updated": 0}

    for r in result.teams.to_dict("records"):
        team = session.get(Team, int(r["id"]))
        if team is None:
            session.add(Team(id=int(r["id"]), name=r["name"]))
            counts["teams_new"] += 1
        else:
            team.name = r["name"]

    for r in result.players.to_dict("records"):
        player = session.get(Player, int(r["id"]))
        if player is None:
            session.add(Player(id=int(r["id"]), official_name=r["official_name"],
                               display_name=r["display_name"], search_name=r["search_name"]))
            counts["players_new"] += 1
        else:
            player.official_name = r["official_name"]
            player.display_name = r["display_name"]
            player.search_name = r["search_name"]
    session.flush()

    fields = ["games_played"] + stat_column_names()
    now = datetime.now(timezone.utc)
    for r in result.stats.to_dict("records"):
        key = dict(player_id=int(r["player_id"]), team_id=int(r["team_id"]),
                   season=result.season, phase=result.phase)
        row = session.execute(select(PlayerStats).filter_by(**key)).scalar_one_or_none()
        is_new = row is None
        if is_new:
            row = PlayerStats(**key)
            session.add(row)
        for f in fields:
            value = _py(r.get(f))
            setattr(row, f, int(value) if f == "games_played" and value is not None else value)
        row.source = result.source
        row.imported_at = now
        counts["stats_new" if is_new else "stats_updated"] += 1
    session.commit()
    return counts
