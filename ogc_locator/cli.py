from __future__ import annotations

import argparse
import json

from .locator import locate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deteta CRS, converte coordenadas e procura o lugar.")
    parser.add_argument("--x", type=float, required=True, help="Longitude ou coordenada plana X/Easting.")
    parser.add_argument("--y", type=float, required=True, help="Latitude ou coordenada plana Y/Northing.")
    parser.add_argument("--source-crs", help="CRS de origem, por exemplo EPSG:4326, EPSG:3763 ou OGC:CRS84.")
    parser.add_argument("--target-crs", default="EPSG:4326", help="CRS de destino. Por defeito: EPSG:4326.")
    parser.add_argument("--context", help="Pais, cidade ou zona para ajudar a inferir o CRS.")
    parser.add_argument("--ogc-base", help="Base URL de um servico OGC API Features.")
    parser.add_argument("--collection", help="ID da colecao OGC API Features a consultar.")
    parser.add_argument("--no-geocode", action="store_true", help="Nao fazer reverse geocoding externo.")
    parser.add_argument("--limit", type=int, default=5, help="Numero maximo de features OGC a devolver.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    result = locate(
        x=args.x,
        y=args.y,
        source_crs=args.source_crs,
        target_crs=args.target_crs,
        context=args.context,
        geocode=not args.no_geocode,
        ogc_base=args.ogc_base,
        collection=args.collection,
        limit=args.limit,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
