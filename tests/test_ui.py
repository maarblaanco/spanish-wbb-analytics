import pytest

from app.services.profile import build_profile
from app.ui import bar_width, column_max, initials, team_hue


def test_initials_use_first_name_and_first_surname():
    assert initials("CANELLA RODRIGUEZ, MARTA") == "MC"
    assert initials("RAKOVIC , KRISTINA") == "KR"
    assert initials("SANTIBAÑEZ HERRERO, INES") == "IS"
    assert initials("Madonna") == "MM"
    assert initials("") == "?"


def test_team_hue_is_stable_and_in_range():
    assert team_hue(1008381) == team_hue(1008381)
    assert all(0 <= team_hue(i) < 360 for i in range(1008000, 1009000, 37))
    assert team_hue(1008381) != team_hue(1008382)


def test_bar_width_handles_null_and_zero_max():
    assert bar_width(None, 10) == 0 and bar_width(5, 0) == 0
    assert bar_width(5, 10) == 50 and bar_width(20, 10) == 100


def test_column_max_ignores_nulls():
    rows = [{"ppg": 10, "mpg": None, "rpg": None, "apg": 2}, {"ppg": 14, "mpg": None, "rpg": None, "apg": None}]
    assert column_max(rows) == {"mpg": 0, "ppg": 14, "rpg": 0, "apg": 2}


def test_profile_ranks(session):
    p = build_profile(session, 9001, min_games=5)
    line = p["lines"][0]
    assert line["ranks"]["ppg"] == {"rank": 1, "of": 6}   # 7 lines, one has only 4 games
    assert line["ranks"]["spg"] is None                      # steals not provided: no rank
    # the transferred player has one line per team: 4 games (not ranked) and 5 games (ranked)
    mover = build_profile(session, 9006, min_games=5)
    assert len(mover["lines"]) == 2
    assert {l["team_id"]: l["ranks"]["ppg"] is None for l in mover["lines"]} == {1001: True, 1003: False}
    assert build_profile(session, 424242) is None


def test_profile_page_and_404(client):
    html = client.get("/player/9001").data.decode()
    assert "Anna Alpha" in html and "#1 of 6" in html and "8 made of 20 attempts" in html
    assert client.get("/player/424242").status_code == 404


def test_profile_missing_attempts_text(client):
    assert "Attempts not available" in client.get("/player/9003").data.decode()


def test_dashboard_shows_leaders_and_links(client):
    html = client.get("/").data.decode()
    assert "Anna Alpha" in html and "/player/9001" in html and "plot-three" in html


def test_avatar_initials_rendered_in_table(client):
    assert "<b>AA</b>" in client.get("/players").data.decode()   # ALPHA, ANNA -> first name + surname initial


def test_optional_photo_url_setting(client, monkeypatch):
    assert "<img" not in client.get("/players").data.decode().split("<tbody>")[1]    # default: initials only
    monkeypatch.setattr("app.routes.PLAYER_PHOTO_URL", "https://photos.example/{player_id}.jpg")
    html = client.get("/players").data.decode()
    assert "https://photos.example/9001.jpg" in html and "<b>AA</b>" in html        # initials stay as fallback
