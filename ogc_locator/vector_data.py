from __future__ import annotations

from pathlib import Path


DRIVERS_BY_EXTENSION = {
    ".gpkg": "GPKG",
    ".shp": "ESRI Shapefile",
    ".geojson": "GeoJSON",
    ".json": "GeoJSON",
    ".kml": "KML",
    ".gml": "GML",
}


def convert_vector_file(
    input_path: str,
    output_path: str,
    target_crs: str,
    source_crs: str | None = None,
    layer: str | None = None,
    output_layer: str | None = None,
    preview_limit: int = 500,
) -> dict[str, object]:
    try:
        import geopandas as gpd
    except ImportError as exc:
        raise RuntimeError("Instale geopandas/fiona/pyogrio para converter ficheiros vetoriais.") from exc

    src = Path(input_path).expanduser().resolve()
    dst = Path(output_path).expanduser().resolve()
    if not src.exists():
        raise ValueError(f"Ficheiro de entrada nao existe: {src}")

    read_kwargs = {}
    if layer:
        read_kwargs["layer"] = layer

    read_path = f"zip://{src}" if src.suffix.lower() == ".zip" else src
    data = gpd.read_file(read_path, **read_kwargs)
    original_crs = str(data.crs) if data.crs else None

    if source_crs:
        data = data.set_crs(source_crs, allow_override=True)
    elif data.crs is None:
        raise ValueError("O ficheiro nao declara CRS. Indique source_crs.")

    converted = data.to_crs(target_crs)
    before_preview = json_preview(data.to_crs("EPSG:4326"), preview_limit)
    after_preview = json_preview(converted.to_crs("EPSG:4326"), preview_limit)
    dst.parent.mkdir(parents=True, exist_ok=True)

    driver = driver_for_output(dst)
    write_kwargs = {"driver": driver}
    if output_layer and driver == "GPKG":
        write_kwargs["layer"] = output_layer

    converted.to_file(dst, **write_kwargs)

    bounds = converted.total_bounds.tolist()
    return {
        "input_path": str(src),
        "output_path": str(dst),
        "input_crs": original_crs,
        "source_crs_used": str(data.crs),
        "target_crs": str(converted.crs),
        "feature_count": int(len(converted)),
        "bounds": {
            "minx": bounds[0],
            "miny": bounds[1],
            "maxx": bounds[2],
            "maxy": bounds[3],
        },
        "driver": driver,
        "preview": {
            "before": before_preview,
            "after": after_preview,
        },
    }


def driver_for_output(path: Path) -> str:
    suffix = path.suffix.lower()
    driver = DRIVERS_BY_EXTENSION.get(suffix)
    if not driver:
        supported = ", ".join(sorted(DRIVERS_BY_EXTENSION))
        raise ValueError(f"Formato de saida nao suportado '{suffix}'. Use: {supported}")
    return driver


def json_preview(data, limit: int) -> dict[str, object]:
    sample = data.head(limit)
    return {
        "type": "FeatureCollection",
        "features": sample.__geo_interface__.get("features", []),
    }
