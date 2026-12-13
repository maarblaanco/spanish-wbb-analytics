"""Parsing-only tests on a hand-written HTML fixture.

These do NOT prove the scraper works on the live FEB site.
"""
from pathlib import Path

import pytest

pytest.importorskip("bs4")
pytest.importorskip("requests")

from bs4 import BeautifulSoup  # noqa: E402

from scraper.feb_scraper import (find_pager_links, find_select_option,  # noqa: E402
                                 parse_form_state, parse_page_info, parse_ranking_table)

HTML = (Path(__file__).parent / "fixtures" / "ranking_page.html").read_text(encoding="utf-8")


def test_parse_ranking_table_extracts_ids_and_raw_text():
    rows = parse_ranking_table(HTML)
    assert rows[0] == {"player_id": "9001", "player_name": "ALPHA, ANNA", "team_id": "1001",
                       "team_name": "TEAM ALPHA", "total": "200", "games": "10", "average": "20"}
    assert rows[1]["average"] == "13,17"      # raw text kept; the ETL parses it


def test_form_state_select_and_pager_helpers():
    soup = BeautifulSoup(HTML, "html.parser")
    state = parse_form_state(soup)
    assert state["__VIEWSTATE"] == "abc123" and state["ctl00$season"] == "2"
    assert find_select_option(soup, "Rebotes Totales") == ("ctl00$category", "r")
    assert find_pager_links(soup) == {"2": ("ctl00$pager", "Page$2")}
    assert parse_page_info(HTML) == (1, 2)
    with pytest.raises(LookupError):
        find_select_option(soup, "Does not exist")


def test_percentage_row_keeps_made_over_attempted_as_raw_text():
    html = ('<table><tr><td><a href="/Jugador.aspx?i=1008381&c=1406582">CANELLA RODRIGUEZ, MARTA</a></td>'
            '<td><a href="/Equipo.aspx?i=1008381">MEINS AVENIDA</a></td><td>12 / 24</td><td>10</td><td>50</td></tr></table>')
    row = parse_ranking_table(html)[0]
    assert (row["total"], row["games"], row["average"]) == ("12 / 24", "10", "50")
    assert (row["player_id"], row["team_id"]) == ("1406582", "1008381")


# ---------------------------------------------- robustness added after the first live run
from datetime import date  # noqa: E402

from scraper.feb_scraper import date_in_season, parse_heading, selected_option_text  # noqa: E402


def test_page_info_found_even_when_html_uses_entities():
    assert parse_page_info("<span>163 Items &#9658; P&aacute;g. 1 de 6 </span>") == (1, 6)
    assert parse_page_info("<span>Pág. 3 de 6</span>") == (3, 6)
    assert parse_page_info("<p>nothing</p>") is None


def test_pager_links_with_any_argument_and_onclick():
    html = ("<a href=\"javascript:__doPostBack('ctl00$p$lnk2','')\">2</a>"
            "<span onclick=\"__doPostBack('ctl00$p$next','')\">›</span>"
            "<a href=\"javascript:__doPostBack('ctl00$other','x')\">Details</a>")
    links = find_pager_links(BeautifulSoup(html, "html.parser"))
    assert links == {"2": ("ctl00$p$lnk2", ""), "›": ("ctl00$p$next", "")}


def test_selected_option_text_detects_when_a_selection_did_not_apply():
    soup = BeautifulSoup(HTML, "html.parser")
    assert selected_option_text(soup, "2025/2026") == "2025/2026"
    assert selected_option_text(soup, "2026/2027") == "2025/2026"     # page still shows 2025/2026 selected
    assert selected_option_text(soup, "Nonexistent") is None


def test_heading_date_must_belong_to_requested_season():
    label, d = parse_heading("<h1>Rankings Acumulados de la Fase. Puntos hasta la Jornada 12(13/12/2026)</h1>")
    assert label == "Jornada 12(13/12/2026)" and d == date(2026, 12, 13)
    assert date_in_season(date(2026, 4, 26), "2025/2026")
    assert not date_in_season(date(2026, 12, 13), "2025/2026")       # that is 2026/2027 data
    assert parse_heading("<p>no heading</p>") is None
