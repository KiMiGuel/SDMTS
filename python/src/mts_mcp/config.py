"""Runtime configuration, all overridable via environment variables."""
from __future__ import annotations

import os
from pathlib import Path

GTFS_URL = os.environ.get(
    "MTS_GTFS_URL",
    "https://www.sdmts.com/google_transit_files/google_transit.zip",
)
DATA_DIR = Path(os.environ.get("MTS_MCP_DATA", Path.home() / ".cache" / "mts-oba-mcp"))
GTFS_ZIP = DATA_DIR / "google_transit.zip"
DB_PATH = DATA_DIR / "gtfs.sqlite"

# OneBusAway real-time (optional until an API key from MTS is available)
OBA_BASE_URL = os.environ.get("OBA_BASE_URL", "")
OBA_API_KEY = os.environ.get("OBA_API_KEY", "")

TIMEZONE = "America/Los_Angeles"
WALK_SPEED_MPS = 1.4
USER_AGENT = "mts-oba-mcp/0.1 (personal transit assistant)"
GTFS_MAX_AGE_SECONDS = 7 * 24 * 3600
