from urllib.error import URLError

from ogc_locator import locator
from ogc_locator.crs import transform_point
from ogc_locator.locator import locate


def test_locate_without_geocode_returns_conversion():
    result = locate(-9.1393, 38.7223, source_crs="EPSG:4326", target_crs="EPSG:3763", geocode=False)

    assert result["input"]["source_crs"].endswith("/4326")
    assert result["conversion"]["target_crs"].endswith("/3763")
    assert "place" not in result
    assert abs(result["wgs84"]["lon"] - -9.1393) < 0.000001


def test_locate_uses_context_when_detecting_source_crs():
    result = locate(-88600, -102000, target_crs="EPSG:4326", context="Portugal", geocode=False)

    assert result["crs_detection"]["selected"].endswith("/3763")


def test_conversion_survives_geocoding_failure(monkeypatch):
    def fail(*_args):
        raise URLError("sem rede")

    monkeypatch.setattr(locator, "reverse_geocode", fail)
    result = locate(-9.1393, 38.7223, source_crs="EPSG:4326", target_crs="EPSG:3763")

    assert result["conversion"]["x"]
    assert result["place"] is None
    assert "sem rede" in result["place_error"]


def test_context_place_decides_the_utm_zone(monkeypatch):
    monkeypatch.setattr(locator, "search_place", lambda _query: {"bbox": {"values": [-43.14, -22.99, -42.94, -22.85]}})
    monkeypatch.setattr(locator, "reverse_geocode", lambda *_args: None)
    x, y = transform_point(-43.1, -22.9, "EPSG:4326", "EPSG:31983")
    result = locate(x, y, context="Niteroi")

    assert abs(result["wgs84"]["lon"] + 43.1) < 0.005
    assert abs(result["wgs84"]["lat"] + 22.9) < 0.005
