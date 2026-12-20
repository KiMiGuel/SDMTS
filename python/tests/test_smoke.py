from datetime import date

from mts_mcp import router
from mts_mcp.fmt import fmt_time
from mts_mcp.router import StopIndex, haversine
from mts_mcp.timeutil import parse_when


def test_haversine_one_degree_latitude():
    d = haversine(32.0, -117.0, 33.0, -117.0)
    assert abs(d - 111195) < 1112  # ~111.2 km per degree, within 1%


def test_stop_index_radius():
    stops = [
        ("a", "A", 32.7000, -117.0000),
        ("b", "B", 32.7005, -117.0000),  # ~56 m north
        ("c", "C", 32.8000, -117.0000),  # ~11 km north
    ]
    index = StopIndex(stops)
    names = [s[1] for _, s in index.near(32.7, -117.0, 300)]
    assert "A" in names and "B" in names and "C" not in names


def test_parse_when():
    d, secs = parse_when("08:30")
    assert secs == 8 * 3600 + 30 * 60
    d, secs = parse_when("2026-12-08T08:00")
    assert d == date(2026, 12, 8) and secs == 8 * 3600
    d, secs = parse_when("2026-12-08")  # date-only defaults to 8 AM
    assert d == date(2026, 12, 8) and secs == 8 * 3600
    d, secs = parse_when("7:14AM")
    assert secs == 7 * 3600 + 14 * 60
    d, secs = parse_when("7:14 pm")
    assert secs == 19 * 3600 + 14 * 60
    d, secs = parse_when("8am")
    assert secs == 8 * 3600
    d, secs = parse_when("8 PM")
    assert secs == 20 * 3600
    d, secs = parse_when("12am")
    assert secs == 0
    d, secs = parse_when("12:30am")
    assert secs == 30 * 60
    d, secs = parse_when("2026-12-08 7:14AM")
    assert d == date(2026, 12, 8) and secs == 7 * 3600 + 14 * 60


def test_fmt_time():
    assert fmt_time(8 * 3600 + 5 * 60) == "8:05 AM"
    assert fmt_time(25 * 3600) == "1:00 AM (+1d)"


def test_local_seconds_converts_epoch_to_pacific():
    from datetime import datetime, timezone

    from mts_mcp.timeutil import local_seconds

    # 2026-12-20 14:02 UTC is 06:02 in San Diego (PST, UTC-8).
    epoch_ms = datetime(2026, 12, 20, 14, 2, tzinfo=timezone.utc).timestamp() * 1000
    assert local_seconds(epoch_ms) == 6 * 3600 + 2 * 60


def test_plan_otay_mesa_to_iris():
    """Integration test against the real MTS feed."""
    from mts_mcp.gtfs import Feed

    feed = Feed.open()
    try:
        by_name = {s[1]: s for s in feed.stops()}
        o = by_name["Otay Mesa Transit Center"]
        d = by_name["Iris Avenue Transit Center"]
        itineraries = router.plan(
            feed, (o[2], o[3]), (d[2], d[3]), date(2026, 12, 8), 8 * 3600, limit=1
        )
    finally:
        feed.close()
    assert itineraries
    it = itineraries[0]
    assert it.rides >= 1
    assert it.duration > 0


def test_oba_stop_ids_map_from_gtfs_stop_codes():
    """GTFS stop_code + MTS_ prefix is the OneBusAway stop id used by the realtime API."""
    from mts_mcp.gtfs import Feed

    feed = Feed.open()
    try:
        ids = feed.oba_stop_ids("Union Grantville Station")
    finally:
        feed.close()
    assert ids and all(i.startswith("MTS_") for i in ids)


def test_departures_merge_platforms_for_shared_station_name(monkeypatch):
    """Stations with several stop entries (e.g. America Plaza) must include all platforms."""
    from mts_mcp import oba, service

    monkeypatch.setattr(oba, "configured", lambda: False)
    text = service.departures_text("America Plaza", "Blue", "08:00", 5)
    assert "Route Blue" in text


def test_plan_legs_carry_stop_ids():
    """Ride legs must expose the boarding/alighting stop ids (used by the map renderer)."""
    from mts_mcp.gtfs import Feed

    feed = Feed.open()
    try:
        by_name = {s[1]: s for s in feed.stops()}
        o = by_name["Otay Mesa Transit Center"]
        d = by_name["Iris Avenue Transit Center"]
        itineraries = router.plan(
            feed, (o[2], o[3]), (d[2], d[3]), date(2026, 12, 8), 8 * 3600, limit=1
        )
    finally:
        feed.close()
    assert itineraries
    ride_legs = [leg for leg in itineraries[0].legs if leg.kind == "ride"]
    assert ride_legs
    assert all(leg.from_stop_id and leg.to_stop_id for leg in ride_legs)


def test_plan_returns_multiple_alternatives():
    """The planner must offer 3-4 distinct options, not a single itinerary."""
    from mts_mcp.gtfs import Feed

    feed = Feed.open()
    try:
        by_name = {s[1]: s for s in feed.stops()}
        o = by_name["Otay Mesa Transit Center"]
        d = by_name["Iris Avenue Transit Center"]
        itineraries = router.plan(
            feed, (o[2], o[3]), (d[2], d[3]), date(2026, 12, 8), 8 * 3600, limit=4
        )
    finally:
        feed.close()
    assert 3 <= len(itineraries) <= 4
    assert len({it.signature() for it in itineraries}) == len(itineraries)


def test_plan_enforces_transfer_buffer(monkeypatch):
    """A connection leaving 1 min after the first bus arrives is only valid without a buffer."""
    from mts_mcp import config
    from mts_mcp.gtfs import DayData

    day = DayData(date(2026, 12, 8))
    stops = [
        ("A", "Alpha", 32.70, -117.00),
        ("X", "Transfer", 32.71, -117.00),
        ("B", "Bravo", 32.72, -117.00),
    ]
    day.stop_name = {s[0]: s[1] for s in stops}
    day.stop_coord = {s[0]: (s[2], s[3]) for s in stops}
    day.trips = {
        "t1": {"route_id": "1", "direction": "0", "headsign": "Transfer", "route_short": "1"},
        "t2": {"route_id": "2", "direction": "0", "headsign": "Bravo", "route_short": "2"},
    }
    day.trip_stops["t1"] = [("A", 7 * 3600, 7 * 3600), ("X", 8 * 3600, 8 * 3600)]
    day.trip_stops["t2"] = [
        ("X", 8 * 3600 + 60, 8 * 3600 + 60),
        ("B", 8 * 3600 + 1800, 8 * 3600 + 1800),
    ]
    day.stop_trips["A"] = [("t1", 0)]
    day.stop_trips["X"] = [("t1", 1), ("t2", 0)]

    class FakeFeed:
        def day_data(self, _d):
            return day

        def stops(self):
            return stops

    def plan_it():
        return router.plan(
            FakeFeed(), (32.70, -117.00), (32.72, -117.00), date(2026, 12, 8), 7 * 3600,
            max_walk_m=10, transfer_walk_m=10, limit=1,
        )

    monkeypatch.setattr(config, "TRANSFER_BUFFER_S", 0)
    tight = plan_it()
    assert tight and tight[0].rides == 2

    monkeypatch.setattr(config, "TRANSFER_BUFFER_S", 120)
    assert plan_it() == []


def test_fmt_itinerary_shows_arrival_buffer(monkeypatch):
    from mts_mcp import config
    from mts_mcp.fmt import fmt_itinerary
    from mts_mcp.router import Itinerary, Leg

    monkeypatch.setattr(config, "ARRIVAL_BUFFER_S", 300)
    it = Itinerary([Leg("walk", "origin", "destination", 7 * 3600, 7 * 3600 + 600)])
    text = fmt_itinerary(it, 1)
    assert "Option 1:" in text
    assert "allow 5 min buffer" in text
    assert fmt_time(7 * 3600 + 900) in text


def test_latest_feasible_picks_latest_grid_time():
    from mts_mcp.service import _latest_feasible

    calls = []

    def plan_at(t):
        calls.append(t)
        return ("it", t) if t <= 1234 else None

    best = _latest_feasible(plan_at, 0, 2000, step=300)
    assert best == ("it", 1200)
    assert len(calls) <= 4  # binary search, not a linear scan


def test_arrive_by_respects_arrival_buffer(monkeypatch):
    from types import SimpleNamespace

    from mts_mcp import config, router, service
    from mts_mcp.router import Itinerary, Leg

    place = SimpleNamespace(label="x", lat=32.7, lon=-117.0)
    feed = SimpleNamespace(stops=list)
    monkeypatch.setattr(service, "_resolve", lambda _q, _feed: place)
    monkeypatch.setattr(config, "ARRIVAL_BUFFER_S", 300)
    monkeypatch.setattr(
        router, "plan_one",
        lambda _f, _o, _d, _day, t, **_kw: Itinerary([Leg("ride", "a", "b", t, t + 600)]),
    )

    _o, _d, its, header = service._plan_itineraries(feed, "o", "d", "now", "2026-12-08 08:00", 4)
    assert header.startswith("Arrive by 8:00 AM")
    assert its and its[0].arrive == 8 * 3600 - 300  # latest departure that still makes it


def test_plan_arrive_by_latest_feasible():
    from mts_mcp import config, service
    from mts_mcp.gtfs import Feed

    feed = Feed.open()
    try:
        _o, _d, its, header = service._plan_itineraries(
            feed, "Otay Mesa Transit Center", "Iris Avenue Transit Center",
            "now", "2026-12-08 08:00", 1,
        )
    finally:
        feed.close()
    assert header.startswith("Arrive by 8:00 AM")
    assert its and its[0].arrive + config.ARRIVAL_BUFFER_S <= 8 * 3600


def test_plan_trip_data_returns_structured_result():
    from mts_mcp import service

    data = service.plan_trip_data(
        "Otay Mesa Transit Center", "Iris Avenue Transit Center",
        "2026-12-08 08:00", alternatives=1, sketch=True,
    )
    assert data.origin.label and data.destination.label
    assert data.itineraries
    assert data.header.startswith("Departing")
    assert "A" in data.sketch and "B" in data.sketch
    assert len(data.cells) >= 2
