"""Project-wide settings."""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "data" / "basketball.db"
DEFAULT_RAW_DIR = BASE_DIR / "data" / "raw"

DEFAULT_SEASON = "2025/2026"
DEFAULT_PHASE = "Liga Regular Único"
SOURCE_NAME = "FEB - Rankings Acumulados (feb.es/lfendesa/rankings.aspx)"

# Minimum games played for a player to appear in dashboard top-10 lists.
DEFAULT_MIN_GAMES = 5

# Optional. If you find a verified URL pattern for player photos, set e.g.
#   PLAYER_PHOTO_URL="https://example.com/photos/{player_id}.jpg"
# The app falls back to initials if the image fails to load. Check the site's terms first.
import os
PLAYER_PHOTO_URL = os.environ.get("PLAYER_PHOTO_URL")
