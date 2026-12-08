"""Allow `python -m mts_mcp` as an alias for the mts-mcp launcher."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
