from ogc_locator.crs import (
    CRS84_URI,
    choose_source_crs,
    detect_crs_candidates,
    normalize_crs,
    suggest_crs_for_area,
    to_pyproj_crs,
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
