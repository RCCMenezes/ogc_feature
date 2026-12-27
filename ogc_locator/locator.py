from __future__ import annotations

from .crs import CRS84_URI, candidates_to_dict, choose_source_crs, normalize_crs, transform_point
from .geocode import reverse_geocode
from .ogc import get_collection_crs, query_features_at_point


def locate(
    x: float,
    y: float,
    source_crs: str | None = None,
    target_crs: str = "EPSG:4326",
    context: str | None = None,
    geocode: bool = True,
    ogc_base: str | None = None,
    collection: str | None = None,
    limit: int = 5,
) -> dict[str, object]:
    selected_source_crs, candidates = choose_source_crs(x, y, source_crs, context)
    selected_target_crs = normalize_crs(target_crs)
    converted_x, converted_y = transform_point(x, y, selected_source_crs, selected_target_crs)
    lon, lat = transform_point(x, y, selected_source_crs, CRS84_URI)

    result: dict[str, object] = {
        "input": {
            "x": x,
            "y": y,
            "source_crs": selected_source_crs,
            "context": context,
        },
        "crs_detection": {
            "selected": selected_source_crs,
            "candidates": candidates_to_dict(candidates),
        },
        "conversion": {
            "target_crs": selected_target_crs,
            "x": converted_x,
            "y": converted_y,
        },
        "wgs84": {
            "lon": lon,
            "lat": lat,
        },
    }

    if geocode:
        result["place"] = reverse_geocode(lon, lat)

    if ogc_base and collection:
        result["ogc_collection"] = get_collection_crs(ogc_base, collection)
        result["ogc_features"] = query_features_at_point(
            ogc_base,
            collection,
            x,
            y,
            selected_source_crs,
            output_crs=selected_target_crs,
            limit=limit,
        )

    return result
