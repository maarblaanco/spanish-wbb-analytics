"""Scouting shortlist stored in SQLite."""
from sqlalchemy import select

from app.services.players import latest_season, row_dict
from models.entities import Player, PlayerStats, ShortlistEntry, Team


def add(session, player_id: int, note: str | None = None) -> bool:
    """Add a player. Returns False if already shortlisted. Raises ValueError for unknown ids."""
    if session.get(Player, player_id) is None:
        raise ValueError(f"Unknown player id {player_id}")
    if session.execute(select(ShortlistEntry).filter_by(player_id=player_id)).scalar_one_or_none():
        return False
    session.add(ShortlistEntry(player_id=player_id, note=(note or "").strip() or None))
    session.commit()
    return True


def remove(session, player_id: int) -> bool:
    entry = session.execute(select(ShortlistEntry).filter_by(player_id=player_id)).scalar_one_or_none()
    if entry is None:
        return False
    session.delete(entry)
    session.commit()
    return True


def ids(session) -> set:
    return set(session.scalars(select(ShortlistEntry.player_id)))


def update_note(session, player_id: int, note: str) -> bool:
    entry = session.execute(select(ShortlistEntry).filter_by(player_id=player_id)).scalar_one_or_none()
    if entry is None:
        return False
    entry.note = note.strip() or None
    session.commit()
    return True


def list_entries(session, season=None):
    """Shortlisted players with their stat lines for the season (one dict per team line)."""
    season = season or latest_season(session)
    entries = session.execute(select(ShortlistEntry).order_by(ShortlistEntry.added_at)).scalars().all()
    out = []
    for e in entries:
        lines = session.execute(
            select(PlayerStats, Player, Team)
            .join(Player, PlayerStats.player_id == Player.id)
            .join(Team, PlayerStats.team_id == Team.id)
            .where(PlayerStats.player_id == e.player_id, PlayerStats.season == season)).all()
        if lines:
            for ps, pl, tm in lines:
                out.append({**row_dict(ps, pl, tm), "note": e.note, "added_at": e.added_at})
        else:  # shortlisted, but no stats in this season's data
            pl = session.get(Player, e.player_id)
            out.append({"stats_id": None, "player_id": pl.id, "name": pl.display_name, "official_name": pl.official_name,
                        "team_id": None, "team": "-", "pct_3p_att": None, "a3": None,
                        "note": e.note, "added_at": e.added_at,
                        **{k: None for k in ("games", "mpg", "ppg", "rpg", "apg", "pct_2p", "pct_3p", "pct_ft")}})
    return out
