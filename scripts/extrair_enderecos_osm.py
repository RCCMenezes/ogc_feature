"""Descarrega e filtra uma quantidade exata de endereços válidos do OSM."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.descarregar_enderecos_osm import DEFAULT_OUTPUT_DIR, descarregar_enderecos


def texto(valor: object) -> str:
    return str(valor or "").strip()


def chave_endereco(feature: dict[str, object]) -> tuple[str, str, str, str]:
    propriedades = feature.get("properties") or {}
    return (
        texto(propriedades.get("addr:street")).casefold(),
        texto(propriedades.get("addr:housenumber")).casefold(),
        texto(propriedades.get("addr:postcode")),
        texto(propriedades.get("addr:city")).casefold(),
    )


def filtrar_enderecos(
    geojson: dict[str, object],
    cidade: str,
    codigos_postais: set[str] | None,
    limite: int,
) -> list[dict[str, object]]:
    resultado: list[dict[str, object]] = []
    encontrados: set[tuple[str, str, str, str]] = set()

    for feature in geojson.get("features") or []:
        propriedades = feature.get("properties") or {}
        rua = texto(propriedades.get("addr:street"))
        numero = texto(propriedades.get("addr:housenumber"))
        codigo_postal = texto(propriedades.get("addr:postcode"))
        cidade_osm = texto(propriedades.get("addr:city"))
        codigo_valido = (
            codigo_postal in codigos_postais
            if codigos_postais
            else len(codigo_postal) == 5 and codigo_postal.isdigit()
        )

        valido = (
            rua
            and numero
            and cidade_osm.casefold() == cidade.casefold()
            and codigo_valido
            and feature.get("geometry") is not None
        )
        if not valido:
            continue

        chave = chave_endereco(feature)
        if chave in encontrados:
            continue

        encontrados.add(chave)
        resultado.append(feature)
        if len(resultado) == limite:
            break

    return resultado


def obter_fonte(args: argparse.Namespace) -> Path:
    if args.source:
        return Path(args.source)

    return descarregar_enderecos(args.place, timeout=args.timeout, output_dir=args.output_dir)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Obtém uma quantidade exata de endereços OSM completos, válidos e únicos."
    )
    parser.add_argument("--place", default="Ulm, Deutschland", help="Local consultado no OSM.")
    parser.add_argument("--city", default="Ulm", help="Valor obrigatório de addr:city.")
    parser.add_argument("--limit", type=int, default=3000, help="Quantidade exata pretendida.")
    parser.add_argument(
        "--postcodes",
        nargs="+",
        default=[],
        help="Filtro opcional. Se omitido, aceita códigos postais alemães válidos.",
    )
    parser.add_argument("--source", help="GeoJSON OSM existente; evita um novo download.")
    parser.add_argument("--output", default="enderecos_ulm_3000.geojson")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    if args.limit < 1:
        parser.error("--limit deve ser maior que zero")

    fonte = obter_fonte(args)
    geojson = json.loads(fonte.read_text(encoding="utf-8-sig"))
    enderecos = filtrar_enderecos(geojson, args.city, set(args.postcodes), args.limit)

    if len(enderecos) < args.limit:
        raise RuntimeError(
            f"Foram encontrados apenas {len(enderecos)} endereços válidos; "
            f"eram pedidos {args.limit}."
        )

    destino = Path(args.output)
    destino.parent.mkdir(parents=True, exist_ok=True)
    resultado = {
        "type": "FeatureCollection",
        "name": f"{args.city.lower()}_osm_addresses_{args.limit}_validos",
        "crs": geojson.get("crs"),
        "validation": {
            "source": "OpenStreetMap via Overpass API",
            "required_fields": [
                "addr:street",
                "addr:housenumber",
                "addr:postcode",
                "addr:city",
            ],
            "city": args.city,
            "accepted_postcodes": sorted(
                {
                    texto(feature["properties"].get("addr:postcode"))
                    for feature in enderecos
                }
            ),
            "duplicates_removed": True,
            "feature_count": len(enderecos),
        },
        "features": enderecos,
    }
    destino.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"{len(enderecos)} endereços válidos -> {destino.resolve()}")


if __name__ == "__main__":
    main()
