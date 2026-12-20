"""Runtime configuration: env vars override the saved config file, which overrides defaults."""
from __future__ import annotations

import json
import os
from pathlib import Path

GTFS_URL = os.environ.get(
    "MTS_GTFS_URL",
    "https://www.sdmts.com/google_transit_files/google_transit.zip",
)
DATA_DIR = Path(os.environ.get("MTS_MCP_DATA", Path.home() / ".cache" / "mts-oba-mcp"))
GTFS_ZIP = DATA_DIR / "google_transit.zip"
DB_PATH = DATA_DIR / "gtfs.sqlite"

# Saved settings (API key etc). Environment variables take precedence over this file.
CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "mts-oba-mcp"
CONFIG_PATH = CONFIG_DIR / "config.json"


def _load_env_file(path: Path) -> None:
    """Load KEY=VALUE pairs from a .env file into os.environ; the real env wins."""
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        key, sep, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not sep or not key.startswith(("MTS_", "OBA_")):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        os.environ.setdefault(key, value)


_env_file = os.environ.get("MTS_MCP_ENV_FILE")
if _env_file:
    _load_env_file(Path(_env_file))
else:
    _load_env_file(Path.cwd() / ".env")
    _load_env_file(CONFIG_DIR / ".env")


def load_config_file(path: Path | None = None) -> dict:
    try:
        data = json.loads((path or CONFIG_PATH).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_config_file(data: dict, path: Path | None = None) -> None:
    path = path or CONFIG_PATH
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(json.dumps(data, indent=2) + "\n")
    path.chmod(0o600)


def update_config(path: Path | None = None, **values) -> None:
    data = load_config_file(path)
    data.update(values)
    save_config_file(data, path)


def _resolve(env_name: str, file_data: dict, file_key: str, default: str = "") -> str:
    return os.environ.get(env_name) or file_data.get(file_key) or default


def mask_secret(value: str) -> str:
    if not value:
        return "(not set)"
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}…{value[-4:]}"


_file = load_config_file()

# OneBusAway real-time: MTS endpoint, key from env or the config file.
# An optional key proxy keeps the key off public clients.
PROXY_URL = _resolve("MTS_PROXY_URL", _file, "proxy_url")
PROXY_TOKEN = _resolve("MTS_PROXY_TOKEN", _file, "proxy_token")
OBA_BASE_URL = _resolve(
    "OBA_BASE_URL", _file, "oba_base_url", PROXY_URL or "https://realtime.sdmts.com/api"
)
OBA_API_KEY = _resolve("OBA_API_KEY", _file, "oba_api_key")

TIMEZONE = "America/Los_Angeles"
WALK_SPEED_MPS = 1.4

# Planning safety margins (seconds)
TRANSFER_BUFFER_S = 120  # minimum time to change vehicles at a stop
ARRIVAL_BUFFER_S = 300  # extra margin on the final arrival (scheduled times, no live data)
USER_AGENT = "mts-oba-mcp/0.1 (personal transit assistant)"
GTFS_MAX_AGE_SECONDS = 7 * 24 * 3600
