from __future__ import annotations

import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .crs import crs_suggestions_to_dict, suggest_crs_for_area

USER_AGENT = "ogc-coordinate-locator/0.1"

def reverse_geocode(lon: float, lat: float, timeout: int = 15) -> dict[str, object] | None:
    query = urlencode(
        {
            "format": "jsonv2",
            "lon": f"{lon:.8f}",
            "lat": f"{lat:.8f}",
            "zoom": "18",
            "addressdetails": "1",
        }
    )
    request = Request(
        f"https://nominatim.openstreetmap.org/reverse?{query}",
        headers={"User-Agent": USER_AGENT},
    )

    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))

    if "error" in payload:
        return None

    return {
        "display_name": payload.get("display_name"),
        "type": payload.get("type"),
        "category": payload.get("category"),
        "address": payload.get("address", {}),
        "source": "nominatim",
    }


def search_place(query: str, timeout: int = 15) -> dict[str, object] | None:
    params = urlencode(
        {
            "format": "jsonv2",
            "q": query,
            "limit": "1",
            "addressdetails": "1",
        }
    )
    request = Request(
        f"https://nominatim.openstreetmap.org/search?{params}",
        headers={"User-Agent": USER_AGENT},
    )

    with urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))

    if not payload:
        return None

    item = payload[0]
    bbox = [float(value) for value in item.get("boundingbox", [])]
    if len(bbox) != 4:
        bbox = []

    suggested_crs = []
    if len(bbox) == 4:
        suggested_crs = crs_suggestions_to_dict(
            suggest_crs_for_area(bbox[2], bbox[0], bbox[3], bbox[1])
        )

    return {
        "display_name": item.get("display_name"),
        "lon": float(item["lon"]),
        "lat": float(item["lat"]),
        "bbox": {
            "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
            "values": [bbox[2], bbox[0], bbox[3], bbox[1]] if bbox else None,
            "order": "minLon,minLat,maxLon,maxLat",
        },
        "suggested_crs": suggested_crs,
        "address": item.get("address", {}),
        "source": "nominatim",
    }
