import pytest

from app import create_app


@pytest.mark.parametrize("path", ["/", "/players", "/players?q=smith", "/players?view=totals&sort=pts_total",
                                  "/scouting", "/scouting?go=1&min_ppg=12&team=1001", "/compare",
                                  "/shortlist", "/plotly.js"])
def test_pages_load(client, path):
    assert client.get(path).status_code == 200


def test_empty_database_shows_notice_not_fake_data(db_url):
    c = create_app(db_url).test_client()
    for path in ["/", "/players", "/scouting?go=1", "/compare", "/shortlist"]:
        r = c.get(path)
        assert r.status_code == 200 and b"No data loaded" in r.data


def test_player_table_search_and_sort(client):
    html = client.get("/players?q=alpha").data.decode()
    assert "Anna Alpha" in html and "Bea Beta" not in html
    first = client.get("/players?sort=ppg&dir=desc").data.decode()
    assert first.index("Anna Alpha") < first.index("Bea Beta")


def test_null_shown_as_dash_not_zero(client):
    html = client.get("/players?q=gina").data.decode()
    assert "Gina Gamma" in html and "–" in html


def test_scouting_route_filters(client):
    html = client.get("/scouting?go=1&min_ppg=12").data.decode()
    assert "Anna Alpha" in html and "Bea Beta" not in html


def test_compare_route(client):
    html = client.get("/compare?a=1&b=2").data.decode()
    assert "Anna Alpha" in html and "Points per game" in html and "plot-volume" in html
    assert "different players" in client.get("/compare?a=1&b=1").data.decode()


def test_shortlist_flow_and_persistence_across_app_restart(client, db_url):
    r = client.post("/shortlist/add", data={"player_id": "9001", "next": "/players"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/players")
    assert "Anna Alpha" in client.get("/shortlist").data.decode()
    restarted = create_app(db_url).test_client()                 # new app + new engine
    assert "Anna Alpha" in restarted.get("/shortlist").data.decode()
    restarted.post("/shortlist/remove", data={"player_id": "9001"})
    assert "Anna Alpha" not in restarted.get("/shortlist").data.decode()


def test_open_redirect_is_blocked(client):
    r = client.post("/shortlist/add", data={"player_id": "9001", "next": "https://evil.example"})
    assert r.headers["Location"].endswith("/shortlist")


def test_unknown_player_add_is_handled(client):
    assert client.post("/shortlist/add", data={"player_id": "1"}).status_code == 302


def test_totals_view_shows_made_over_attempted(client):
    html = client.get("/players?q=alpha&view=totals").data.decode()
    assert "8/20" in html


def test_scouting_attempts_filter_route(client):
    html = client.get("/scouting?go=1&min_att_3p=18").data.decode()
    assert "Anna Alpha" in html and "Bea Beta" not in html
