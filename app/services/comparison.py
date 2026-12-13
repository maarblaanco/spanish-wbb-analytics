"""Compare two player-season lines."""
from app.services.players import FIELDS, row_dict
from models.entities import Player, PlayerStats, Team

METRICS = [("games", "Games played", 0), ("mpg", "Minutes per game", 1),
           ("ppg", "Points per game", 1), ("rpg", "Rebounds per game", 1),
           ("apg", "Assists per game", 1), ("pct_2p", "2-point %", 1),
           ("pct_3p", "3-point %", 1), ("pct_ft", "Free-throw %", 1),
           ("a2", "2-point attempts (season total)", 0), ("a3", "3-point attempts (season total)", 0),
           ("aft", "Free-throw attempts (season total)", 0)]
LOW_ATTEMPTS = {"a2": ("2-point", 40), "a3": ("3-point", 20), "aft": ("free-throw", 20)}
LOW_SAMPLE_GAMES = 5


def _load(session, stats_id):
    ps = session.get(PlayerStats, stats_id)
    if ps is None:
        raise ValueError(f"No player-season line with id {stats_id}")
    return row_dict(ps, session.get(Player, ps.player_id), session.get(Team, ps.team_id))


def compare(session, stats_id_a, stats_id_b) -> dict:
    if stats_id_a == stats_id_b:
        raise ValueError("Choose two different players.")
    a, b = _load(session, stats_id_a), _load(session, stats_id_b)
    if (a["season"], a["phase"]) != (b["season"], b["phase"]):
        raise ValueError("Players are from different seasons/phases and are not comparable.")

    rows = []
    for key, label, decimals in METRICS:
        va, vb = a[key], b[key]
        diff = None if va is None or vb is None else va - vb
        rows.append({"key": key, "label": label, "a": va, "b": vb, "diff": diff, "decimals": decimals})

    warnings = []
    for side in (a, b):
        if side["games"] is not None and side["games"] < LOW_SAMPLE_GAMES:
            warnings.append(f"{side['name']} has only {side['games']} games: averages are a small sample.")
    if a["games"] is not None and b["games"] is not None and abs(a["games"] - b["games"]) >= 5:
        warnings.append("The players differ by 5+ games played; per-game figures are not over equal samples.")
    for side in (a, b):
        for key, (label, limit) in LOW_ATTEMPTS.items():
            if side[key] is not None and side[key] < limit:
                warnings.append(f"{side['name']}: {label} % is based on only {int(side[key])} attempts.")
    for side in (a, b):
        missing = [label for key, label, _ in METRICS if side[key] is None and key not in LOW_ATTEMPTS]
        if missing:
            warnings.append(f"{side['name']} has no published value for: {', '.join(missing)}.")
    return {"a": a, "b": b, "rows": rows, "warnings": warnings,
            "season": a["season"], "phase": a["phase"]}
