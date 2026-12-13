import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select

from app.services import comparison, shortlist, stats
from app.services.dashboard import build_dashboard
from app.services.players import list_teams, query_stats
from app.services.scouting import parse_filters, scout
from models.db import make_engine, make_session_factory
from models.entities import PlayerStats


def ids(rows):
    return sorted(r["player_id"] for r in rows)


# ------------------------------------------------------------ statistics
def test_league_per_game_skips_nulls():
    df = pd.DataFrame({"pts_total": [100, 50, None, 30], "games": [10, 5, 4, None]})
    assert stats.league_per_game(df, "pts_total") == pytest.approx(10.0)   # 150 / 15
    assert stats.league_per_game(pd.DataFrame({"pts_total": [None], "games": [None]}), "pts_total") is None


def test_top_n_respects_min_games_and_ignores_nulls():
    df = pd.DataFrame({"name": list("ABCD"), "ppg": [20, 25, None, 15], "games": [10, 2, 10, 10]})
    top = stats.top_n(df, "ppg", n=2, min_games=5)
    assert top["name"].tolist() == ["A", "D"]


def test_add_rank_ties_share_rank():
    df = pd.DataFrame({"ppg": [20, 20, 10], "games": [5, 5, 5]})
    assert stats.add_rank(df, "ppg").tolist() == [1, 1, 3]


def test_dashboard_numbers(session):
    d = build_dashboard(session, min_games=5)
    assert d["n_players"] == 6 and d["n_teams"] == 3
    assert d["league_avg"]["ppg"] == pytest.approx(650 / 51)   # sum(points) / sum(games), all 7 lines
    assert d["top"]["ppg"][0]["player_id"] == 9001
    assert len(d["top"]["ppg"]) <= 10


def test_dashboard_empty_db_returns_none(empty_session):
    assert build_dashboard(empty_session) is None


# ---------------------------------------------------------- player database
def test_search_is_accent_and_case_insensitive(session):
    assert ids(query_stats(session, text="alpha")) == [9001]
    assert ids(query_stats(session, text="SMITH")) == [9004, 9005]
    assert query_stats(session, text="nobody") == []


def test_sorting_and_null_ordering(session):
    rows = query_stats(session, sort="pct_3p", descending=True)
    assert rows[0]["player_id"] == 9001
    assert [r["pct_3p"] for r in rows[-2:]] == [None, None]    # NULLs last, not treated as 0
    asc = query_stats(session, sort="ppg", descending=False)
    assert asc[0]["ppg"] <= asc[-1]["ppg"]


def test_unknown_sort_or_filter_rejected(session):
    with pytest.raises(ValueError):
        query_stats(session, sort="drop table")
    with pytest.raises(ValueError):
        query_stats(session, minimums={"min_nonsense": 1})


def test_list_teams(session):
    assert [t["name"] for t in list_teams(session)] == ["TEAM ALPHA", "TEAM BETA", "TEAM GAMMA"]


# ------------------------------------------------------------- scouting
def test_parse_filters_ignores_blank_and_invalid():
    assert parse_filters({"min_ppg": "10,5", "min_rpg": "", "min_apg": "abc", "other": "1"}) == {"min_ppg": 10.5}


def test_filter_points(session):
    assert ids(scout(session, {"min_ppg": "12"})) == [9001, 9005]


def test_filter_rebounds_assists(session):
    assert ids(scout(session, {"min_rpg": "10"})) == [9002]
    assert ids(scout(session, {"min_apg": "5"})) == [9003, 9005]


def test_filter_excludes_null_values(session):
    # 9002 has NULL 3P%, 9003 has no percentages: neither may match, even with threshold 0
    assert ids(scout(session, {"min_pct_3p": "0"})) == [9001, 9004, 9005, 9006, 9006]   # 9006: two team lines
    assert ids(scout(session, {"min_pct_3p": "35"})) == [9001]


def test_filter_team_and_combination(session):
    assert ids(scout(session, {"team": "1002"})) == [9002, 9005]
    assert ids(scout(session, {"team": "1001", "min_ppg": "10"})) == [9001, 9004, 9006]
    assert ids(scout(session, {"team": "1001", "min_ppg": "10", "min_pct_3p": "30"})) == [9001, 9004]
    assert scout(session, {"min_ppg": "50"}) == []


def test_transferred_player_has_one_line_per_team(session):
    lines = [r for r in query_stats(session) if r["player_id"] == 9006]
    assert sorted(r["team_id"] for r in lines) == [1001, 1003]


# ---------------------------------------------------------- comparison
def _stats_id(session, player_id, team_id):
    return session.scalar(select(PlayerStats.id).filter_by(player_id=player_id, team_id=team_id))


def test_comparison_values_and_differences(session):
    c = comparison.compare(session, _stats_id(session, 9001, 1001), _stats_id(session, 9002, 1002))
    rows = {r["key"]: r for r in c["rows"]}
    assert rows["ppg"]["a"] == 20 and rows["ppg"]["b"] == 10 and rows["ppg"]["diff"] == 10
    assert rows["rpg"]["diff"] == -7
    assert rows["pct_3p"]["b"] is None and rows["pct_3p"]["diff"] is None    # unknown, not zero
    assert any("no published value for: 3-point %" in w for w in c["warnings"])
    assert c["season"] == "TEST-FIXTURE"


def test_comparison_warns_on_small_sample(session):
    c = comparison.compare(session, _stats_id(session, 9001, 1001), _stats_id(session, 9006, 1001))
    assert any("small sample" in w for w in c["warnings"])


def test_comparison_rejects_same_player_unknown_and_other_season(session):
    a = _stats_id(session, 9001, 1001)
    with pytest.raises(ValueError):
        comparison.compare(session, a, a)
    with pytest.raises(ValueError):
        comparison.compare(session, a, 99999)
    other = session.get(PlayerStats, _stats_id(session, 9002, 1002))
    other.season = "OTHER-SEASON"
    session.commit()
    with pytest.raises(ValueError, match="different seasons"):
        comparison.compare(session, a, other.id)


# ----------------------------------------------------------- shortlist
def test_shortlist_add_remove_list(session):
    assert shortlist.add(session, 9001, "check defence") is True
    assert shortlist.add(session, 9001) is False                 # no duplicates
    shortlist.add(session, 9006)
    assert shortlist.ids(session) == {9001, 9006}
    rows = shortlist.list_entries(session)
    assert len(rows) == 3                                        # 9006 has two team lines
    assert next(r for r in rows if r["player_id"] == 9001)["note"] == "check defence"
    assert shortlist.remove(session, 9001) is True
    assert shortlist.remove(session, 9001) is False
    assert shortlist.ids(session) == {9006}


def test_shortlist_rejects_unknown_player(session):
    with pytest.raises(ValueError):
        shortlist.add(session, 424242)


def test_shortlist_note_update(session):
    shortlist.add(session, 9002)
    assert shortlist.update_note(session, 9002, "  watch 3P  ")
    assert shortlist.list_entries(session)[0]["note"] == "watch 3P"


def test_shortlist_persists_across_connections_and_reimport(db_url, session, transformed):
    from etl.load import load
    shortlist.add(session, 9003)
    # a brand-new engine/session on the same SQLite file = "application restart"
    with make_session_factory(make_engine(db_url))() as fresh:
        assert shortlist.ids(fresh) == {9003}
    load(transformed, session)                                   # re-running the ETL keeps the shortlist
    assert shortlist.ids(session) == {9003}
    assert session.scalar(select(func.count()).select_from(PlayerStats)) == 7


# ------------------------------------------------------- attempts (made / attempted)
def test_filter_by_minimum_attempts(session):
    assert ids(scout(session, {"min_att_3p": "18"})) == [9001, 9005, 9006]    # 9004 (15) and 9006@1001 (4) excluded
    assert ids(scout(session, {"min_att_3p": "18", "min_pct_3p": "35"})) == [9001]
    assert scout(session, {"min_att_2p": "1"}) == []                          # no 2P attempts in source -> unknown


def test_comparison_includes_attempts_and_warns_on_few(session):
    c = comparison.compare(session, _stats_id(session, 9001, 1001), _stats_id(session, 9006, 1001))
    rows = {r["key"]: r for r in c["rows"]}
    assert rows["a3"]["a"] == 20 and rows["a3"]["b"] == 4 and rows["a3"]["diff"] == 16
    assert any("only 4 attempts" in w for w in c["warnings"])
