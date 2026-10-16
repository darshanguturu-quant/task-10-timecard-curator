"""Configuration constants and paths for Timecard Curator."""

from decimal import Decimal
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
EXPORTS_DIR = BASE_DIR / "exports"
DB_DIR = BASE_DIR / ".timecard_curator"
DB_PATH = DB_DIR / "timecard_curator.db"

# Work hours & FLSA thresholds (Exact Decimal arithmetic)
STANDARD_DAILY_HOURS = Decimal("8.0")
DAILY_OVERTIME_THRESHOLD = Decimal("8.0")
DAILY_DOUBLETIME_THRESHOLD = Decimal("12.0")
WEEKLY_OVERTIME_THRESHOLD = Decimal("40.0")

# Meal & Rest break requirements
MEAL_BREAK_THRESHOLD_HOURS = Decimal("5.0")
MINIMUM_MEAL_BREAK_MINUTES = Decimal("30.0")

# Overtime rates
RATE_REGULAR = Decimal("1.0")
RATE_OVERTIME = Decimal("1.5")
RATE_DOUBLETIME = Decimal("2.0")

# Disambiguation confidence threshold
MIN_CONFIDENCE_AUTO_PROPOSE = Decimal("0.70")
MIN_CONFIDENCE_AUTO_ACCEPT = Decimal("0.95")

# Subprocess timeout for claude -p
CLAUDE_TIMEOUT_SECONDS = 15
