from mts_mcp import geocode
from mts_mcp.gtfs import Feed


def test_geocode_coordinates_shortcut():
    places = geocode.geocode("32.7157, -117.1611")
    assert places and places[0].kind == "coords"


def test_geocode_stop_name():
    feed = Feed.open()
    try:
        places = geocode.geocode("Otay Mesa Transit Center", feed, limit=3)
    finally:
        feed.close()
    assert places and places[0].kind == "stop"


def test_geocode_address_via_nominatim():
    places = geocode.geocode("1600 Pacific Hwy, San Diego, CA", limit=2)
    assert places and places[0].kind == "address"
