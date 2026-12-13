"""The 17 ranking categories offered by FEB's rankings page.

Each FEB ranking table has the columns ``Tot`` (season total), ``Part``
(games played) and ``Med`` (per-game average) for count categories. The three
shooting-percentage rankings are stored as a single percentage value.

The labels in ``label_es`` are copied from the category drop-down on
https://www.feb.es/lfendesa/rankings.aspx.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    key: str       # internal key; prefix of the database columns
    label_es: str  # label as shown by FEB
    kind: str      # "count" (total + average) or "percent"


CATEGORIES = [
    Category("points", "Puntos", "count"),
    Category("rebounds", "Rebotes Totales", "count"),
    Category("rebounds_off", "Rebotes Ofensivos", "count"),
    Category("rebounds_def", "Rebotes Defensivos", "count"),
    Category("assists", "Asistencias", "count"),
    Category("steals", "Balones recuperados", "count"),
    Category("turnovers", "Balones perdidos", "count"),
    Category("blocks_for", "Tapones a favor", "count"),
    Category("blocks_against", "Tapones en contra", "count"),
    Category("dunks", "Mates", "count"),
    Category("fouls_received", "Faltas recibidas", "count"),
    Category("fouls_committed", "Faltas cometidas", "count"),
    Category("efficiency", "Valoración", "count"),
    Category("minutes", "Minutos jugados", "count"),
    Category("pct_2p", "% Tiros de 2", "percent"),
    Category("pct_3p", "% Tiros de 3", "percent"),
    Category("pct_ft", "% Tiros Libres", "percent"),
]

COUNT_CATEGORIES = [c for c in CATEGORIES if c.kind == "count"]
PERCENT_CATEGORIES = [c for c in CATEGORIES if c.kind == "percent"]
CATEGORY_KEYS = [c.key for c in CATEGORIES]


def stat_column_names():
    """All stat columns of the wide player_stats table, in a stable order."""
    names = []
    for c in CATEGORIES:
        if c.kind == "count":
            names += [f"{c.key}_total", f"{c.key}_avg"]
        else:
            names += [c.key, f"{c.key}_made", f"{c.key}_att"]
    return names
