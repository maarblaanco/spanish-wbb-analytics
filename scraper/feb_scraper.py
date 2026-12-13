"""FEB rankings scraper.

Run by hand against the live site for season 2025/2026 (17 categories, 163 players); it is
NOT covered by automated tests against the live site. The tests only check the HTML-parsing
functions on a hand-written fixture. If feb.es changes its pages this may break.

The pages at https://www.feb.es/lfendesa/rankings.aspx are ASP.NET WebForms pages: choosing a
season, category or page number is a form POST carrying ``__VIEWSTATE`` etc. This module
follows that mechanism generically (it locates the drop-downs by their option text instead of
hard-coding control names) and verifies that each selection took effect and that the page's
dates belong to the requested season.

Output: one CSV per category in the exact format ``etl.extract`` expects:
    season,phase,category,jornada,player_id,player_name,team_id,team_name,total,games,average
Raw cell text is stored unchanged; cleaning happens in the ETL.

Usage (requires requirements-scraper.txt):
    python -m scraper.feb_scraper --season 2025/2026 --out data/raw/2025_2026
Please be polite: the default delay between requests is 1.5 s.
"""
import argparse
import csv
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from models.categories import CATEGORIES

RANKINGS_URL = "https://www.feb.es/lfendesa/rankings.aspx"
USER_AGENT = "spanish-wbb-analytics (student portfolio project; contact via GitHub)"
CSV_FIELDS = ["season", "phase", "category", "jornada", "player_id", "player_name",
              "team_id", "team_name", "total", "games", "average"]
POSTBACK_RE = re.compile(r"""__doPostBack\(\s*['"]([^'"]*)['"]\s*,\s*['"]([^'"]*)['"]\s*\)""")
HEADING_RE = re.compile(r"hasta la\s+(Jornada\s+\d+)\s*\((\d{2})/(\d{2})/(\d{4})\)")


# ------------------------------------------------------------------ parsing
def _query_id(href: str, key: str):
    values = parse_qs(urlparse(href).query).get(key)
    return values[0] if values else None


def parse_ranking_table(html: str) -> list[dict]:
    """Extract rows (player id/name, team id/name, Tot, Part, Med) from a rankings page."""
    soup = BeautifulSoup(html, "html.parser")
    rows = []
    for tr in soup.find_all("tr"):
        player_a = tr.find("a", href=re.compile(r"Jugador\.aspx", re.I))
        team_a = tr.find("a", href=re.compile(r"Equipo\.aspx", re.I))
        if not player_a or not team_a:
            continue
        cells = [td.get_text(strip=True) for td in tr.find_all("td")]
        if len(cells) < 5:
            continue
        rows.append({
            "player_id": _query_id(player_a["href"], "c"),
            "player_name": player_a.get_text(strip=True),
            "team_id": _query_id(team_a["href"], "i"),
            "team_name": team_a.get_text(strip=True),
            "total": cells[2], "games": cells[3], "average": cells[4],
        })
    return rows


def parse_form_state(soup: BeautifulSoup) -> dict:
    """All current form fields (hidden inputs, selected options...) to resubmit."""
    fields = {}
    form = soup.find("form") or soup
    for inp in form.find_all("input"):
        name, kind = inp.get("name"), (inp.get("type") or "text").lower()
        if not name or kind in ("submit", "button", "image", "file"):
            continue
        if kind in ("checkbox", "radio") and not inp.has_attr("checked"):
            continue
        fields[name] = inp.get("value", "")
    for sel in form.find_all("select"):
        chosen = sel.find("option", selected=True) or sel.find("option")
        if sel.get("name") and chosen is not None:
            fields[sel["name"]] = chosen.get("value", chosen.get_text(strip=True))
    return fields


def find_select_option(soup: BeautifulSoup, option_text: str):
    """Return (select_name, option_value) for the drop-down containing ``option_text``."""
    wanted = option_text.strip().lower()
    for sel in soup.find_all("select"):
        for opt in sel.find_all("option"):
            if opt.get_text(strip=True).lower().startswith(wanted):
                return sel.get("name"), opt.get("value", opt.get_text(strip=True))
    raise LookupError(f"No drop-down option starting with '{option_text}'")


def find_pager_links(soup: BeautifulSoup) -> dict:
    """Map visible pager label ('2', '›'...) -> (event_target, event_argument).

    Looks at href *and* onclick of links/buttons, and accepts any postback argument
    (the real argument format on feb.es has not been verified)."""
    links = {}
    for el in soup.find_all(["a", "input", "span", "button"]):
        code = f"{el.get('href') or ''} {el.get('onclick') or ''}"
        m = POSTBACK_RE.search(code)
        if not m:
            continue
        label = el.get_text(strip=True) or el.get("value", "")
        if re.fullmatch(r"\d+|[›»‹«]", label):
            links.setdefault(label, m.groups())
    return links


def _page_text(html: str) -> str:
    """Visible text with HTML entities decoded ('P&aacute;g.' -> 'Pág.')."""
    return BeautifulSoup(html, "html.parser").get_text(" ", strip=True)


def parse_page_info(html: str):
    """'Pág. 1 de 6' -> (1, 6), or None."""
    m = re.search(r"P[aá]g\.?\s*(\d+)\s*de\s*(\d+)", _page_text(html))
    return (int(m.group(1)), int(m.group(2))) if m else None


def selected_option_text(soup: BeautifulSoup, option_text: str):
    """Text currently selected in the drop-down that offers ``option_text`` (None if no such drop-down)."""
    wanted = option_text.strip().lower()
    for sel in soup.find_all("select"):
        options = sel.find_all("option")
        if any(o.get_text(strip=True).lower().startswith(wanted) for o in options):
            chosen = sel.find("option", selected=True) or (options[0] if options else None)
            return chosen.get_text(strip=True) if chosen is not None else None
    return None


def parse_heading(html: str):
    """'... hasta la Jornada 12(13/12/2026)' -> ('Jornada 12(13/12/2026)', date(2026, 12, 13)), or None."""
    m = HEADING_RE.search(_page_text(html))
    if not m:
        return None
    day, month, year = int(m.group(2)), int(m.group(3)), int(m.group(4))
    return f"{m.group(1)}({m.group(2)}/{m.group(3)}/{m.group(4)})", date(year, month, day)


def date_in_season(d: date, season: str) -> bool:
    """A 2025/2026 season runs roughly Aug 2025 - Jul 2026."""
    start = int(season[:4])
    return date(start, 8, 1) <= d <= date(start + 1, 7, 31)


# ------------------------------------------------------------------ crawling
class FebRankingsScraper:
    def __init__(self, delay: float = 1.5, session: requests.Session | None = None):
        self.delay = delay
        self.http = session or requests.Session()
        self.http.headers["User-Agent"] = USER_AGENT
        self.html = ""

    def _soup(self):
        return BeautifulSoup(self.html, "html.parser")

    def open(self):
        r = self.http.get(RANKINGS_URL, timeout=30)
        r.raise_for_status()
        self.html = r.text

    def postback(self, target: str, argument: str = "", overrides: dict | None = None):
        data = parse_form_state(self._soup())
        data.update(overrides or {})
        data.update({"__EVENTTARGET": target, "__EVENTARGUMENT": argument})
        time.sleep(self.delay)
        r = self.http.post(RANKINGS_URL, data=data, timeout=30)
        r.raise_for_status()
        self.html = r.text

    def choose(self, option_text: str):
        """Pick an entry of a drop-down (season, phase, jornada, category) and verify it took effect."""
        name, value = find_select_option(self._soup(), option_text)
        self.postback(name, "", {name: value})
        now = selected_option_text(self._soup(), option_text)
        if now is None or not now.lower().startswith(option_text.strip().lower()):
            raise RuntimeError(f"Selecting '{option_text}' did not take effect (the page shows '{now}').")

    def scrape_current_category(self, debug_dir: Path | None = None, key: str = "page") -> list[dict]:
        rows = parse_ranking_table(self.html)
        info = parse_page_info(self.html)
        if info is None:
            self._dump(debug_dir, f"debug_{key}_no_page_info.html")
            print(f"  warning: no 'Pág. x de y' found for {key}; only the first page was read")
            return rows
        page, total_pages = info
        while page < total_pages:
            links = find_pager_links(self._soup())
            step = links.get(str(page + 1)) or links.get("›")
            if step is None:
                self._dump(debug_dir, f"debug_{key}_no_pager.html")
                raise RuntimeError(f"Page {page} of {total_pages}: could not find the link to the next page. "
                                   f"Pager links seen: {sorted(links)}. A debug HTML file was saved.")
            self.postback(*step)
            rows += parse_ranking_table(self.html)
            new = parse_page_info(self.html)
            if new is None or new[0] <= page:
                self._dump(debug_dir, f"debug_{key}_stuck.html")
                raise RuntimeError(f"Pagination did not advance past page {page} ({key}). A debug HTML file was saved.")
            page = new[0]
        return rows

    def _dump(self, directory, filename):
        """Save the current page so a human can see what the scraper saw."""
        if directory is not None:
            Path(directory).mkdir(parents=True, exist_ok=True)
            (Path(directory) / filename).write_text(self.html, encoding="utf-8")

    def scrape_season(self, season: str, phase: str, jornada: str, out_dir: Path):
        out_dir.mkdir(parents=True, exist_ok=True)
        self.open()
        self.choose(season)
        self.choose(phase)
        phase_label = selected_option_text(self._soup(), phase) or phase   # real name shown by the page
        self.choose(jornada)
        for cat in CATEGORIES:
            self.choose(cat.label_es)
            heading = parse_heading(self.html)
            if heading is None:
                print(f"  warning: could not read the page heading for {cat.key}; season not double-checked")
                label = jornada
            else:
                label, last_date = heading
                if not date_in_season(last_date, season):
                    raise RuntimeError(f"The page shows data up to {label}, which is outside season {season}. "
                                       "The season selection did not work; nothing was trusted.")
            rows = self.scrape_current_category(out_dir, cat.key)
            path = out_dir / f"{cat.key}.csv"
            with open(path, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, CSV_FIELDS)
                w.writeheader()
                for r in rows:
                    w.writerow({"season": season, "phase": phase_label, "category": cat.key,
                                "jornada": label, **r})
            print(f"{cat.key}: {len(rows)} rows ({label}) -> {path}")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--season", default="2025/2026")
    p.add_argument("--phase", default="Liga Regular", help="start of the phase name, e.g. 'Liga Regular'")
    p.add_argument("--jornada", default="Ranking Acumulado")
    p.add_argument("--out", default="data/raw/2025_2026")
    p.add_argument("--delay", type=float, default=1.5)
    a = p.parse_args()
    FebRankingsScraper(a.delay).scrape_season(a.season, a.phase, a.jornada, Path(a.out))


if __name__ == "__main__":
    main()
