"""Transform: clean, validate and join the per-category ranking tables.

Design rules
------------
* Categories are joined on FEB ``player_id`` (+ ``team_id``), never on names.
* Missing values stay NULL (NaN here, None in the database). A missing
  percentage is never turned into 0.
* Totals and per-game averages are kept in separate columns.
* Nothing is invented: shooting attempts/makes and advanced metrics are not in
  the rankings and are not created. A per-game average is only derived
  (total / games) if the source average is missing, and that is reported.
"""
import re
import unicodedata
from dataclasses import dataclass, field

import pandas as pd

from config import DEFAULT_PHASE, SOURCE_NAME
from etl.extract import ETLError
from models.categories import CATEGORIES, COUNT_CATEGORIES, PERCENT_CATEGORIES

REQUIRED_COLUMNS = ["season", "category", "player_id", "player_name",
                    "team_id", "team_name", "total", "games", "average"]

# FEB's own table headers -> internal names (lets a hand-made CSV use them).
COLUMN_ALIASES = {
    "temporada": "season", "fase": "phase", "categoria": "category",
    "jugador": "player_name", "jugadora": "player_name", "equipo": "team_name",
    "tot": "total", "part": "games", "med": "average",
    "id_jugador": "player_id", "id_equipo": "team_id",
}
MISSING_TOKENS = {"", "-", "--", "—", "–", "nan", "none", "null", "n/d", "n.d.", "s/d"}

# Tolerance when checking average == total / games (FEB rounds to 2 decimals).
AVG_TOLERANCE = 0.06


@dataclass
class Issue:
    level: str   # "info" | "warning" | "error"
    code: str
    message: str


@dataclass
class TransformResult:
    season: str
    phase: str
    source: str
    teams: pd.DataFrame
    players: pd.DataFrame
    stats: pd.DataFrame
    issues: list = field(default_factory=list)

    def issues_by_level(self, level):
        return [i for i in self.issues if i.level == level]


# --------------------------------------------------------------- text helpers
def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))


def clean_column_name(name: str) -> str:
    name = strip_accents(str(name)).strip().lower()
    name = re.sub(r"[^a-z0-9]+", "_", name).strip("_")
    return COLUMN_ALIASES.get(name, name)


def clean_text(value) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()


def display_name(official: str) -> str:
    """'DOOGAN, MARGARET CHRISTINE' -> 'Margaret Christine Doogan'."""
    official = clean_text(official)
    if "," in official:
        last, first = [p.strip() for p in official.split(",", 1)]
        official_ordered = f"{first} {last}".strip()
    else:
        official_ordered = official
    return official_ordered.title()


def search_key(text: str) -> str:
    return strip_accents(clean_text(text)).lower()


# ------------------------------------------------------------ number parsing
def parse_number(value):
    """Parse '12,5', '45.2%', '1.234,5', '' ... -> float, or None if missing/invalid.

    Spanish decimal comma is supported. A lone '.' is read as a decimal point.
    """
    if value is None:
        return None
    s = str(value).strip().replace("%", "").replace("\u00a0", "").replace(" ", "")
    if s.lower() in MISSING_TOKENS:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        number = float(s)
    except ValueError:
        return None
    return None if number != number else number  # NaN guard


def parse_made_attempts(value):
    """FEB shows shooting totals as 'made / attempted' (e.g. '12 / 24') -> (12, 24), else (None, None)."""
    m = re.fullmatch(r"(\d+)\s*/\s*(\d+)", "" if value is None else str(value).strip())
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def parse_minutes(value):
    """Like parse_number, but also accepts 'mm:ss' (returned as decimal minutes)."""
    s = "" if value is None else str(value).strip()
    m = re.fullmatch(r"(\d+):([0-5]\d)", s)
    if m:
        return int(m.group(1)) + int(m.group(2)) / 60
    return parse_number(s)


# ---------------------------------------------------------------- category map
_CATEGORY_LOOKUP = {}
for _c in CATEGORIES:
    _CATEGORY_LOOKUP[search_key(_c.key)] = _c.key
    _CATEGORY_LOOKUP[search_key(_c.label_es)] = _c.key
_KIND = {c.key: c.kind for c in CATEGORIES}


def resolve_category(value):
    return _CATEGORY_LOOKUP.get(search_key(value))


# --------------------------------------------------------------------- steps
def clean_columns(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.rename(columns=clean_column_name)
    if df.columns.duplicated().any():
        raise ETLError("Duplicate column names after cleaning: "
                       f"{df.columns[df.columns.duplicated()].tolist()}")
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ETLError(f"Missing required columns: {missing}")
    if "phase" not in df.columns:
        df["phase"] = DEFAULT_PHASE
    return df


def _parse_rows(df: pd.DataFrame, issues: list) -> pd.DataFrame:
    df = df.copy()
    for col in ["season", "phase", "category", "player_name", "team_name"]:
        df[col] = df[col].map(clean_text)

    # Categories
    df["category"] = df["category"].map(resolve_category)
    bad = df["category"].isna()
    if bad.any():
        issues.append(Issue("warning", "unknown_category",
                            f"{int(bad.sum())} rows dropped: unknown category"))
        df = df[~bad]

    # IDs (needed for every join)
    for col in ["player_id", "team_id"]:
        df[col] = pd.to_numeric(df[col].map(clean_text), errors="coerce")
    bad = df["player_id"].isna() | df["team_id"].isna() | (df["player_id"] % 1 != 0) | (df["team_id"] % 1 != 0)
    if bad.any():
        issues.append(Issue("warning", "invalid_id",
                            f"{int(bad.sum())} rows dropped: player_id/team_id missing or not an integer"))
        df = df[~bad]
    df["player_id"] = df["player_id"].astype(int)
    df["team_id"] = df["team_id"].astype(int)

    # Numbers
    is_minutes = df["category"] == "minutes"
    df["total_n"] = [parse_minutes(v) if m else parse_number(v)
                     for v, m in zip(df["total"], is_minutes)]
    df["average_n"] = [parse_minutes(v) if m else parse_number(v)
                       for v, m in zip(df["average"], is_minutes)]
    df["games_n"] = df["games"].map(parse_number)
    invalid_games = df["games_n"].notna() & ((df["games_n"] < 0) | (df["games_n"] % 1 != 0))
    if invalid_games.any():
        issues.append(Issue("warning", "invalid_games",
                            f"{int(invalid_games.sum())} rows have invalid games played; set to NULL"))
        df.loc[invalid_games, "games_n"] = None

    # Percentage rankings (format confirmed on the live page): 'Med' holds the
    # percentage, 'Tot' holds 'made / attempted'. Fall back to a numeric 'Tot'.
    pct = df["category"].map(_KIND) == "percent"
    df["pct_value"] = None
    df.loc[pct, "pct_value"] = df.loc[pct, "average_n"].where(
        df.loc[pct, "average_n"].notna(), df.loc[pct, "total_n"])
    df["pct_value"] = pd.to_numeric(df["pct_value"])
    # Shooting totals ('made / attempted') are only meaningful for percentage rankings.
    pairs = [parse_made_attempts(v) if is_pct else (None, None)
             for v, is_pct in zip(df["total"], pct)]
    df["made_n"] = pd.Series([p[0] for p in pairs], index=df.index, dtype="float64")
    df["att_n"] = pd.Series([p[1] for p in pairs], index=df.index, dtype="float64")
    return df


def _drop_duplicates(df: pd.DataFrame, issues: list) -> pd.DataFrame:
    key = ["category", "player_id", "team_id"]
    before = len(df)
    df = df.drop_duplicates(subset=key + ["total_n", "games_n", "average_n", "pct_value", "made_n", "att_n"])
    exact = before - len(df)
    if exact:
        issues.append(Issue("info", "exact_duplicates", f"{exact} exact duplicate rows removed"))
    conflicts = df.duplicated(subset=key, keep=False)
    if conflicts.any():
        n = int(df[conflicts].drop_duplicates(subset=key).shape[0])
        issues.append(Issue("warning", "conflicting_duplicates",
                            f"{n} (category, player, team) keys have conflicting rows; first kept"))
        df = df.drop_duplicates(subset=key, keep="first")
    return df


def _single_value(df: pd.DataFrame, col: str) -> str:
    values = sorted({v for v in df[col] if v})
    if len(values) != 1:
        raise ETLError(f"Expected exactly one {col} per import, found {values or 'none'}. "
                       "Import one season/phase at a time.")
    return values[0]


def _most_common(series: pd.Series):
    return series.value_counts().idxmax()


def build_dimensions(df: pd.DataFrame, issues: list):
    teams = (df.groupby("team_id")["team_name"].agg(_most_common)
             .rename("name").reset_index().rename(columns={"team_id": "id"}))
    n_conflict = int((df.groupby("team_id")["team_name"].nunique() > 1).sum())
    if n_conflict:
        issues.append(Issue("warning", "team_name_variants",
                            f"{n_conflict} teams appear under several names; most common used"))

    players = (df.groupby("player_id")["player_name"].agg(_most_common)
               .rename("official_name").reset_index().rename(columns={"player_id": "id"}))
    n_conflict = int((df.groupby("player_id")["player_name"].nunique() > 1).sum())
    if n_conflict:
        issues.append(Issue("warning", "player_name_variants",
                            f"{n_conflict} player ids appear under several names; most common used"))
    players["official_name"] = players["official_name"].map(clean_text)
    players["display_name"] = players["official_name"].map(display_name)
    players["search_name"] = players["official_name"].map(search_key) + " " + players["display_name"].map(search_key)
    return teams, players


def build_wide_stats(df: pd.DataFrame, issues: list) -> pd.DataFrame:
    """One row per (player_id, team_id); one column per category value."""
    index = pd.MultiIndex.from_frame(df[["player_id", "team_id"]].drop_duplicates())
    wide = pd.DataFrame(index=index)
    games_by_cat = {}

    present = set(df["category"])
    for cat in CATEGORIES:
        if cat.key not in present:
            issues.append(Issue("warning", "missing_category",
                                f"No rows for category '{cat.key}' ({cat.label_es}); its columns will be NULL"))
    for cat in COUNT_CATEGORIES:
        sub = df[df["category"] == cat.key].set_index(["player_id", "team_id"])
        wide[f"{cat.key}_total"] = sub["total_n"]
        wide[f"{cat.key}_avg"] = sub["average_n"]
        games_by_cat[cat.key] = sub["games_n"]
    for cat in PERCENT_CATEGORIES:
        sub = df[df["category"] == cat.key].set_index(["player_id", "team_id"])
        wide[cat.key] = sub["pct_value"]
        wide[f"{cat.key}_made"] = sub["made_n"]
        wide[f"{cat.key}_att"] = sub["att_n"]

    # Games played: highest value across the count categories; disagreement is reported.
    games = pd.DataFrame(games_by_cat).reindex(wide.index)
    wide["games_played"] = games.max(axis=1)
    disagree = int((games.nunique(axis=1) > 1).sum())
    if disagree:
        issues.append(Issue("warning", "games_mismatch",
                            f"{disagree} players have different games played across categories; max used"))

    # Per-game average: use the source value; derive only when it is missing.
    for cat in COUNT_CATEGORIES:
        total, avg, g = wide[f"{cat.key}_total"], wide[f"{cat.key}_avg"], games[cat.key]
        derivable = avg.isna() & total.notna() & g.notna() & (g > 0)
        if derivable.any():
            wide.loc[derivable, f"{cat.key}_avg"] = (total[derivable] / g[derivable]).round(2)
            issues.append(Issue("info", "derived_average",
                                f"{int(derivable.sum())} '{cat.key}' averages derived as total/games (source value missing)"))
        both = avg.notna() & total.notna() & g.notna() & (g > 0)
        off = both & ((avg - total / g.where(g > 0)).abs() > AVG_TOLERANCE)
        if off.any():
            issues.append(Issue("warning", "average_inconsistent",
                                f"{int(off.sum())} '{cat.key}' rows: source average differs from total/games"))
    return wide.reset_index()


def validate(wide: pd.DataFrame, issues: list) -> pd.DataFrame:
    wide = wide.copy()
    for cat in PERCENT_CATEGORIES:
        bad = wide[cat.key].notna() & ((wide[cat.key] < 0) | (wide[cat.key] > 100))
        if bad.any():
            wide.loc[bad, cat.key] = None
            issues.append(Issue("warning", "percentage_out_of_range",
                                f"{int(bad.sum())} '{cat.key}' values outside 0-100 set to NULL"))
    for cat in PERCENT_CATEGORIES:
        made, att, pct = wide[f"{cat.key}_made"], wide[f"{cat.key}_att"], wide[cat.key]
        impossible = made.notna() & att.notna() & (made > att)
        if impossible.any():
            wide.loc[impossible, [f"{cat.key}_made", f"{cat.key}_att"]] = None
            issues.append(Issue("warning", "made_exceeds_attempts",
                                f"{int(impossible.sum())} '{cat.key}' rows with made > attempts set to NULL"))
        made, att = wide[f"{cat.key}_made"], wide[f"{cat.key}_att"]
        usable = made.notna() & att.notna() & (att > 0) & pct.notna()
        off = usable & ((pct - 100 * made / att.where(att > 0)).abs() > 0.1)
        if off.any():
            issues.append(Issue("warning", "percentage_inconsistent",
                                f"{int(off.sum())} '{cat.key}' rows: published % differs from made/attempts"))
    for cat in COUNT_CATEGORIES:
        if cat.key == "efficiency":   # Valoración can legitimately be negative
            continue
        for col in (f"{cat.key}_total", f"{cat.key}_avg"):
            bad = wide[col].notna() & (wide[col] < 0)
            if bad.any():
                wide.loc[bad, col] = None
                issues.append(Issue("warning", "negative_value",
                                    f"{int(bad.sum())} negative '{col}' values set to NULL"))
    return wide


# ---------------------------------------------------------------- entry point
def transform(raw: pd.DataFrame) -> TransformResult:
    issues: list = []
    df = clean_columns(raw)
    season = _single_value(df.assign(season=df["season"].map(clean_text)), "season")
    phase = _single_value(df.assign(phase=df["phase"].map(clean_text)), "phase")

    df = _parse_rows(df, issues)
    if df.empty:
        raise ETLError("No valid rows left after cleaning.")
    df = _drop_duplicates(df, issues)
    teams, players = build_dimensions(df, issues)
    wide = validate(build_wide_stats(df, issues), issues)
    wide["season"], wide["phase"], wide["source"] = season, phase, SOURCE_NAME

    return TransformResult(season=season, phase=phase, source=SOURCE_NAME,
                           teams=teams, players=players, stats=wide, issues=issues)
