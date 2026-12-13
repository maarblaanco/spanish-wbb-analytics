"""HTTP routes. Business logic lives in app/services."""
from flask import (Blueprint, abort, Response, current_app, flash, g, redirect,
                   render_template, request, url_for)
from plotly.offline import get_plotlyjs

from app import charts, ui
from app.services import comparison, shortlist
from app.services.dashboard import CATEGORIES, build_dashboard
from app.services.players import (SORT_COLUMNS, latest_season, list_teams,
                                  query_stats)
from app.services.profile import build_profile
from app.services.scouting import scout
from config import DEFAULT_MIN_GAMES, PLAYER_PHOTO_URL
from etl.transform import parse_number

bp = Blueprint("main", __name__)


def db():
    if "db" not in g:
        g.db = current_app.config["SESSION_FACTORY"]()
    return g.db


def register_helpers(app):
    @app.teardown_appcontext
    def close_db(_exc):
        session = g.pop("db", None)
        if session is not None:
            session.close()

    @app.template_filter("num")
    def num(value, decimals=1):
        """NULL is shown as an en dash, never as 0."""
        return "–" if value is None else f"{value:.{decimals}f}"

    @app.template_filter("ma")
    def made_att(made, att):
        return "–" if made is None or att is None else f"{int(made)}/{int(att)}"

    @app.template_filter("pct")
    def pct(value):
        return "–" if value is None else f"{value:.1f}%"

    app.add_template_filter(ui.team_hue, "hue")
    app.add_template_filter(ui.initials, "initials")
    app.add_template_filter(ui.bar_width, "bar")

    def photo_url(player_id):
        return PLAYER_PHOTO_URL.format(player_id=player_id) if PLAYER_PHOTO_URL else None

    @app.context_processor
    def inject():
        return {"sort_url": sort_url, "current_season": latest_season(db()),
                "shortlisted": shortlist.ids(db()), "photo_url": photo_url if PLAYER_PHOTO_URL else None}


def sort_url(key):
    """Link that sorts the current page by ``key`` (toggles direction)."""
    args = request.args.to_dict()
    same = args.get("sort") == key
    args.update(sort=key, dir="asc" if same and args.get("dir", "desc") == "desc" else "desc")
    return url_for(request.endpoint, **args)


def _sort_args(default="ppg"):
    sort = request.args.get("sort", default)
    if sort not in SORT_COLUMNS:
        sort = default
    return sort, request.args.get("dir", "desc") != "asc"


# ------------------------------------------------------------------ pages
@bp.route("/")
def dashboard():
    min_games = int(parse_number(request.args.get("min_games")) or DEFAULT_MIN_GAMES)
    data = build_dashboard(db(), min_games)
    figs = None
    if data:
        figs = {
            "scatter": charts.scatter_points_minutes(data["all_rows"], min_games),
            "hist": charts.histogram_ppg(data["all_rows"], min_games),
            "three": charts.scatter_three_point(data["all_rows"], min_games),
        }
    return render_template("dashboard.html", data=data, figs=figs, categories=CATEGORIES)


@bp.route("/players")
def players():
    sort, desc = _sort_args("ppg")
    team = request.args.get("team", "")
    rows = query_stats(db(), text=request.args.get("q"),
                       team_id=int(team) if team.isdigit() else None,
                       sort=sort, descending=desc)
    return render_template("players.html", rows=rows, teams=list_teams(db()),
                           view=request.args.get("view", "avg"), mx=ui.column_max(rows))


@bp.route("/scouting")
def scouting():
    sort, desc = _sort_args("ppg")
    searched = any(k in request.args for k in ("min_ppg", "min_games", "team", "q")) or "go" in request.args
    rows = scout(db(), request.args, sort=sort, descending=desc) if searched else None
    return render_template("scouting.html", rows=rows, teams=list_teams(db()), searched=searched,
                           view=request.args.get("view", "avg"), mx=ui.column_max(rows or []))


@bp.route("/compare")
def compare_page():
    session = db()
    options = query_stats(session, sort="name", descending=False)
    a, b = request.args.get("a", ""), request.args.get("b", "")
    comp, error, figs = None, None, None
    if a.isdigit() and b.isdigit():
        try:
            comp = comparison.compare(session, int(a), int(b))
            figs = {"volume": charts.compare_bars(comp, ["mpg", "ppg", "rpg", "apg"], "Per-game statistics"),
                    "shooting": charts.compare_bars(comp, ["pct_2p", "pct_3p", "pct_ft"], "Shooting percentages")}
        except ValueError as exc:
            error = str(exc)
    return render_template("compare.html", options=options, comp=comp, error=error, figs=figs, a=a, b=b)


@bp.route("/player/<int:player_id>")
def player_profile(player_id):
    profile = build_profile(db(), player_id)
    if profile is None:
        abort(404)
    return render_template("profile.html", p=profile)


@bp.route("/shortlist")
def shortlist_page():
    return render_template("shortlist.html", rows=shortlist.list_entries(db()))


@bp.route("/shortlist/add", methods=["POST"])
def shortlist_add():
    try:
        added = shortlist.add(db(), int(request.form["player_id"]), request.form.get("note"))
        flash("Player added to shortlist." if added else "Player was already on the shortlist.")
    except (ValueError, KeyError):
        flash("Unknown player.")
    return redirect(_safe_next())


@bp.route("/shortlist/remove", methods=["POST"])
def shortlist_remove():
    try:
        shortlist.remove(db(), int(request.form["player_id"]))
        flash("Player removed from shortlist.")
    except (ValueError, KeyError):
        flash("Unknown player.")
    return redirect(_safe_next())


@bp.route("/shortlist/note", methods=["POST"])
def shortlist_note():
    try:
        shortlist.update_note(db(), int(request.form["player_id"]), request.form.get("note", ""))
    except (ValueError, KeyError):
        flash("Unknown player.")
    return redirect(url_for("main.shortlist_page"))


def _safe_next():
    nxt = request.form.get("next", "")
    return nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("main.shortlist_page")


@bp.route("/plotly.js")
def plotly_js():
    """Serve the plotly.js bundled with the Python package, so no CDN is needed."""
    resp = Response(get_plotlyjs(), mimetype="application/javascript")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp
