"""Player database queries (SQL via SQLAlchemy). Also used by scouting."""
from sqlalchemy import func, select

from etl.transform import search_key
from models.entities import Player, PlayerStats, Team

# Output key -> PlayerStats column. Per-game ("avg") and total columns are distinct.
FIELDS = {
    "games": "games_played",
    "mpg": "minutes_avg", "ppg": "points_avg", "rpg": "rebounds_avg", "apg": "assists_avg",
    "spg": "steals_avg", "bpg": "blocks_for_avg", "topg": "turnovers_avg",
    "pct_2p": "pct_2p", "pct_3p": "pct_3p", "pct_ft": "pct_ft",
    "m2": "pct_2p_made", "a2": "pct_2p_att", "m3": "pct_3p_made", "a3": "pct_3p_att",
    "mft": "pct_ft_made", "aft": "pct_ft_att",
    "min_total": "minutes_total", "pts_total": "points_total",
    "reb_total": "rebounds_total", "ast_total": "assists_total",
    "stl_total": "steals_total", "blk_total": "blocks_for_total", "to_total": "turnovers_total",
}
SORT_COLUMNS = {"name": Player.display_name, "team": Team.name,
                **{k: getattr(PlayerStats, v) for k, v in FIELDS.items()}}

# Filter name -> output key. A filter means "value >= threshold"; rows where the
# statistic is NULL never match (we do not know their value).
MINIMUM_FILTERS = {
    "min_games": "games", "min_mpg": "mpg", "min_ppg": "ppg", "min_rpg": "rpg",
    "min_apg": "apg", "min_spg": "spg", "min_pct_2p": "pct_2p",
    "min_pct_3p": "pct_3p", "min_pct_ft": "pct_ft",
    "min_att_2p": "a2", "min_att_3p": "a3", "min_att_ft": "aft",
}


def latest_season(session):
    return session.scalar(select(func.max(PlayerStats.season)))


def row_dict(ps, player, team):
    d = {"stats_id": ps.id, "player_id": player.id, "name": player.display_name,
         "official_name": player.official_name, "team_id": team.id, "team": team.name,
         "season": ps.season, "phase": ps.phase}
    d.update({key: getattr(ps, col) for key, col in FIELDS.items()})
    return d


def query_stats(session, *, season=None, text=None, team_id=None, minimums=None,
                sort="ppg", descending=True, limit=None):
    season = season or latest_season(session)
    if season is None:
        return []
    if sort not in SORT_COLUMNS:
        raise ValueError(f"Unknown sort column: {sort}")

    stmt = (select(PlayerStats, Player, Team)
            .join(Player, PlayerStats.player_id == Player.id)
            .join(Team, PlayerStats.team_id == Team.id)
            .where(PlayerStats.season == season))
    if text and text.strip():
        stmt = stmt.where(Player.search_name.contains(search_key(text), autoescape=True))
    if team_id is not None:
        stmt = stmt.where(PlayerStats.team_id == team_id)
    for name, value in (minimums or {}).items():
        if name not in MINIMUM_FILTERS:
            raise ValueError(f"Unknown filter: {name}")
        if value is not None:
            stmt = stmt.where(getattr(PlayerStats, FIELDS[MINIMUM_FILTERS[name]]) >= value)

    col = SORT_COLUMNS[sort]
    order = col.desc().nulls_last() if descending else col.asc().nulls_last()
    stmt = stmt.order_by(order, Player.display_name)
    if limit:
        stmt = stmt.limit(limit)
    return [row_dict(*r) for r in session.execute(stmt).all()]


def list_teams(session, season=None):
    season = season or latest_season(session)
    stmt = (select(Team.id, Team.name).join(PlayerStats, PlayerStats.team_id == Team.id)
            .where(PlayerStats.season == season).distinct().order_by(Team.name))
    return [{"id": i, "name": n} for i, n in session.execute(stmt).all()]
