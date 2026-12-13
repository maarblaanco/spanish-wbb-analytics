import pandas as pd
import pytest

from etl.extract import ETLError, read_raw_csvs
from etl.load import load
from etl.run import run
from etl.transform import (clean_column_name, display_name, parse_minutes,
                           parse_number, resolve_category, transform)
from models.entities import Player, PlayerStats, Team
from sqlalchemy import func, select


# ----------------------------------------------------------- data cleaning
def test_clean_column_names_and_feb_aliases():
    assert clean_column_name(" Jugador ") == "player_name"
    assert clean_column_name("Tot") == "total"
    assert clean_column_name("Part") == "games"
    assert clean_column_name("Med") == "average"
    assert clean_column_name("Player ID") == "player_id"


def test_display_name_standardisation():
    assert display_name("DOOGAN, MARGARET CHRISTINE") == "Margaret Christine Doogan"
    assert display_name("  SORIANO   PEREZ,  CLAUDIA ") == "Claudia Soriano Perez"


def test_category_resolves_from_key_or_spanish_label():
    assert resolve_category("points") == "points"
    assert resolve_category("Valoración") == "efficiency"
    assert resolve_category("% Tiros de 3") == "pct_3p"
    assert resolve_category("nonsense") is None


# ----------------------------------------------------- numeric conversion
@pytest.mark.parametrize("raw,expected", [
    ("18,5", 18.5), ("16", 16.0), ("45.2%", 45.2), ("33,3 %", 33.3),
    ("1.234,5", 1234.5), (" 7 ", 7.0), ("0", 0.0),
])
def test_parse_number_valid(raw, expected):
    assert parse_number(raw) == pytest.approx(expected)


@pytest.mark.parametrize("raw", ["", "-", "—", "n/d", "abc", None, "nan"])
def test_parse_number_missing_is_none_not_zero(raw):
    assert parse_number(raw) is None


def test_parse_minutes_accepts_mm_ss():
    assert parse_minutes("25:30") == pytest.approx(25.5)
    assert parse_minutes("25,5") == pytest.approx(25.5)
    assert parse_minutes("") is None


# -------------------------------------------------------------- transform
def test_fixture_pipeline_shape(transformed):
    assert transformed.season == "TEST-FIXTURE"
    assert len(transformed.players) == 6          # ids 9001..9006
    assert len(transformed.teams) == 3
    assert len(transformed.stats) == 7            # transfer player has 2 rows


def test_missing_values_stay_null(transformed):
    s = transformed.stats.set_index(["player_id", "team_id"])
    assert pd.isna(s.loc[(9002, 1002), "pct_3p"])          # empty value in source
    assert pd.isna(s.loc[(9003, 1003), "pct_2p"])          # no row in source
    assert s.loc[(9003, 1003), "pct_2p"] != 0
    assert pd.isna(s.loc[(9001, 1001), "steals_avg"])      # category file not provided


def test_totals_and_averages_are_separate_columns(transformed):
    r = transformed.stats.set_index(["player_id", "team_id"]).loc[(9001, 1001)]
    assert r["points_total"] == 200 and r["points_avg"] == 20.0
    assert r["games_played"] == 10


def test_join_uses_ids_not_names(transformed):
    """Two different players share the name SMITH, SAM and must stay separate."""
    stats = transformed.stats
    smiths = stats[stats["player_id"].isin([9004, 9005])].set_index("player_id")
    assert smiths.loc[9004, "points_total"] == 80
    assert smiths.loc[9005, "points_total"] == 120
    assert smiths.loc[9004, "assists_total"] == 16 and smiths.loc[9005, "assists_total"] == 40


def test_same_id_with_different_name_spelling_is_one_player():
    raw = pd.DataFrame({
        "season": ["S"] * 2, "category": ["points", "assists"],
        "player_id": ["1", "1"], "player_name": ["GARCIA, ANA", "GARCÍA, ANA"],
        "team_id": ["5", "5"], "team_name": ["T", "T"],
        "total": ["10", "4"], "games": ["2", "2"], "average": ["5", "2"]})
    res = transform(raw)
    assert len(res.players) == 1 and len(res.stats) == 1
    assert any(i.code == "player_name_variants" for i in res.issues)


def test_derived_average_only_when_source_missing():
    raw = pd.DataFrame({
        "season": ["S"], "category": ["points"], "player_id": ["1"], "player_name": ["A, B"],
        "team_id": ["5"], "team_name": ["T"], "total": ["30"], "games": ["4"], "average": [""]})
    res = transform(raw)
    assert res.stats.iloc[0]["points_avg"] == 7.5
    assert any(i.code == "derived_average" for i in res.issues)


def test_inconsistent_source_average_is_flagged_not_changed():
    raw = pd.DataFrame({
        "season": ["S"], "category": ["points"], "player_id": ["1"], "player_name": ["A, B"],
        "team_id": ["5"], "team_name": ["T"], "total": ["30"], "games": ["4"], "average": ["9,9"]})
    res = transform(raw)
    assert res.stats.iloc[0]["points_avg"] == 9.9
    assert any(i.code == "average_inconsistent" for i in res.issues)


def test_percentage_out_of_range_becomes_null():
    raw = pd.DataFrame({
        "season": ["S"], "category": ["pct_3p"], "player_id": ["1"], "player_name": ["A, B"],
        "team_id": ["5"], "team_name": ["T"], "total": [""], "games": ["4"], "average": ["140"]})
    res = transform(raw)
    assert pd.isna(res.stats.iloc[0]["pct_3p"])


def test_duplicates_removed_and_conflicts_reported():
    base = {"season": "S", "category": "points", "player_id": "1", "player_name": "A, B",
            "team_id": "5", "team_name": "T", "total": "30", "games": "4", "average": "7,5"}
    exact = transform(pd.DataFrame([base, base]))
    assert len(exact.stats) == 1 and any(i.code == "exact_duplicates" for i in exact.issues)
    conflict = transform(pd.DataFrame([base, {**base, "total": "99"}]))
    assert len(conflict.stats) == 1
    assert any(i.code == "conflicting_duplicates" for i in conflict.issues)


def test_invalid_ids_dropped():
    raw = pd.DataFrame({
        "season": ["S", "S"], "category": ["points"] * 2, "player_id": ["1", "x"],
        "player_name": ["A, B", "C, D"], "team_id": ["5", "5"], "team_name": ["T"] * 2,
        "total": ["3", "3"], "games": ["1", "1"], "average": ["3", "3"]})
    res = transform(raw)
    assert len(res.players) == 1 and any(i.code == "invalid_id" for i in res.issues)


def test_missing_required_column_and_mixed_seasons_raise():
    with pytest.raises(ETLError):
        transform(pd.DataFrame({"season": ["S"]}))
    raw = pd.DataFrame({
        "season": ["A", "B"], "category": ["points"] * 2, "player_id": ["1", "2"],
        "player_name": ["A, B", "C, D"], "team_id": ["5", "5"], "team_name": ["T"] * 2,
        "total": ["3", "3"], "games": ["1", "1"], "average": ["3", "3"]})
    with pytest.raises(ETLError):
        transform(raw)


def test_extract_errors_on_empty_directory(tmp_path):
    with pytest.raises(ETLError):
        read_raw_csvs(tmp_path)


def test_extract_infers_category_from_filename(tmp_path):
    (tmp_path / "points.csv").write_text(
        "season,player_id,player_name,team_id,team_name,total,games,average\n"
        "S,1,\"A, B\",5,T,30,4,\"7,5\"\n", encoding="utf-8")
    assert read_raw_csvs(tmp_path)["category"].tolist() == ["points"]


# ------------------------------------------------------------------- load
def test_load_stores_nulls_and_keeps_ids(session):
    ps = session.execute(select(PlayerStats).filter_by(player_id=9002)).scalar_one()
    assert ps.pct_3p is None and ps.pct_2p == 48.5
    assert session.get(Player, 9004).display_name == session.get(Player, 9005).display_name == "Sam Smith"
    assert session.get(Team, 1002).name == "TEAM BETA"
    assert ps.season == "TEST-FIXTURE" and "FEB" in ps.source


def test_load_is_idempotent(session, transformed):
    before = session.scalar(select(func.count()).select_from(PlayerStats))
    counts = load(transformed, session)
    after = session.scalar(select(func.count()).select_from(PlayerStats))
    assert before == after == 7
    assert counts["stats_new"] == 0 and counts["stats_updated"] == 7
    assert session.scalar(select(func.count()).select_from(Player)) == 6


def test_run_cli_function_dry_run_and_season_check(raw_dir, db_url):
    lines = []
    run(raw_dir, db_url, dry_run=True, out=lines.append)
    assert any("Season: TEST-FIXTURE" in l for l in lines)
    with pytest.raises(ETLError):
        run(raw_dir, db_url, expect_season="2025/2026", dry_run=True, out=lambda *_: None)


# ------------------------------------------- made / attempted (shooting totals)
from etl.transform import parse_made_attempts  # noqa: E402


@pytest.mark.parametrize("raw,expected", [("12 / 24", (12, 24)), ("5/11", (5, 11)),
                                          ("", (None, None)), ("50", (None, None)), (None, (None, None))])
def test_parse_made_attempts(raw, expected):
    assert parse_made_attempts(raw) == expected


def test_made_and_attempts_stored_and_null_when_absent(transformed):
    s = transformed.stats.set_index(["player_id", "team_id"])
    assert s.loc[(9001, 1001), "pct_3p_made"] == 8 and s.loc[(9001, 1001), "pct_3p_att"] == 20
    assert pd.isna(s.loc[(9002, 1002), "pct_3p_att"])          # empty in source -> NULL
    assert s["pct_2p_att"].isna().all()                         # never provided -> NULL, not 0


def _pct_row(total, avg):
    return pd.DataFrame({"season": ["S"], "category": ["pct_3p"], "player_id": ["1"], "player_name": ["A, B"],
                         "team_id": ["5"], "team_name": ["T"], "total": [total], "games": ["4"], "average": [avg]})


def test_feb_percentage_row_format():
    r = transform(_pct_row("17 / 35", "48,57")).stats.iloc[0]
    assert (r["pct_3p_made"], r["pct_3p_att"], r["pct_3p"]) == (17, 35, 48.57)


def test_made_greater_than_attempts_and_inconsistent_percentage_reported():
    bad = transform(_pct_row("30 / 20", "50"))
    assert pd.isna(bad.stats.iloc[0]["pct_3p_made"]) and any(i.code == "made_exceeds_attempts" for i in bad.issues)
    off = transform(_pct_row("10 / 20", "80"))
    assert off.stats.iloc[0]["pct_3p"] == 80 and any(i.code == "percentage_inconsistent" for i in off.issues)


def test_loaded_attempts_in_database(session):
    from models.entities import PlayerStats
    ps = session.execute(select(PlayerStats).filter_by(player_id=9001)).scalar_one()
    assert ps.pct_3p_made == 8 and ps.pct_3p_att == 20 and ps.pct_2p_att is None
