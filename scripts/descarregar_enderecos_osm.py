"""Descarrega endereços do OpenStreetMap através da Overpass API."""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ogc_locator.geocode import search_place


OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.openstreetmap.ru/api/interpreter",
]
USER_AGENT = "ogc-coordinate-locator/0.1"
SELECTOR = 'node["addr:housenumber"]({bbox});way["addr:housenumber"]({bbox});'
DEFAULT_OUTPUT_DIR = Path.cwd() / "enderecos_osm"


def descarregar_enderecos(place: str, timeout: int = 90, output_dir: str | Path | None = None) -> Path:
    """Grava os endereços do local num GeoJSON e devolve o caminho do ficheiro."""
    bbox, place_name = resolve_bbox(place)
    payload = query_overpass(bbox, timeout=timeout)
    geojson = overpass_to_geojson(payload)

    target_dir = Path(output_dir or DEFAULT_OUTPUT_DIR) / slugify(place_name)
    target_dir.mkdir(parents=True, exist_ok=True)
    output_path = target_dir / "addresses.geojson"
    output_path.write_text(json.dumps(geojson, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def resolve_bbox(place: str) -> tuple[list[float], str]:
    result = search_place(place)
    if not result or not result.get("bbox") or not result["bbox"].get("values"):
        raise ValueError(f"Nao foi possivel obter bbox para {place!r}.")
    return [float(value) for value in result["bbox"]["values"]], str(result.get("display_name") or place)


def query_overpass(bbox: list[float], timeout: int) -> dict[str, object]:
    min_lon, min_lat, max_lon, max_lat = bbox
    overpass_bbox = f"{min_lat},{min_lon},{max_lat},{max_lon}"
    query = f"""
    [out:json][timeout:{timeout}];
    (
      {SELECTOR.format(bbox=overpass_bbox)}
    );
    out body;
    >;
    out skel qt;
    """
    last_error: Exception | None = None
    for index, endpoint in enumerate(OVERPASS_URLS):
        request = Request(
            endpoint,
            data=urlencode({"data": query}).encode("utf-8"),
            headers={"User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded"},
        )
        try:
            with urlopen(request, timeout=timeout + 30) as response:
                return json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError) as exc:
            last_error = exc
            if isinstance(exc, HTTPError) and exc.code == 429:
                time.sleep(2 + index)
    raise RuntimeError(f"Overpass indisponivel: {last_error}")


def overpass_to_geojson(payload: dict[str, object]) -> dict[str, object]:
    elements = payload.get("elements") or []
    nodes: dict[int, tuple[float, float]] = {}
    for element in elements:
        if isinstance(element, dict) and element.get("type") == "node" and "lat" in element and "lon" in element:
            nodes[int(element["id"])] = (float(element["lon"]), float(element["lat"]))

    features = []
    for element in elements:
        if not isinstance(element, dict):
            continue
        tags = element.get("tags")
        if not isinstance(tags, dict):
            continue
        geometry = element_geometry(element, nodes)
        if geometry is None:
            continue
        properties = {str(key): value for key, value in tags.items()}
        properties["@osm_type"] = element.get("type")
        properties["@osm_id"] = element.get("id")
        features.append({"type": "Feature", "properties": properties, "geometry": geometry})

    return {
        "type": "FeatureCollection",
        "name": "osm_addresses",
        "crs": {"type": "name", "properties": {"name": "EPSG:4326"}},
        "features": features,
    }


def element_geometry(
    element: dict[str, object],
    nodes: dict[int, tuple[float, float]],
) -> dict[str, object] | None:
    if element.get("type") == "node" and "lat" in element and "lon" in element:
        return {"type": "Point", "coordinates": [float(element["lon"]), float(element["lat"])]}

    refs = element.get("nodes")
    if element.get("type") != "way" or not isinstance(refs, list):
        return None
    coords = [nodes[int(ref)] for ref in refs if int(ref) in nodes]
    if len(coords) < 2:
        return None

    is_closed = len(coords) >= 4 and coords[0] == coords[-1]
    if is_closed and "building" in element.get("tags", {}):
        return {"type": "Polygon", "coordinates": [[list(coord) for coord in coords]]}
    return {"type": "LineString", "coordinates": [list(coord) for coord in coords]}


def slugify(value: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return text[:80] or "local"
