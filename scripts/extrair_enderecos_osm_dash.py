"""Interface Dash para extrair endereços OSM completos e únicos."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dash import Dash, Input, Output, State, dash_table, dcc, html, no_update

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.descarregar_enderecos_osm import descarregar_enderecos
from scripts.extrair_enderecos_osm import filtrar_enderecos


COLORS = {
    "background": "#eef2f5",
    "panel": "#ffffff",
    "ink": "#17212b",
    "muted": "#617080",
    "accent": "#087f5b",
    "accent_dark": "#066649",
    "border": "#d9e1e7",
}


def build_app() -> Dash:
    app = Dash(__name__, title="Endereços")
    app.layout = html.Main(
        style={
            "minHeight": "100vh",
            "background": COLORS["background"],
            "fontFamily": "Arial, sans-serif",
            "color": COLORS["ink"],
            "padding": "28px",
        },
                children=[
                    dcc.Store(id="output-file"),
                    dcc.Download(id="download"),
                    html.Div(
                        style={"maxWidth": "1180px", "margin": "0 auto"},
                        children=[
                    html.H1("Extrair endereços válidos", style={"margin": "0 0 6px"}),
                    html.P(
                        "Obtém endereços com rua, porta, código postal, cidade e geometria; remove duplicados.",
                        style={"color": COLORS["muted"], "marginTop": "0"},
                    ),
                    html.Div(
                        style={
                            "display": "grid",
                            "gridTemplateColumns": "340px minmax(0, 1fr)",
                            "gap": "22px",
                            "alignItems": "start",
                        },
                        children=[
                            controls(),
                            results(),
                        ],
                    ),
                ],
            ),
        ],
    )

    @app.callback(
        Output("status", "children"),
        Output("status", "style"),
        Output("preview", "data"),
        Output("summary", "children"),
        Output("output-file", "data"),
        Output("download-button", "disabled"),
        Input("run-button", "n_clicks"),
        State("place", "value"),
        State("city", "value"),
        State("limit", "value"),
        State("timeout", "value"),
        prevent_initial_call=True,
    )
    def run_extraction(
        _clicks: int,
        place: str,
        city: str,
        limit: int,
        timeout: int,
    ):
        try:
            place = (place or "").strip()
            city = (city or "").strip()
            limit = int(limit or 0)
            timeout = int(timeout or 180)
            if not place or not city:
                raise ValueError("Preencha o local e a cidade.")
            if limit < 1:
                raise ValueError("A quantidade deve ser maior que zero.")

            source = descarregar_enderecos(place, timeout=timeout)
            geojson = json.loads(source.read_text(encoding="utf-8-sig"))
            addresses = filtrar_enderecos(geojson, city, None, limit)
            if len(addresses) < limit:
                raise ValueError(
                    f"Encontrados {len(addresses)} endereços válidos; foram pedidos {limit}."
                )

            postcodes = sorted(
                {
                    str(feature["properties"]["addr:postcode"]).strip()
                    for feature in addresses
                }
            )
            output = {
                "type": "FeatureCollection",
                "name": f"{city.lower()}_osm_addresses_{limit}_validos",
                "crs": geojson.get("crs"),
                "validation": {
                    "source": "OpenStreetMap via Overpass API",
                    "required_fields": [
                        "addr:street",
                        "addr:housenumber",
                        "addr:postcode",
                        "addr:city",
                    ],
                    "city": city,
                    "accepted_postcodes": postcodes,
                    "duplicates_removed": True,
                    "feature_count": len(addresses),
                },
                "features": addresses,
            }
            destination = source.parent / f"addresses_{limit}_validos.geojson"
            destination.write_text(
                json.dumps(output, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            preview = [preview_row(feature) for feature in addresses[:50]]
            success_style = status_style("#e7f5ef", COLORS["accent"])
            summary = (
                f"{len(addresses)} endereços completos e únicos · "
                f"{len(postcodes)} códigos postais · prévia dos primeiros {len(preview)}"
            )
            return (
                "Extração concluída.",
                success_style,
                preview,
                summary,
                str(destination.resolve()),
                False,
            )
        except Exception as exc:
            error_style = status_style("#fff0f0", "#b42318")
            return f"Erro: {exc}", error_style, [], "", None, True

    @app.callback(
        Output("download", "data"),
        Input("download-button", "n_clicks"),
        State("output-file", "data"),
        prevent_initial_call=True,
    )
    def download_file(_clicks: int, filename: str | None):
        if not filename or not Path(filename).is_file():
            return no_update
        return dcc.send_file(filename)

    return app


def controls() -> html.Section:
    input_style = {
        "width": "100%",
        "boxSizing": "border-box",
        "padding": "10px",
        "border": f"1px solid {COLORS['border']}",
        "borderRadius": "7px",
        "marginTop": "5px",
    }
    return html.Section(
        style=panel_style(),
        children=[
            html.H2("Parâmetros", style={"marginTop": "0"}),
            field("Local pesquisado", dcc.Input(id="place", value="Ulm, Deutschland", style=input_style)),
            field("Cidade obrigatória", dcc.Input(id="city", value="Ulm", style=input_style)),
            field(
                "Quantidade",
                dcc.Input(id="limit", type="number", min=1, step=1, value=3000, style=input_style),
            ),
            field(
                "Timeout (segundos)",
                dcc.Input(id="timeout", type="number", min=30, value=180, style=input_style),
            ),
            html.Button(
                "Procurar endereços",
                id="run-button",
                n_clicks=0,
                style={
                    "width": "100%",
                    "padding": "12px",
                    "marginTop": "10px",
                    "border": "0",
                    "borderRadius": "7px",
                    "background": COLORS["accent"],
                    "color": "white",
                    "fontWeight": "700",
                    "cursor": "pointer",
                },
            ),
            dcc.Loading(
                html.Div(
                    id="status",
                    children="Pronto para iniciar.",
                    style=status_style("#f5f7f8", COLORS["muted"]),
                ),
                type="circle",
            ),
        ],
    )


def results() -> html.Section:
    return html.Section(
        style=panel_style(),
        children=[
            html.Div(
                style={"display": "flex", "justifyContent": "space-between", "gap": "12px"},
                children=[
                    html.Div(
                        [
                            html.H2("Resultados", style={"margin": "0 0 5px"}),
                            html.P(id="summary", style={"color": COLORS["muted"], "margin": "0"}),
                        ]
                    ),
                    html.Button(
                        "Descarregar GeoJSON",
                        id="download-button",
                        disabled=True,
                        style={
                            "padding": "10px 14px",
                            "borderRadius": "7px",
                            "border": f"1px solid {COLORS['accent']}",
                            "background": "white",
                            "color": COLORS["accent_dark"],
                            "fontWeight": "700",
                        },
                    ),
                ],
            ),
            dash_table.DataTable(
                id="preview",
                columns=[
                    {"name": "Rua", "id": "street"},
                    {"name": "Porta", "id": "number"},
                    {"name": "Código postal", "id": "postcode"},
                    {"name": "Cidade", "id": "city"},
                    {"name": "ID", "id": "osm_id"},
                ],
                data=[],
                page_size=15,
                sort_action="native",
                filter_action="native",
                style_table={"overflowX": "auto", "marginTop": "22px"},
                style_cell={
                    "fontFamily": "Arial, sans-serif",
                    "fontSize": "13px",
                    "padding": "9px",
                    "textAlign": "left",
                    "border": f"1px solid {COLORS['border']}",
                },
                style_header={"fontWeight": "700", "background": "#f5f7f8"},
            ),
        ],
    )


def preview_row(feature: dict[str, object]) -> dict[str, object]:
    properties = feature.get("properties") or {}
    return {
        "street": properties.get("addr:street"),
        "number": properties.get("addr:housenumber"),
        "postcode": properties.get("addr:postcode"),
        "city": properties.get("addr:city"),
        "osm_id": properties.get("@osm_id"),
    }


def field(label: str, control: object) -> html.Label:
    return html.Label(
        [label, control],
        style={"display": "block", "fontWeight": "600", "marginBottom": "15px"},
    )


def panel_style() -> dict[str, str]:
    return {
        "background": COLORS["panel"],
        "border": f"1px solid {COLORS['border']}",
        "borderRadius": "12px",
        "padding": "22px",
        "boxShadow": "0 4px 16px rgba(31, 45, 61, 0.06)",
    }


def status_style(background: str, color: str) -> dict[str, str]:
    return {
        "background": background,
        "color": color,
        "borderRadius": "7px",
        "padding": "11px",
        "marginTop": "15px",
        "fontWeight": "600",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Interface Dash para extrair endereços OSM.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8053)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    build_app().run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
