"""Ponto de entrada simples para as ferramentas deste projeto."""

from __future__ import annotations

import sys
from collections.abc import Callable


AJUDA = """\
Uso simples:
  python script.py                         Abre a aplicação principal
  python script.py servicos               Pesquisa serviços geográficos
  python script.py enderecos               Extrai endereços válidos do OSM
  python script.py localizar --x X --y Y  Localiza ou converte coordenadas

Opções úteis:
  python script.py --help
  python script.py servicos --help
  python script.py enderecos --help
  python script.py localizar --help

Endereços das interfaces:
  principal: http://127.0.0.1:8000
  serviços:  http://127.0.0.1:8051
  endereços: http://127.0.0.1:8053
"""


def executar(main: Callable[[], None], argumentos: list[str]) -> None:
    """Executa uma ferramenta existente com os argumentos recebidos."""
    sys.argv = [sys.argv[0], *argumentos]
    main()


def main() -> None:
    argumentos = sys.argv[1:]

    if argumentos and argumentos[0] in {"-h", "--help", "ajuda"}:
        print(AJUDA)
        return

    comando = argumentos[0].lower() if argumentos else "principal"
    restantes = argumentos[1:] if argumentos else []

    if comando in {"principal", "web", "inicio"}:
        from ogc_locator.web import main as web_main

        executar(web_main, restantes)
        return

    if comando in {"servicos", "serviços"}:
        from scripts.listar_servicos_dash import main as servicos_main

        executar(servicos_main, restantes)
        return

    if comando in {"enderecos", "endereços"}:
        from scripts.extrair_enderecos_osm_dash import main as enderecos_main

        executar(enderecos_main, restantes)
        return

    if comando in {"localizar", "coordenadas"}:
        from ogc_locator.cli import main as localizar_main

        executar(localizar_main, restantes)
        return

    print(f"Comando desconhecido: {comando}\n", file=sys.stderr)
    print(AJUDA, file=sys.stderr)
    raise SystemExit(2)


if __name__ == "__main__":
    main()
