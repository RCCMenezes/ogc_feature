import pytest

from ogc_locator.crs import (
    CRS84_URI,
    choose_source_crs,
    detect_crs_candidates,
    normalize_crs,
    suggest_crs_for_area,
    to_pyproj_crs,
    transform_point,
)


def test_normalize_epsg_code():
    assert normalize_crs("EPSG:3763") == "http://www.opengis.net/def/crs/EPSG/0/3763"


def test_normalize_crs84():
    assert normalize_crs("OGC:CRS84") == CRS84_URI


def test_pyproj_crs_from_uri():
    assert to_pyproj_crs("http://www.opengis.net/def/crs/EPSG/0/3857") == "EPSG:3857"


def test_detect_geographic_coordinates():
    candidates = detect_crs_candidates(-9.1393, 38.7223)
    assert candidates[0].crs == CRS84_URI


def test_detect_portuguese_projected_coordinates():
    candidates = detect_crs_candidates(-88600, -102000)
    assert any(candidate.crs.endswith("/3763") for candidate in candidates)


def test_context_boosts_portuguese_projected_coordinates():
    candidates = detect_crs_candidates(-88600, -102000, context="Portugal")
    assert candidates[0].crs.endswith("/3763")
    assert candidates[0].confidence > 0.9


def test_missing_context_defaults_to_wgs84():
    crs, candidates = choose_source_crs(-9.1393, 38.7223, explicit_crs=None, context=None)
    assert crs == CRS84_URI
    assert candidates[0].confidence == 0.5


def test_missing_context_detects_projected_coordinates():
    crs, _ = choose_source_crs(-88600, -102000, explicit_crs=None, context=None)
    assert crs.endswith("/3763")


def test_bretagne_area_prefers_cc49():
    suggestions = suggest_crs_for_area(-5.1440329, 47.277755, -1.01569, 49.1133044, limit=5)
    assert suggestions[0].code == "EPSG:3949"


def test_suggest_crs_for_bretagne_area_uses_epsg_database():
    suggestions = suggest_crs_for_area(-5.2, 47.0, -1.0, 49.0, limit=12)
    codes = [suggestion.code for suggestion in suggestions]
    assert "EPSG:3949" in codes


AREAS = {
    "lisboa": [-9.23, 38.69, -9.086, 38.797],
    "madrid": [-3.89, 40.31, -3.52, 40.64],
    "barcelona": [2.05, 41.32, 2.23, 41.47],
    "paris": [2.22, 48.81, 2.47, 48.9],
    "niteroi": [-43.14, -22.99, -42.94, -22.85],
}


@pytest.mark.parametrize(
    ("place", "lon", "lat", "epsg"),
    [
        ("lisboa", -9.1393, 38.7223, "EPSG:25829"),
        ("lisboa", -9.1393, 38.7223, "EPSG:3763"),
        ("madrid", -3.7, 40.42, "EPSG:25830"),
        ("barcelona", 2.17, 41.38, "EPSG:25831"),
        ("paris", 2.35, 48.85, "EPSG:2154"),
        ("paris", 2.35, 48.85, "EPSG:3949"),
        ("paris", 2.35, 48.85, "EPSG:3857"),
        ("niteroi", -43.1, -22.9, "EPSG:31983"),
    ],
)
def test_place_area_finds_the_right_position(place, lon, lat, epsg):
    x, y = transform_point(lon, lat, "EPSG:4326", epsg)
    crs, candidates = choose_source_crs(x, y, None, place, AREAS[place])
    found_lon, found_lat = transform_point(x, y, crs, "EPSG:4326")

    # Sistemas do mesmo pais com outro datum podem diferir algumas centenas de metros.
    assert abs(found_lon - lon) < 0.005 and abs(found_lat - lat) < 0.005
    assert candidates[0].confidence == 0.95


@pytest.mark.parametrize(
    ("place", "x", "y", "epsg"),
    [("niteroi", 694_878, 7_466_374, 31983), ("madrid", 440_620, 4_474_440, 25830), ("lisboa", 487_884, 4_285_999, 25829)],
)
def test_place_area_prefers_the_current_datum(place, x, y, epsg):
    crs, _ = choose_source_crs(x, y, None, place, AREAS[place])
    assert crs.endswith(f"/{epsg}")


def test_swapped_axes_are_refused():
    with pytest.raises(ValueError, match="nao caem no local"):
        choose_source_crs(4_285_999, 487_884, None, "Lisboa", AREAS["lisboa"])


def test_portugal_context_recognizes_utm_without_network():
    crs, _ = choose_source_crs(487_884, 4_285_999, None, "Portugal")
    assert crs.endswith("/25829")


@pytest.mark.parametrize("context", [None, "Espanha", "Brasil"])
def test_ambiguous_utm_is_refused_instead_of_guessed(context):
    with pytest.raises(ValueError, match="varios sistemas"):
        choose_source_crs(440_620, 4_474_440, None, context)


@pytest.mark.parametrize("zone", range(42, 51))
def test_every_french_cc_zone_is_recognized(zone):
    x, y = transform_point(2.35, zone, "EPSG:4326", f"EPSG:{3900 + zone}")
    crs, _ = choose_source_crs(x, y, None, "France")
    assert crs.endswith(f"/{3900 + zone}")


def test_transform_refuses_points_outside_the_crs():
    with pytest.raises(ValueError, match="fora do dominio"):
        transform_point(500, 500, "EPSG:4326", "EPSG:3763")
