from __future__ import annotations

from copy import deepcopy
from typing import Any

from .crs import normalize_crs, transform_point


def convert_geojson(payload: dict[str, Any], source_crs: str, target_crs: str) -> dict[str, Any]:
    converted = deepcopy(payload)
    source = normalize_crs(source_crs)
    target = normalize_crs(target_crs)

    if converted.get("type") == "FeatureCollection":
        for feature in converted.get("features", []):
            convert_feature(feature, source, target)
    elif converted.get("type") == "Feature":
        convert_feature(converted, source, target)
    elif "type" in converted and "coordinates" in converted:
        convert_geometry(converted, source, target)
    else:
        raise ValueError("GeoJSON deve ser FeatureCollection, Feature ou Geometry.")

    converted["crs_info"] = {
        "source_crs": source,
        "target_crs": target,
    }
    return converted


def convert_feature(feature: dict[str, Any], source_crs: str, target_crs: str) -> None:
    geometry = feature.get("geometry")
    if geometry:
        convert_geometry(geometry, source_crs, target_crs)


def convert_geometry(geometry: dict[str, Any], source_crs: str, target_crs: str) -> None:
    geom_type = geometry.get("type")
    coordinates = geometry.get("coordinates")

    if geom_type == "GeometryCollection":
        for child in geometry.get("geometries", []):
            convert_geometry(child, source_crs, target_crs)
        return

    if coordinates is None:
        return

    geometry["coordinates"] = convert_coordinates(coordinates, source_crs, target_crs)


def convert_coordinates(coordinates: Any, source_crs: str, target_crs: str) -> Any:
    if is_position(coordinates):
        x, y = transform_point(float(coordinates[0]), float(coordinates[1]), source_crs, target_crs)
        if len(coordinates) > 2:
            return [x, y, *coordinates[2:]]
        return [x, y]

    return [convert_coordinates(child, source_crs, target_crs) for child in coordinates]


def is_position(value: Any) -> bool:
    return (
        isinstance(value, list)
        and len(value) >= 2
        and isinstance(value[0], (int, float))
        and isinstance(value[1], (int, float))
    )
