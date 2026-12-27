from __future__ import annotations

import json
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from .geocode import USER_AGENT


SEARCH_URL = "https://data.europa.eu/api/hub/search/search"
FILE_EXTENSIONS = (".zip", ".geojson", ".gpkg", ".gml", ".shp")


def discover_european_services(
    terms: list[str],
    limit: int = 10,
    country_code: str | None = None,
) -> dict[str, object]:
    seen: set[str] = set()
    results: list[dict[str, object]] = []
    skipped_country = 0
    expected_country = normalize_country_code(country_code)

    for term in terms:
        if not term:
            continue
        for item in search_data_europa(term, limit=limit):
            key = item.get("resource") or item.get("id") or item.get("title")
            if not key or str(key) in seen:
                continue
            normalized = normalize_dataset(item)
            if expected_country and not dataset_matches_country(normalized, expected_country):
                skipped_country += 1
                continue
            if normalized["distributions"]:
                seen.add(str(key))
                results.append(normalized)

    return {
        "source": "data.europa.eu",
        "terms": terms,
        "country_filter": expected_country,
        "skipped_country": skipped_country,
        "count": len(results),
        "results": results[:limit],
    }


def search_data_europa(query: str, limit: int = 10) -> list[dict[str, object]]:
    url = f"{SEARCH_URL}?{urlencode({'page': '0', 'limit': str(limit), 'q': query})}"
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload.get("result", {}).get("results", [])


def normalize_dataset(item: dict[str, object]) -> dict[str, object]:
    title = localized_text(item.get("title")) or item.get("id") or "sem titulo"
    description = localized_text(item.get("description"))
    country = item.get("country", {})
    catalog = item.get("catalog", {})
    distributions = [
        normalize_distribution(distribution)
        for distribution in item.get("distributions", [])
        if isinstance(distribution, dict)
    ]
    distributions = [distribution for distribution in distributions if distribution["urls"]]

    return {
        "id": item.get("id"),
        "resource": item.get("resource"),
        "title": title,
        "description": description,
        "country": country.get("label") if isinstance(country, dict) else None,
        "country_code": normalize_country_code(country.get("id") if isinstance(country, dict) else None),
        "catalog": catalog.get("title", {}).get("de")
        or catalog.get("title", {}).get("en")
        or catalog.get("id")
        if isinstance(catalog, dict)
        else None,
        "distributions": distributions,
    }


def normalize_distribution(distribution: dict[str, object]) -> dict[str, object]:
    urls = list_values(distribution.get("access_url")) + list_values(distribution.get("download_url"))
    format_info = distribution.get("format", {})
    format_label = format_info.get("label") if isinstance(format_info, dict) else str(format_info or "")
    title = localized_text(distribution.get("title")) or localized_text(distribution.get("description"))
    service_type = classify_distribution(urls, format_label)

    return {
        "title": title,
        "format": format_label,
        "service_type": service_type,
        "urls": urls,
    }


def classify_distribution(urls: list[str], format_label: str | None) -> str:
    text = " ".join(urls + [format_label or ""]).lower()
    if "ogc api" in text or "ogcapi" in (format_label or "").lower() or "/collections" in text:
        return "OGC API"
    if "service=wfs" in text or "wfs" in text:
        return "WFS"
    if "service=wms" in text or "wms" in text:
        return "WMS"
    if "service=wmts" in text or "wmts" in text:
        return "WMTS"
    if any(urlparse(url).path.lower().endswith(FILE_EXTENSIONS) for url in urls):
        return "Download"
    if "atom" in text:
        return "ATOM"
    if any(token in text for token in ("geojson", "gml", "gpkg", "shp", "zip")):
        return "Download"
    return "Outro"


def localized_text(value: object) -> str | None:
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return None
    for key in ("pt", "en", "de", "fr", "es"):
        if value.get(key):
            return str(value[key])
    for text in value.values():
        if text:
            return str(text)
    return None


def list_values(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(item) for item in value if item]
    return [str(value)]


def normalize_country_code(value: object) -> str | None:
    if not value:
        return None
    text = str(value).strip().lower()
    if not text:
        return None
    aliases = {
        "portugal": "pt",
        "deutschland": "de",
        "germany": "de",
        "france": "fr",
        "franca": "fr",
        "frança": "fr",
        "spain": "es",
        "espanha": "es",
        "italy": "it",
        "italia": "it",
        "itália": "it",
        "poland": "pl",
        "polonia": "pl",
        "polónia": "pl",
        "austria": "at",
        "áustria": "at",
    }
    return aliases.get(text, text[:2] if len(text) == 2 else text)


def dataset_matches_country(dataset: dict[str, object], expected_country: str) -> bool:
    return normalize_country_code(dataset.get("country_code")) == expected_country
