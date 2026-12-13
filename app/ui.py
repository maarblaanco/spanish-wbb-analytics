"""Small presentation helpers (kept separate so they can be unit-tested)."""


def team_hue(team_id) -> int:
    """Stable decorative colour per team (golden-angle spread). Not an official team colour."""
    return int(((team_id or 0) * 137.508) % 360)


def initials(official_name: str) -> str:
    """'CANELLA RODRIGUEZ, MARTA' -> 'MC' (first name + first surname)."""
    name = (official_name or "").strip()
    if not name:
        return "?"
    if "," in name:
        last, first = name.split(",", 1)
    else:
        parts = name.split()
        first, last = parts[0], parts[-1]
    first, last = first.strip(), last.strip()
    return ((first[:1] + last[:1]) or "?").upper()


def bar_width(value, maximum) -> int:
    """Percentage (0-100) for data bars; NULL -> 0."""
    if value is None or not maximum:
        return 0
    return max(0, min(100, round(100 * value / maximum)))


def column_max(rows, keys=("mpg", "ppg", "rpg", "apg")) -> dict:
    return {k: max([r[k] for r in rows if r.get(k) is not None], default=0) for k in keys}
