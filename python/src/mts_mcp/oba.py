"""Minimal OneBusAway REST API client (real-time arrivals).

The API key is issued by the agency running the OneBusAway server - for MTS,
that is the MTS developer key. Base URL and key come from the environment.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request

from . import config


class OBAError(RuntimeError):
    pass


def configured() -> bool:
    return bool(config.PROXY_URL) or bool(config.OBA_BASE_URL and config.OBA_API_KEY)


def _proxy_base() -> bool:
    """True when the resolved OneBusAway base URL is the key proxy."""
    return bool(
        config.PROXY_URL
        and config.OBA_BASE_URL.rstrip("/") == config.PROXY_URL.rstrip("/")
    )


def _get(method: str, resource_id: str | None = None, key: str | None = None, **params):
    headers = {"User-Agent": config.USER_AGENT}
    if key is None and _proxy_base():
        # The proxy holds the MTS key; never send one from the client.
        base = config.PROXY_URL
        if config.PROXY_TOKEN:
            headers["X-Proxy-Token"] = config.PROXY_TOKEN
    else:
        api_key = key or config.OBA_API_KEY
        if not (config.OBA_BASE_URL and api_key):
            raise OBAError("OneBusAway real-time is not configured. Set your MTS API key first.")
        params["key"] = api_key
        base = config.OBA_BASE_URL
    path = method if resource_id is None else f"{method}/{resource_id}"
    url = f"{base.rstrip('/')}/api/where/{path}.json?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode())
    if payload.get("code") != 200:
        raise OBAError(payload.get("text", "OneBusAway request failed"))
    return payload.get("data", {})


def check_key(key: str) -> tuple[bool, str]:
    """Validate a candidate API key against the live OneBusAway server."""
    if _proxy_base():
        return False, "the key is managed by the proxy; nothing to validate on this client"
    try:
        _get("config", key=key)
    except OBAError as exc:
        return False, str(exc)
    except (OSError, ValueError) as exc:
        return False, f"could not reach OneBusAway: {exc}"
    return True, "key accepted"


def arrivals(stop_id: str) -> list[dict]:
    data = _get("arrivals-and-departures-for-stop", stop_id)
    return data.get("entry", {}).get("arrivalsAndDepartures", [])


def config_info() -> dict:
    return _get("config")
