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
    return bool(config.OBA_BASE_URL and config.OBA_API_KEY)


def _get(method: str, **params):
    if not configured():
        raise OBAError("OneBusAway real-time is not configured. Set OBA_BASE_URL and OBA_API_KEY.")
    params["key"] = config.OBA_API_KEY
    url = f"{config.OBA_BASE_URL.rstrip('/')}/api/where/{method}.json?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode())
    if payload.get("code") != 200:
        raise OBAError(payload.get("text", "OneBusAway request failed"))
    return payload.get("data", {})


def arrivals(stop_id: str) -> list[dict]:
    data = _get("arrivals-and-departures-for-stop", stopId=stop_id)
    return data.get("entry", {}).get("arrivalsAndDepartures", [])


def config_info() -> dict:
    return _get("config")
