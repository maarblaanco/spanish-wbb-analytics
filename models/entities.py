"""Database tables.

teams / players use the original FEB ids as primary keys. ``player_stats``
holds one row per (player, team, season, phase): a player who played for two
teams in one season has two rows, because FEB lists them per team.

Totals and per-game averages are separate columns (``points_total`` vs
``points_avg``). Every stat column is nullable: NULL means "not available in
the source", never zero.
"""
from datetime import datetime, timezone

from sqlalchemy import (Column, DateTime, Float, ForeignKey, Integer, String,
                        UniqueConstraint)
from sqlalchemy.orm import relationship

from models.categories import CATEGORIES
from models.db import Base


def _now():
    return datetime.now(timezone.utc)


class Team(Base):
    __tablename__ = "teams"
    id = Column(Integer, primary_key=True, autoincrement=False)  # FEB team id
    name = Column(String, nullable=False)
    stats = relationship("PlayerStats", back_populates="team")


class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True, autoincrement=False)  # FEB player id
    official_name = Column(String, nullable=False)   # "APELLIDO, NOMBRE" as published
    display_name = Column(String, nullable=False)    # "Nombre Apellido"
    search_name = Column(String, nullable=False, index=True)  # lowercase, no accents
    stats = relationship("PlayerStats", back_populates="player")


class PlayerStats(Base):
    __tablename__ = "player_stats"
    __table_args__ = (UniqueConstraint("player_id", "team_id", "season", "phase"),)

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False, index=True)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False, index=True)
    season = Column(String, nullable=False, index=True)
    phase = Column(String, nullable=False)
    source = Column(String, nullable=False)
    games_played = Column(Integer)
    imported_at = Column(DateTime(timezone=True), default=_now)

    player = relationship("Player", back_populates="stats")
    team = relationship("Team", back_populates="stats")


# One column per category (total + avg for counts, single value for percentages).
for _c in CATEGORIES:
    if _c.kind == "count":
        setattr(PlayerStats, f"{_c.key}_total", Column(f"{_c.key}_total", Float))
        setattr(PlayerStats, f"{_c.key}_avg", Column(f"{_c.key}_avg", Float))
    else:
        for _name in (_c.key, f"{_c.key}_made", f"{_c.key}_att"):
            setattr(PlayerStats, _name, Column(_name, Float))


class ShortlistEntry(Base):
    __tablename__ = "shortlist"
    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False, unique=True)
    note = Column(String)
    added_at = Column(DateTime(timezone=True), default=_now)
    player = relationship("Player")
