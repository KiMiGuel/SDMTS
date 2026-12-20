"""GTFS ingestion for San Diego MTS.

Downloads the official MTS GTFS feed and indexes it into SQLite so routing
queries only load the trips active on a given service date.
"""
from __future__ import annotations

import csv
import io
import sqlite3
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import ClassVar

from . import config

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS stops (
    stop_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    stop_code TEXT
);
CREATE TABLE IF NOT EXISTS routes (
    route_id TEXT PRIMARY KEY,
    short_name TEXT,
    long_name TEXT,
    route_type INTEGER
);
CREATE TABLE IF NOT EXISTS trips (
    trip_id TEXT PRIMARY KEY,
    route_id TEXT,
    service_id TEXT,
    direction_id TEXT,
    headsign TEXT
);
CREATE TABLE IF NOT EXISTS stop_times (
    trip_id TEXT,
    seq INTEGER,
    stop_id TEXT,
    arr INTEGER,
    dep INTEGER,
    PRIMARY KEY (trip_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_stop_times_stop ON stop_times(stop_id);
CREATE TABLE IF NOT EXISTS calendar (
    service_id TEXT PRIMARY KEY,
    monday INTEGER, tuesday INTEGER, wednesday INTEGER, thursday INTEGER,
    friday INTEGER, saturday INTEGER, sunday INTEGER,
    start_date TEXT, end_date TEXT
);
CREATE TABLE IF NOT EXISTS calendar_dates (
    service_id TEXT,
    date TEXT,
    exception_type INTEGER,
    PRIMARY KEY (service_id, date)
);
CREATE TABLE IF NOT EXISTS feed_info (
    publisher TEXT,
    version TEXT,
    start_date TEXT,
    end_date TEXT
);
"""

DOW = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _parse_time(value: str) -> int | None:
    if not value:
        return None
    h, m, s = value.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def download_feed(force: bool = False) -> Path:
    """Fetch the GTFS zip if missing or older than the max age."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if config.GTFS_ZIP.exists() and not force:
        age = time.time() - config.GTFS_ZIP.stat().st_mtime
        if age < config.GTFS_MAX_AGE_SECONDS:
            return config.GTFS_ZIP
    req = urllib.request.Request(config.GTFS_URL, headers={"User-Agent": config.USER_AGENT})
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = resp.read()
    tmp = config.GTFS_ZIP.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(config.GTFS_ZIP)
    return config.GTFS_ZIP


def _schema_version(path: Path) -> int:
    conn = sqlite3.connect(path)
    try:
        return int(conn.execute("PRAGMA user_version").fetchone()[0])
    except sqlite3.Error:
        return -1
    finally:
        conn.close()


def build_db(force: bool = False) -> Path:
    """Index the GTFS zip into SQLite (idempotent, rebuilds when the zip or schema changes)."""
    zip_path = download_feed()
    if (
        config.DB_PATH.exists()
        and not force
        and config.DB_PATH.stat().st_mtime >= zip_path.stat().st_mtime
        and _schema_version(config.DB_PATH) == SCHEMA_VERSION
    ):
        return config.DB_PATH

    tmp = config.DB_PATH.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    conn = sqlite3.connect(tmp)
    conn.execute("PRAGMA journal_mode=OFF")
    conn.execute("PRAGMA synchronous=OFF")
    conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
    conn.executescript(SCHEMA)

    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())

        def rows(name: str):
            with z.open(name) as fh:
                yield from csv.DictReader(io.TextIOWrapper(fh, "utf-8-sig"))

        conn.executemany(
            "INSERT OR REPLACE INTO stops (stop_id, name, lat, lon, stop_code) VALUES (?,?,?,?,?)",
            (
                (r["stop_id"], r["stop_name"], float(r["stop_lat"]), float(r["stop_lon"]),
                 r.get("stop_code", ""))
                for r in rows("stops.txt")
            ),
        )
        conn.executemany(
            "INSERT OR REPLACE INTO routes VALUES (?,?,?,?)",
            (
                (r["route_id"], r["route_short_name"], r["route_long_name"], int(r["route_type"] or 3))
                for r in rows("routes.txt")
            ),
        )
        conn.executemany(
            "INSERT OR REPLACE INTO trips VALUES (?,?,?,?,?)",
            (
                (r["trip_id"], r["route_id"], r["service_id"], r.get("direction_id", ""), r.get("trip_headsign", ""))
                for r in rows("trips.txt")
            ),
        )
        conn.executemany(
            "INSERT OR REPLACE INTO stop_times VALUES (?,?,?,?,?)",
            (
                (r["trip_id"], int(r["stop_sequence"]), r["stop_id"], _parse_time(r["arrival_time"]), _parse_time(r["departure_time"]))
                for r in rows("stop_times.txt")
            ),
        )
        conn.executemany(
            "INSERT OR REPLACE INTO calendar VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                (r["service_id"], int(r["monday"]), int(r["tuesday"]), int(r["wednesday"]),
                 int(r["thursday"]), int(r["friday"]), int(r["saturday"]), int(r["sunday"]),
                 r["start_date"], r["end_date"])
                for r in rows("calendar.txt")
            ),
        )
        if "calendar_dates.txt" in names:
            conn.executemany(
                "INSERT OR REPLACE INTO calendar_dates VALUES (?,?,?)",
                ((r["service_id"], r["date"], int(r["exception_type"])) for r in rows("calendar_dates.txt")),
            )
        if "feed_info.txt" in names:
            conn.executemany(
                "INSERT INTO feed_info VALUES (?,?,?,?)",
                ((r.get("feed_publisher_name", ""), r.get("feed_version", ""),
                  r.get("feed_start_date", ""), r.get("feed_end_date", "")) for r in rows("feed_info.txt")),
            )
    conn.commit()
    conn.close()
    tmp.replace(config.DB_PATH)
    return config.DB_PATH


@dataclass
class DayData:
    service_date: date
    trips: dict[str, dict] = field(default_factory=dict)
    # trip_id -> [(stop_id, arrival, departure), ...]
    trip_stops: dict[str, list[tuple[str, int | None, int | None]]] = field(default_factory=dict)
    # stop_id -> [(trip_id, index into trip_stops), ...]
    stop_trips: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    stop_coord: dict[str, tuple[float, float]] = field(default_factory=dict)
    stop_name: dict[str, str] = field(default_factory=dict)


class Feed:
    """Read access to the indexed GTFS data."""

    _DAY_CACHE: ClassVar[dict[tuple[str, str], DayData]] = {}

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._stops: list[tuple[str, str, float, float]] | None = None

    @classmethod
    def open(cls) -> Feed:
        build_db()
        return cls(sqlite3.connect(config.DB_PATH))

    def close(self) -> None:
        self.conn.close()

    # -- basic lookups -------------------------------------------------
    def stops(self) -> list[tuple[str, str, float, float]]:
        if self._stops is None:
            self._stops = list(
                self.conn.execute("SELECT stop_id, name, lat, lon FROM stops ORDER BY name")
            )
        return self._stops

    def stop(self, stop_id: str):
        return self.conn.execute(
            "SELECT stop_id, name, lat, lon FROM stops WHERE stop_id=?", (stop_id,)
        ).fetchone()

    def oba_stop_ids(self, name: str) -> list[str]:
        """OneBusAway stop ids for every platform sharing a stop name, busiest first."""
        rows = self.conn.execute(
            """SELECT s.stop_code FROM stops s
               LEFT JOIN stop_times st ON st.stop_id = s.stop_id
               WHERE s.name=? AND s.stop_code IS NOT NULL AND s.stop_code<>''
               GROUP BY s.stop_id
               ORDER BY COUNT(st.trip_id) DESC, s.stop_id""",
            (name,),
        )
        return [f"MTS_{row[0]}" for row in rows]

    def search_stops(self, query: str, limit: int = 10) -> list[tuple[str, str, float, float]]:
        rows = self.conn.execute(
            "SELECT stop_id, name, lat, lon FROM stops WHERE name LIKE ? COLLATE NOCASE ORDER BY name LIMIT ?",
            (f"%{query}%", limit),
        )
        out, seen = [], set()
        for row in rows:
            if row[1] in seen:
                continue
            seen.add(row[1])
            out.append(row)
        return out

    def routes(self) -> list[tuple[str, str, str, int]]:
        return list(
            self.conn.execute(
                "SELECT route_id, short_name, long_name, route_type FROM routes ORDER BY CAST(short_name AS INTEGER), short_name"
            )
        )

    def feed_info(self):
        return self.conn.execute("SELECT publisher, version, start_date, end_date FROM feed_info LIMIT 1").fetchone()

    # -- service calendar ----------------------------------------------
    def active_services(self, d: date) -> set[str]:
        key = d.strftime("%Y%m%d")
        dow = DOW[d.weekday()]
        ids = {
            r[0]
            for r in self.conn.execute(
                f"SELECT service_id FROM calendar WHERE start_date<=? AND end_date>=? AND {dow}=1",
                (key, key),
            )
        }
        for sid, exc in self.conn.execute(
            "SELECT service_id, exception_type FROM calendar_dates WHERE date=?", (key,)
        ):
            if exc == 1:
                ids.add(sid)
            elif exc == 2:
                ids.discard(sid)
        return ids

    # -- per-day trip data (cached across tool calls) -------------------
    def day_data(self, d: date) -> DayData:
        cache_key = (str(config.DB_PATH), d.isoformat())
        cached = self._DAY_CACHE.get(cache_key)
        if cached is not None:
            return cached

        svc = sorted(self.active_services(d))
        data = DayData(service_date=d)
        for sid, name, lat, lon in self.stops():
            data.stop_coord[sid] = (lat, lon)
            data.stop_name[sid] = name
        if svc:
            q = ",".join("?" * len(svc))
            for tid, rid, did, hs, short in self.conn.execute(
                f"""SELECT t.trip_id, t.route_id, t.direction_id, t.headsign, r.short_name
                    FROM trips t LEFT JOIN routes r ON r.route_id = t.route_id
                    WHERE t.service_id IN ({q})""",
                tuple(svc),
            ):
                data.trips[tid] = {"route_id": rid, "direction": did, "headsign": hs or "", "route_short": short or rid}
            trip_ids = list(data.trips)
            for start in range(0, len(trip_ids), 500):
                chunk = trip_ids[start:start + 500]
                qs = ",".join("?" * len(chunk))
                for tid, seq, sid, arr, dep in self.conn.execute(
                    f"SELECT trip_id, seq, stop_id, arr, dep FROM stop_times WHERE trip_id IN ({qs}) ORDER BY trip_id, seq",
                    chunk,
                ):
                    idx = len(data.trip_stops.setdefault(tid, []))
                    data.trip_stops[tid].append((sid, arr, dep))
                    data.stop_trips.setdefault(sid, []).append((tid, idx))
        if len(self._DAY_CACHE) >= 4:
            self._DAY_CACHE.pop(next(iter(self._DAY_CACHE)))
        self._DAY_CACHE[cache_key] = data
        return data

    # -- scheduled departures ------------------------------------------
    def departures(self, stop_id: str, d: date, after: int, limit: int = 10, route: str = ""):
        svc = sorted(self.active_services(d))
        if not svc:
            return []
        q = ",".join("?" * len(svc))
        sql = f"""SELECT r.short_name, t.headsign, st.dep, t.trip_id, st.seq
                  FROM stop_times st
                  JOIN trips t ON t.trip_id = st.trip_id
                  LEFT JOIN routes r ON r.route_id = t.route_id
                  WHERE st.stop_id=? AND st.dep>=? AND t.service_id IN ({q})"""
        params: list = [stop_id, after, *svc]
        if route:
            sql += " AND (r.short_name=? COLLATE NOCASE)"
            params.append(route)
        sql += " ORDER BY st.dep LIMIT ?"
        params.append(limit)
        return list(self.conn.execute(sql, params))
