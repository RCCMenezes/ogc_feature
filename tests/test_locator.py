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
