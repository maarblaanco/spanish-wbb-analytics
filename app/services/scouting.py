"""Scouting search: turn form input into validated filters and run the query."""
from app.services.players import MINIMUM_FILTERS, query_stats
from etl.transform import parse_number


def parse_filters(args) -> dict:
    """Read min_* values from a mapping (e.g. request.args). Blank/invalid -> ignored."""
    filters = {}
    for name in MINIMUM_FILTERS:
        value = parse_number(args.get(name))
        if value is not None:
            filters[name] = value
    return filters


def scout(session, args, season=None, sort="ppg", descending=True):
    team_raw = args.get("team")
    team_id = int(team_raw) if team_raw and str(team_raw).isdigit() else None
    return query_stats(session, season=season, text=args.get("q"), team_id=team_id,
                       minimums=parse_filters(args), sort=sort, descending=descending)
