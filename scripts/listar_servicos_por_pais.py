from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ogc_locator.europa import discover_european_services, normalize_country_code


EUROPEAN_COUNTRY_CODES = [
    "at",
    "be",
    "bg",
    "ch",
    "cy",
    "cz",
    "de",
    "dk",
    "ee",
    "el",
    "es",
    "fi",
    "fr",
    "hr",
    "hu",
    "ie",
    "is",
    "it",
    "li",
    "lt",
    "lu",
    "lv",
    "mt",
    "nl",
    "no",
    "pl",
    "pt",
    "ro",
    "se",
    "si",
    "sk",
]

EUROPEAN_COUNTRIES = [
    ("all", "Todos os paises europeus"),
    ("at", "Austria"),
    ("be", "Belgium"),
    ("bg", "Bulgaria"),
    ("ch", "Switzerland"),
    ("cy", "Cyprus"),
    ("cz", "Czechia"),
    ("de", "Germany"),
    ("dk", "Denmark"),
    ("ee", "Estonia"),
    ("el", "Greece"),
    ("es", "Spain"),
    ("fi", "Finland"),
    ("fr", "France"),
    ("hr", "Croatia"),
    ("hu", "Hungary"),
    ("ie", "Ireland"),
    ("is", "Iceland"),
    ("it", "Italy"),
    ("li", "Liechtenstein"),
    ("lt", "Lithuania"),
    ("lu", "Luxembourg"),
    ("lv", "Latvia"),
    ("mt", "Malta"),
    ("nl", "Netherlands"),
    ("no", "Norway"),
    ("pl", "Poland"),
    ("pt", "Portugal"),
    ("ro", "Romania"),
    ("se", "Sweden"),
    ("si", "Slovenia"),
    ("sk", "Slovakia"),
]

DEFAULT_TERMS = [
    "OGC API",
    "WFS",
    "WMS",
    "WMTS",
    "INSPIRE",
    "cadastre",
    "buildings",
    "addresses",
    "hydrography",
    "transport",
    "elevation",
    "orthophoto",
    "land cover",
    "administrative units",
]

SERVICE_TYPES = ["OGC API", "WFS", "WMS", "WMTS", "ATOM", "Download", "Outro"]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Lista servicos geograficos por pais a partir de data.europa.eu."
    )
    parser.add_argument(
        "--country",
        action="append",
        required=True,
        help="Codigo ISO-2 do pais, nome simples, ou 'all'. Pode repetir. Ex: --country pt --country de",
    )
    parser.add_argument(
        "--q",
        "--term",
        action="append",
        dest="terms",
        help="Termo de pesquisa. Pode repetir. Se omitir, usa termos OGC/INSPIRE comuns.",
    )
    parser.add_argument("--limit", type=int, default=50, help="Maximo de datasets finais por pais.")
    parser.add_argument(
        "--per-term-limit",
        type=int,
        default=25,
        help="Maximo de resultados pedidos ao data.europa.eu por termo.",
    )
    parser.add_argument("--format", choices=("json", "csv"), default="csv", help="Formato de saida.")
    parser.add_argument("--output", help="Ficheiro de saida. Se omitir, escreve no terminal.")
    parser.add_argument(
        "--service-type",
        action="append",
        help="Filtra tipo de servico: OGC API, WFS, WMS, WMTS, ATOM, Download, Outro. Pode repetir.",
    )
    args = parser.parse_args()

    countries = expand_countries(args.country)
    terms = unique_values(args.terms or DEFAULT_TERMS)
    service_types = {value.lower() for value in args.service_type or []}
    payloads = []

    for country in countries:
        payload = discover_european_services(
            terms,
            limit=max(args.limit, args.per_term_limit),
            country_code=country,
        )
        payload["country_filter"] = country
        payload["results"] = payload["results"][: args.limit]
        payload["count"] = len(payload["results"])
        payloads.append(payload)

    rows = flatten_payloads(payloads, service_types)
    if args.format == "json":
        output = json.dumps(
            {
                "source": "data.europa.eu",
                "countries": countries,
                "terms": terms,
                "dataset_count": sum(payload["count"] for payload in payloads),
                "service_count": len(rows),
                "results": payloads,
            },
            ensure_ascii=False,
            indent=2,
        )
        write_text(args.output, output)
        return

    write_csv(args.output, rows)


def discover_rows(
    countries: Iterable[str],
    terms: Iterable[str] | None = None,
    limit: int = 50,
    per_term_limit: int = 25,
    service_types: Iterable[str] | None = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    expanded_countries = expand_countries(countries)
    search_terms = unique_values(terms or DEFAULT_TERMS)
    service_type_filter = {value.lower() for value in service_types or []}
    payloads = []

    for country in expanded_countries:
        payload = discover_european_services(
            search_terms,
            limit=max(limit, per_term_limit),
            country_code=country,
        )
        payload["country_filter"] = country
        payload["results"] = payload["results"][:limit]
        payload["count"] = len(payload["results"])
        payloads.append(payload)

    return flatten_payloads(payloads, service_type_filter), payloads


def expand_countries(values: Iterable[str]) -> list[str]:
    countries: list[str] = []
    for value in values:
        if value.strip().lower() == "all":
            countries.extend(EUROPEAN_COUNTRY_CODES)
            continue
        code = normalize_country_code(value)
        if code:
            countries.append(code)
    return unique_values(countries)


def unique_values(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for value in values:
        text = value.strip()
        key = text.lower()
        if text and key not in seen:
            seen.add(key)
            output.append(text)
    return output


def flatten_payloads(payloads: list[dict[str, object]], service_types: set[str]) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for payload in payloads:
        country_filter = str(payload.get("country_filter") or "")
        for dataset in payload.get("results", []):
            if not isinstance(dataset, dict):
                continue
            for distribution in dataset.get("distributions", []):
                if not isinstance(distribution, dict):
                    continue
                service_type = str(distribution.get("service_type") or "Outro")
                if service_types and service_type.lower() not in service_types:
                    continue
                urls = distribution.get("urls") or []
                for url in urls if isinstance(urls, list) else [urls]:
                    rows.append(
                        {
                            "country_filter": country_filter,
                            "dataset_country": dataset.get("country") or "",
                            "dataset_country_code": dataset.get("country_code") or "",
                            "catalog": dataset.get("catalog") or "",
                            "dataset_title": dataset.get("title") or "",
                            "dataset_description": dataset.get("description") or "",
                            "service_type": service_type,
                            "format": distribution.get("format") or "",
                            "distribution_title": distribution.get("title") or "",
                            "url": url,
                            "dataset_resource": dataset.get("resource") or "",
                        }
                    )
    return rows


def write_text(output_path: str | None, text: str) -> None:
    if output_path:
        Path(output_path).write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


def write_csv(output_path: str | None, rows: list[dict[str, object]]) -> None:
    fieldnames = [
        "country_filter",
        "dataset_country",
        "dataset_country_code",
        "catalog",
        "dataset_title",
        "dataset_description",
        "service_type",
        "format",
        "distribution_title",
        "url",
        "dataset_resource",
    ]
    if output_path:
        with Path(output_path).open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return

    writer = csv.DictWriter(sys.stdout, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
