from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dash import Dash, Input, Output, State, callback_context, dash_table, dcc, html, no_update

from ogc_locator.ogc import inspect_service_capabilities, list_collections
from scripts.listar_servicos_por_pais import (
    DEFAULT_TERMS,
    EUROPEAN_COUNTRIES,
    SERVICE_TYPES,
    discover_rows,
    expand_countries,
    unique_values,
)


TABLE_COLUMNS = [
    {"name": "Pais filtro", "id": "country_filter"},
    {"name": "Pais dataset", "id": "dataset_country"},
    {"name": "Codigo", "id": "dataset_country_code"},
    {"name": "Catalogo", "id": "catalog"},
    {"name": "Dataset", "id": "dataset_title"},
    {"name": "Tipo", "id": "service_type"},
    {"name": "Formato", "id": "format"},
    {"name": "URL", "id": "url"},
    {"name": "Teste", "id": "validation_status"},
    {"name": "Camadas", "id": "layers_link"},
    {"name": "Recurso", "id": "dataset_resource"},
]


DISPLAY_LABELS = {
    "OGC API": "API geoespacial",
}


def display_label(value: str) -> str:
    return DISPLAY_LABELS.get(value, value)


def build_app() -> Dash:
    app = Dash(__name__, title="Servicos por pais")
    app.layout = html.Main(
        className="page",
        children=[
            html.Section(
                className="sidebar",
                children=[
                    html.Div(
                        className="brand",
                        children=[
                            html.P("data.europa.eu"),
                            html.H1("Servicos por pais"),
                        ],
                    ),
                    html.Label(
                        [
                            "Pais",
                            dcc.Dropdown(
                                id="country",
                                options=[
                                    {"label": f"{name} ({code})", "value": code}
                                    for code, name in EUROPEAN_COUNTRIES
                                ],
                                value=["pt"],
                                multi=True,
                                searchable=True,
                                clearable=False,
                            ),
                        ]
                    ),
                    html.Label(
                        [
                            "Termos de pesquisa",
                            dcc.Dropdown(
                                id="terms",
                                options=[{"label": display_label(value), "value": value} for value in DEFAULT_TERMS],
                                value=DEFAULT_TERMS,
                                multi=True,
                                searchable=True,
                                clearable=True,
                                placeholder="Escolha termos",
                            ),
                        ]
                    ),
                    html.Label(
                        [
                            "Termos adicionais",
                            dcc.Input(
                                id="extra-terms",
                                type="text",
                                placeholder="Ex: parcels, geology, Porto",
                            ),
                        ]
                    ),
                    html.Label(
                        [
                            "Tipos de servico",
                            dcc.Dropdown(
                                id="service-types",
                                options=[{"label": display_label(value), "value": value} for value in SERVICE_TYPES],
                                value=[],
                                multi=True,
                                searchable=True,
                                placeholder="Todos",
                            ),
                        ]
                    ),
                    html.Div(
                        className="number-grid",
                        children=[
                            html.Label(["Datasets por pais", dcc.Input(id="limit", type="number", min=1, max=5000, value=50)]),
                            html.Label(["Resultados por termo", dcc.Input(id="per-term-limit", type="number", min=1, max=5000, value=25)]),
                        ],
                    ),
                    html.P(
                        "Datasets por pais limita o resultado final. Resultados por termo controla a profundidade da pesquisa no data.europa.eu.",
                        className="hint",
                    ),
                    html.Button("Pesquisar", id="search", n_clicks=0, className="primary"),
                    html.Button("Exportar CSV", id="download-csv", n_clicks=0, className="secondary"),
                    dcc.Download(id="download"),
                    dcc.Loading(
                        html.Div(id="status", className="status"),
                        type="circle",
                        color="#0f766e",
                    ),
                ],
            ),
            html.Section(
                className="content",
                children=[
                    html.Div(
                        className="summary",
                        children=[
                            html.Div([html.Span("Servicos"), html.Strong(id="service-count", children="0")]),
                            html.Div([html.Span("Paises"), html.Strong(id="country-count", children="0")]),
                            html.Div([html.Span("Datasets"), html.Strong(id="dataset-count", children="0")]),
                        ],
                    ),
                    dcc.Loading(
                        id="table-loading",
                        type="circle",
                        color="#0f766e",
                        children=dash_table.DataTable(
                            id="results",
                            columns=TABLE_COLUMNS,
                            data=[],
                            active_cell=None,
                            page_size=20,
                            filter_action="native",
                            sort_action="native",
                            sort_mode="multi",
                            export_format="csv",
                            style_table={"overflowX": "auto", "height": "calc(100vh - 170px)", "overflowY": "auto"},
                            style_cell={
                                "fontFamily": "Arial, sans-serif",
                                "fontSize": 12,
                                "padding": "7px",
                                "textAlign": "left",
                                "maxWidth": 420,
                                "whiteSpace": "normal",
                            },
                            style_header={
                                "backgroundColor": "#f1f5f9",
                                "fontWeight": "700",
                                "borderBottom": "1px solid #cbd5e1",
                            },
                            style_data_conditional=[
                                {
                                    "if": {"filter_query": "{validation_status} = OK", "column_id": "validation_status"},
                                    "color": "#0f766e",
                                    "fontWeight": "800",
                                },
                                {
                                    "if": {"filter_query": "{validation_status} = Erro", "column_id": "validation_status"},
                                    "color": "#b91c1c",
                                    "fontWeight": "800",
                                },
                                {
                                    "if": {"filter_query": "{layers_link} = 'Ver camadas'", "column_id": "layers_link"},
                                    "color": "#0f4f49",
                                    "fontWeight": "800",
                                    "textDecoration": "underline",
                                    "cursor": "pointer",
                                },
                            ],
                        ),
                    ),
                    html.Div(
                        id="service-modal",
                        className="modal is-hidden",
                        children=[
                            html.Div(
                                className="modal-card",
                                children=[
                                    html.Div(
                                        className="modal-head",
                                        children=[
                                            html.H2("Conteudo do servico"),
                                            html.Button("Fechar", id="close-service-modal", n_clicks=0, className="secondary"),
                                        ],
                                    ),
                                    dcc.Loading(html.Div(id="service-modal-body"), type="circle", color="#0f766e"),
                                ],
                            )
                        ],
                    ),
                    dcc.Store(id="rows-store", data=[]),
                    dcc.Store(id="payload-store", data=[]),
                ],
            ),
        ],
    )

    app.index_string = INDEX
    register_callbacks(app)
    return app


def register_callbacks(app: Dash) -> None:
    @app.callback(
        Output("results", "data"),
        Output("rows-store", "data"),
        Output("payload-store", "data"),
        Output("status", "children"),
        Output("service-count", "children"),
        Output("country-count", "children"),
        Output("dataset-count", "children"),
        Input("search", "n_clicks"),
        State("country", "value"),
        State("terms", "value"),
        State("extra-terms", "value"),
        State("service-types", "value"),
        State("limit", "value"),
        State("per-term-limit", "value"),
        prevent_initial_call=True,
    )
    def search_services(_n_clicks, countries, selected_terms, extra_terms, service_types, limit, per_term_limit):
        selected_countries = countries or []
        terms = terms_from_values(selected_terms, extra_terms)
        if not selected_countries:
            return [], [], [], "Escolha pelo menos um pais.", "0", "0", "0"
        if not terms:
            return [], [], [], "Indique pelo menos um termo.", "0", "0", "0"

        rows, payloads = discover_rows(
            selected_countries,
            terms=terms,
            limit=int(limit or 50),
            per_term_limit=int(per_term_limit or 25),
            service_types=service_types or [],
        )
        rows = [validate_service_row(row) for row in rows]
        expanded = expand_countries(selected_countries)
        dataset_count = sum(int(payload.get("count") or 0) for payload in payloads)
        skipped = sum(int(payload.get("skipped_country") or 0) for payload in payloads)
        ok_count = sum(1 for row in rows if row.get("validation_status") == "OK")
        status = f"{len(rows)} servico(s), {ok_count} URL(s) validada(s), {dataset_count} dataset(s), {len(expanded)} pais(es)."
        if skipped:
            status += f" {skipped} resultado(s) de outros paises foram ocultados."
        return rows, rows, payloads, status, str(len(rows)), str(len(expanded)), str(dataset_count)

    @app.callback(
        Output("download", "data"),
        Input("download-csv", "n_clicks"),
        State("rows-store", "data"),
        prevent_initial_call=True,
    )
    def download_csv(_n_clicks, rows):
        if not rows:
            return no_update
        buffer = io.StringIO()
        fieldnames = [column["id"] for column in TABLE_COLUMNS]
        buffer.write(",".join(fieldnames) + "\n")
        for row in rows:
            buffer.write(",".join(csv_value(row.get(field, "")) for field in fieldnames) + "\n")
        return {"content": buffer.getvalue(), "filename": "servicos_por_pais.csv", "type": "text/csv"}

    @app.callback(
        Output("service-modal", "className"),
        Output("service-modal-body", "children"),
        Input("results", "active_cell"),
        Input("close-service-modal", "n_clicks"),
        State("results", "derived_virtual_data"),
        State("results", "data"),
        prevent_initial_call=True,
    )
    def inspect_clicked_service(active_cell, _close_clicks, visible_rows, all_rows):
        trigger = callback_context.triggered[0]["prop_id"] if callback_context.triggered else ""
        if trigger.startswith("close-service-modal"):
            return "modal is-hidden", ""
        if not active_cell:
            return no_update, no_update
        if active_cell.get("column_id") != "layers_link":
            return no_update, no_update

        rows = visible_rows if visible_rows is not None else all_rows
        row_index = active_cell.get("row")
        if row_index is None or row_index >= len(rows):
            return no_update, no_update
        row = rows[row_index]
        url = str(row.get("url") or "").strip()
        if not url:
            return "modal", modal_error("Linha sem URL.")
        if row.get("validation_status") != "OK":
            return "modal", modal_error(str(row.get("validation_error") or "URL ainda nao validada."))

        return "modal", inspect_service_markup(row, url)


def terms_from_values(selected_terms: list[str] | None, extra_terms: str | None) -> list[str]:
    return unique_values([*(selected_terms or []), *terms_from_text(extra_terms)])


def terms_from_text(value: str | None) -> list[str]:
    if not value:
        return []
    raw_terms = []
    for line in value.replace(";", "\n").splitlines():
        raw_terms.extend(part.strip() for part in line.split(","))
    return unique_values(raw_terms)


def csv_value(value: object) -> str:
    text = str(value or "").replace('"', '""')
    if any(char in text for char in [",", "\n", '"']):
        return f'"{text}"'
    return text


def validate_service_row(row: dict[str, object]) -> dict[str, object]:
    output = dict(row)
    url = str(output.get("url") or "").strip()
    if not url:
        output["validation_status"] = "Sem URL"
        output["layers_link"] = ""
        output["validation_error"] = "Linha sem URL."
        return output

    if output.get("service_type") == "Download":
        output["validation_status"] = "Ficheiro"
        output["layers_link"] = ""
        output["validation_error"] = "Ficheiro para descarregar, sem camadas para listar."
        return output

    try:
        inspection = inspect_service_payload(output, url)
        output["_inspection"] = inspection
        output["validation_status"] = "OK"
        output["layers_link"] = "Ver camadas"
        output["validation_error"] = ""
        output["resource_count"] = inspection.get("resource_count", 0)
    except Exception as exc:
        output["validation_status"] = "Erro"
        output["layers_link"] = ""
        output["validation_error"] = str(exc)
        output["resource_count"] = 0
    return output


def inspect_service_payload(row: dict[str, object], url: str) -> dict[str, object]:
    service_type = str(row.get("service_type") or "")
    title = str(row.get("dataset_title") or row.get("distribution_title") or "Servico")

    if service_type == "OGC API" or "/collections" in url.lower():
        base_url = normalize_ogc_api_base(url)
        payload = list_collections(base_url)
        resources = [
            {
                "name": item.get("id"),
                "title": item.get("title"),
                "description": item.get("description"),
                "crs": item.get("crs") or [],
            }
            for item in payload.get("collections", [])
            if isinstance(item, dict)
        ]
        return {
            "title": title,
            "url": url,
            "status": "OK",
            "service_type": "API geoespacial",
            "resource_label": "colecoes",
            "resources": resources,
            "resource_count": len(resources),
            "request_url": str(payload.get("request_url") or base_url),
            "truncated": False,
        }

    payload = inspect_service_capabilities(url)
    resources = list(payload.get("resources") or [])
    return {
        "title": title,
        "url": url,
        "status": "OK",
        "service_type": str(payload.get("service_type") or service_type or "Servico"),
        "resource_label": str(payload.get("resource_label") or "recursos"),
        "resources": resources,
        "resource_count": len(resources),
        "request_url": str(payload.get("request_url") or url),
        "truncated": bool(payload.get("truncated")),
    }


def inspect_service_markup(row: dict[str, object], url: str):
    inspection = row.get("_inspection")
    if not isinstance(inspection, dict):
        return modal_error("Esta URL nao foi validada com sucesso.")
    return service_detail(
        title=str(inspection.get("title") or "Servico"),
        url=str(inspection.get("url") or url),
        status=str(inspection.get("status") or "OK"),
        service_type=str(inspection.get("service_type") or "Servico"),
        resource_label=str(inspection.get("resource_label") or "recursos"),
        resources=list(inspection.get("resources") or []),
        request_url=str(inspection.get("request_url") or url),
        truncated=bool(inspection.get("truncated")),
    )


def service_detail(
    title: str,
    url: str,
    status: str,
    service_type: str,
    resource_label: str,
    resources: list[dict[str, object]],
    request_url: str,
    truncated: bool = False,
    error: str | None = None,
):
    return html.Div(
        className="service-detail",
        children=[
            html.Div(
                className="service-meta",
                children=[
                    html.Strong(title),
                    html.Span(f"Estado: {status}"),
                    html.Span(f"Tipo: {display_label(service_type)}"),
                    html.Code(url),
                    html.Code(f"Pedido testado: {request_url}"),
                    html.Span(f"{len(resources)} {resource_label}{' (primeiros 200)' if truncated else ''}"),
                    html.P(error, className="error") if error else "",
                ],
            ),
            html.Ul(
                className="resource-list",
                children=[
                    html.Li(
                        [
                            html.Strong(str(item.get("name") or "-")),
                            html.Span(str(item.get("title") or "")),
                            html.Small(str(item.get("description") or item.get("abstract") or "")),
                            html.Code(", ".join(str(value) for value in (item.get("crs") or [])[:8])) if item.get("crs") else "",
                        ]
                    )
                    for item in resources[:200]
                    if isinstance(item, dict)
                ],
            )
            if resources
            else html.P("Sem camadas/colecoes listadas.", className="hint"),
        ],
    )


def modal_error(message: str):
    return html.P(message, className="error")


def normalize_ogc_api_base(url: str) -> str:
    lower = url.lower()
    marker = "/collections"
    if marker in lower:
        index = lower.index(marker)
        return url[:index].rstrip("/")
    return url.split("?", 1)[0].rstrip("/")


def main() -> None:
    parser = argparse.ArgumentParser(description="Interface Dash para listar servicos por pais europeu.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8051)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    app = build_app()
    app.run(host=args.host, port=args.port, debug=args.debug)


INDEX = """<!doctype html>
<html>
  <head>
    {%metas%}
    <title>{%title%}</title>
    {%favicon%}
    {%css%}
    <style>
      :root { color-scheme: light; --ink:#102027; --muted:#5b6773; --line:#cbd5e1; --paper:#fffdf8; --accent:#0f766e; --accent-dark:#0f4f49; }
      * { box-sizing: border-box; }
      body { margin:0; font-family: Arial, sans-serif; color:var(--ink); background:#f8fafc; }
      .page { min-height:100vh; display:grid; grid-template-columns:340px minmax(0,1fr); }
      .sidebar { background:var(--paper); border-right:1px solid var(--line); padding:22px; display:flex; flex-direction:column; gap:15px; }
      .brand p { margin:0 0 4px; color:var(--accent); font-size:11px; font-weight:800; text-transform:uppercase; }
      .brand h1 { margin:0; font-size:24px; line-height:1.1; }
      label { display:flex; flex-direction:column; gap:7px; font-size:12px; font-weight:700; color:#334155; }
      input { border:1px solid var(--line); border-radius:6px; padding:9px; font:13px Arial, sans-serif; width:100%; }
      .number-grid { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
      .hint { margin:-6px 0 0; color:var(--muted); font-size:12px; line-height:1.35; }
      button { border:1px solid var(--accent); border-radius:6px; padding:10px 12px; font-weight:800; cursor:pointer; }
      .primary { color:white; background:var(--accent); }
      .primary:hover { background:var(--accent-dark); }
      .secondary { color:var(--accent-dark); background:#ecfdf5; }
      .status { min-height:42px; color:var(--muted); font-size:13px; line-height:1.35; }
      .content { padding:18px; min-width:0; }
      .summary { display:grid; grid-template-columns:repeat(3, minmax(130px, 1fr)); gap:10px; margin-bottom:14px; }
      .summary div { background:white; border:1px solid var(--line); border-radius:6px; padding:12px; }
      .summary span { display:block; color:var(--muted); font-size:12px; font-weight:700; }
      .summary strong { font-size:24px; }
      .modal { position:fixed; inset:0; z-index:20; display:grid; place-items:center; padding:26px; background:rgba(15,23,42,.45); }
      .modal.is-hidden { display:none; }
      .modal-card { width:min(960px, 96vw); max-height:88vh; overflow:auto; border-radius:8px; border:1px solid var(--line); background:white; box-shadow:0 22px 70px rgba(15,23,42,.28); }
      .modal-head { position:sticky; top:0; display:flex; align-items:center; justify-content:space-between; gap:12px; padding:14px 16px; border-bottom:1px solid var(--line); background:white; }
      .modal-head h2 { margin:0; font-size:18px; }
      .service-detail { display:grid; gap:14px; padding:16px; }
      .service-meta { display:grid; gap:7px; }
      .service-meta code { display:block; padding:8px; border:1px solid var(--line); border-radius:6px; background:#f8fafc; overflow-wrap:anywhere; font-size:12px; }
      .resource-list { display:grid; gap:8px; margin:0; padding:0; list-style:none; }
      .resource-list li { display:grid; gap:5px; padding:10px; border:1px solid var(--line); border-radius:6px; background:#fffdf8; }
      .resource-list small { color:var(--muted); }
      .resource-list code { overflow-wrap:anywhere; font-size:12px; color:var(--accent-dark); }
      .error { color:#b91c1c; font-weight:800; }
      @media (max-width: 900px) {
        .page { grid-template-columns:1fr; }
        .sidebar { border-right:0; border-bottom:1px solid var(--line); }
      }
    </style>
  </head>
  <body>
    {%app_entry%}
    <footer>
      {%config%}
      {%scripts%}
      {%renderer%}
    </footer>
  </body>
</html>"""


if __name__ == "__main__":
    main()
