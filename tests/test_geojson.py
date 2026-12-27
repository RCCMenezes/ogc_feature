from ogc_locator.geojson import convert_geojson


def test_convert_geojson_point():
    payload = {
        "type": "Feature",
        "properties": {},
        "geometry": {"type": "Point", "coordinates": [-9.1393, 38.7223]},
    }

    converted = convert_geojson(payload, "EPSG:4326", "EPSG:3763")

    coords = converted["geometry"]["coordinates"]
    assert coords[0] != -9.1393
    assert coords[1] != 38.7223
    assert converted["crs_info"]["target_crs"].endswith("/3763")
