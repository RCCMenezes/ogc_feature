from __future__ import annotations

import argparse
import io
import json
import math
import mimetypes
import shutil
import uuid
from dataclasses import dataclass
from email.message import Message
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .crs import crs_suggestions_to_dict, suggest_crs_for_area, suggest_crs_for_point
from .geocode import search_place
from .csv_data import convert_csv_file
from .europa import discover_european_services
from .geojson import convert_geojson
from .locator import locate
from .ogc import (
    describe_collection,
    discover_geoservice_catalog,
    discover_known_catalogs,
    inspect_collection_items,
    inspect_service_capabilities,
    list_known_catalogs,
    list_collections,
    query_features_by_bbox,
    query_wfs_features_by_bbox,
)
from .vector_data import convert_vector_file


STATIC_DIR = Path(__file__).parent / "static"
WORK_DIR = Path.cwd() / "ogc_locator_uploads"
UPLOAD_DIR = WORK_DIR / "uploads"
OUTPUT_DIR = WORK_DIR / "outputs"


@dataclass
class FormField:
    value: bytes
    filename: str | None = None

    @property
    def file(self) -> io.BytesIO:
        return io.BytesIO(self.value)


class AppHandler(BaseHTTPRequestHandler):
    server_version = "OgcLocator/0.1"

    def is_allowed(self) -> bool:
        """Recusa pedidos feitos por outros sites abertos no navegador."""
        host = (self.headers.get("Host") or "").lower()
        if is_loopback(str(self.server.server_address[0])) and not is_loopback(host_name(host)):
            return False
        origin = self.headers.get("Origin")
        if origin is not None and urlparse(origin).netloc.lower() != host:
            return False
        return self.headers.get("Sec-Fetch-Site") not in {"cross-site", "same-site"}

    def refuse(self) -> None:
        self.close_connection = True
        self.send_json({"error": "Pedido recusado: so sao aceites pedidos desta pagina."}, HTTPStatus.FORBIDDEN)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith(("/api/", "/downloads/")) and not self.is_allowed():
            self.refuse()
            return
        if parsed.path == "/api/locate":
            self.handle_locate(parsed.query)
            return
        if parsed.path == "/api/place":
            self.handle_place(parsed.query)
            return
        if parsed.path == "/api/ogc-bbox":
            self.handle_ogc_bbox(parsed.query)
            return
        if parsed.path == "/api/ogc-collections":
            self.handle_ogc_collections(parsed.query)
            return
        if parsed.path == "/api/ogc-collection":
            self.handle_ogc_collection(parsed.query)
            return
        if parsed.path == "/api/ogc-collection-items":
            self.handle_ogc_collection_items(parsed.query)
            return
        if parsed.path == "/api/crs-suggestions":
            self.handle_crs_suggestions(parsed.query)
            return
        if parsed.path == "/api/europe-discovery":
            self.handle_europe_discovery(parsed.query)
            return
        if parsed.path == "/api/service-discovery":
            self.handle_service_discovery(parsed.query)
            return
        if parsed.path == "/api/service-capabilities":
            self.handle_service_capabilities(parsed.query)
            return
        if parsed.path == "/api/wfs-bbox":
            self.handle_wfs_bbox(parsed.query)
            return
        if parsed.path == "/api/known-catalogs":
            self.send_json(list_known_catalogs())
            return
        if parsed.path.startswith("/downloads/"):
            self.serve_download(parsed.path.removeprefix("/downloads/"))
            return

        path = parsed.path
        if path == "/":
            path = "/index.html"
        self.serve_static(path)

    def do_POST(self) -> None:
        if not self.is_allowed():
            self.refuse()
            return
        parsed = urlparse(self.path)
        if parsed.path == "/api/convert-geojson":
            self.handle_convert_geojson()
            return
        if parsed.path == "/api/convert-file":
            self.handle_convert_file()
            return
        if parsed.path == "/api/convert-csv":
            self.handle_convert_csv()
            return
        if parsed.path == "/api/upload-convert-file":
            self.handle_upload_convert_file()
            return
        if parsed.path == "/api/upload-convert-csv":
            self.handle_upload_convert_csv()
            return
        self.send_error(HTTPStatus.NOT_FOUND)

    def handle_locate(self, query: str) -> None:
        params = parse_qs(query)
        try:
            x = float(first(params, "x"))
            y = float(first(params, "y"))
            source_crs = optional_first(params, "source_crs")
            target_crs = optional_first(params, "target_crs") or "EPSG:4326"
            context = optional_first(params, "context")
            geocode = (optional_first(params, "geocode") or "true").lower() != "false"
            ogc_base = optional_first(params, "ogc_base")
            collection = optional_first(params, "collection")
            limit = int(optional_first(params, "limit") or "5")
            payload = locate(x, y, source_crs, target_crs, context, geocode, ogc_base, collection, limit)
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_place(self, query: str) -> None:
        params = parse_qs(query)
        try:
            place = first(params, "q")
            payload = search_place(place)
            if payload is None:
                self.send_json({"error": "Local nao encontrado."}, HTTPStatus.NOT_FOUND)
                return
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_ogc_bbox(self, query: str) -> None:
        params = parse_qs(query)
        try:
            bbox = [float(part) for part in first(params, "bbox").split(",")]
            if len(bbox) != 4 and len(bbox) != 6:
                raise ValueError("bbox deve ter 4 ou 6 numeros.")
            payload = query_features_by_bbox(
                first(params, "ogc_base"),
                first(params, "collection"),
                bbox,
                optional_first(params, "bbox_crs") or "http://www.opengis.net/def/crs/OGC/1.3/CRS84",
                output_crs=optional_first(params, "target_crs"),
                limit=int(optional_first(params, "limit") or "20"),
            )
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_ogc_collections(self, query: str) -> None:
        params = parse_qs(query)
        try:
            ogc_base = first(params, "ogc_base")
            try:
                self.send_json(list_collections(ogc_base))
            except Exception:
                self.send_json(discover_geoservice_catalog(ogc_base))
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_ogc_collection(self, query: str) -> None:
        params = parse_qs(query)
        try:
            self.send_json(describe_collection(first(params, "ogc_base"), first(params, "collection")))
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_ogc_collection_items(self, query: str) -> None:
        params = parse_qs(query)
        try:
            self.send_json(
                inspect_collection_items(
                    first(params, "ogc_base"),
                    first(params, "collection"),
                    limit=int(optional_first(params, "limit") or "10"),
                )
            )
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_crs_suggestions(self, query: str) -> None:
        params = parse_qs(query)
        try:
            bbox_value = optional_first(params, "bbox")
            limit = int(optional_first(params, "limit") or "12")
            if bbox_value:
                bbox = [float(part) for part in bbox_value.split(",")]
                if len(bbox) != 4:
                    raise ValueError("bbox deve ter 4 numeros: minLon,minLat,maxLon,maxLat.")
                suggestions = suggest_crs_for_area(bbox[0], bbox[1], bbox[2], bbox[3], limit=limit)
            else:
                suggestions = suggest_crs_for_point(float(first(params, "lon")), float(first(params, "lat")), limit=limit)
            self.send_json({"suggestions": crs_suggestions_to_dict(suggestions)})
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_europe_discovery(self, query: str) -> None:
        params = parse_qs(query)
        try:
            terms = [value for value in first(params, "terms").split("|") if value.strip()]
            self.send_json(
                discover_european_services(
                    terms,
                    limit=int(optional_first(params, "limit") or "10"),
                    country_code=optional_first(params, "country_code"),
                )
            )
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_service_discovery(self, query: str) -> None:
        params = parse_qs(query)
        try:
            terms = [value for value in (optional_first(params, "terms") or "").split("|") if value.strip()]
            self.send_json(discover_known_catalogs(optional_first(params, "country_code"), terms=terms))
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_service_capabilities(self, query: str) -> None:
        params = parse_qs(query)
        try:
            self.send_json(inspect_service_capabilities(first(params, "url")))
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_wfs_bbox(self, query: str) -> None:
        params = parse_qs(query)
        try:
            bbox = [float(part) for part in first(params, "bbox").split(",")]
            if len(bbox) != 4:
                raise ValueError("bbox deve ter 4 numeros.")
            self.send_json(
                query_wfs_features_by_bbox(
                    first(params, "url"),
                    first(params, "type_name"),
                    bbox,
                    limit=int(optional_first(params, "limit") or "50"),
                )
            )
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_convert_geojson(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            request = json.loads(body)
            payload = convert_geojson(
                request["geojson"],
                request.get("source_crs") or "EPSG:4326",
                request.get("target_crs") or "EPSG:3763",
            )
            payload["preview"] = {
                "before": convert_geojson(
                    request["geojson"],
                    request.get("source_crs") or "EPSG:4326",
                    "EPSG:4326",
                ),
                "after": convert_geojson(
                    payload,
                    request.get("target_crs") or "EPSG:3763",
                    "EPSG:4326",
                ),
            }
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_convert_file(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            request = json.loads(body)
            payload = convert_vector_file(
                request["input_path"],
                request["output_path"],
                request.get("target_crs") or "EPSG:4326",
                source_crs=request.get("source_crs") or None,
                layer=request.get("layer") or None,
                output_layer=request.get("output_layer") or None,
            )
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_convert_csv(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length).decode("utf-8")
            request = json.loads(body)
            payload = convert_csv_file(
                request["input_path"],
                request["output_path"],
                request.get("x_column") or "longitude",
                request.get("y_column") or "latitude",
                request.get("target_crs") or "EPSG:3763",
                source_crs=request.get("source_crs") or "EPSG:4326",
                output_x_column=request.get("output_x_column") or "x_converted",
                output_y_column=request.get("output_y_column") or "y_converted",
            )
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_upload_convert_file(self) -> None:
        try:
            fields = self.read_multipart()
            uploaded = require_upload(fields, "file")
            input_path = save_upload(uploaded)
            output_name = safe_output_name(
                field_value(fields, "output_name") or f"{Path(uploaded.filename or 'converted.gpkg').stem}_converted.gpkg"
            )
            output_path = unique_output_path(output_name)
            payload = convert_vector_file(
                str(input_path),
                str(output_path),
                field_value(fields, "target_crs") or "EPSG:4326",
                source_crs=field_value(fields, "source_crs") or None,
                layer=field_value(fields, "layer") or None,
                output_layer=field_value(fields, "output_layer") or None,
            )
            payload["download_url"] = f"/downloads/{output_path.name}"
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_upload_convert_csv(self) -> None:
        try:
            fields = self.read_multipart()
            uploaded = require_upload(fields, "file")
            input_path = save_upload(uploaded)
            output_name = safe_output_name(
                field_value(fields, "output_name") or f"{Path(uploaded.filename or 'converted.csv').stem}_converted.csv"
            )
            output_path = unique_output_path(output_name)
            payload = convert_csv_file(
                str(input_path),
                str(output_path),
                field_value(fields, "x_column") or "longitude",
                field_value(fields, "y_column") or "latitude",
                field_value(fields, "target_crs") or "EPSG:3763",
                source_crs=field_value(fields, "source_crs") or "EPSG:4326",
            )
            payload["download_url"] = f"/downloads/{output_path.name}"
            self.send_json(payload)
        except Exception as exc:
            self.send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def read_multipart(self) -> dict[str, FormField]:
        length = int(self.headers.get("Content-Length", "0"))
        return parse_multipart(self.headers.get("Content-Type", ""), self.rfile.read(length))

    def serve_static(self, request_path: str) -> None:
        clean = request_path.lstrip("/")
        file_path = (STATIC_DIR / clean).resolve()
        if not str(file_path).startswith(str(STATIC_DIR.resolve())) or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in {"application/javascript", "application/json"}:
            content_type = f"{content_type}; charset=utf-8"
        body = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def serve_download(self, name: str) -> None:
        file_path = (OUTPUT_DIR / Path(name).name).resolve()
        if not str(file_path).startswith(str(OUTPUT_DIR.resolve())) or not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        body = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Disposition", f'attachment; filename="{file_path.name}"')
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(json_safe(payload), ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


def host_name(host: str) -> str:
    return urlparse(f"//{host}").hostname or ""


def is_loopback(name: str) -> bool:
    return name in {"127.0.0.1", "localhost", "::1"}


def json_safe(value: object) -> object:
    """Prepara valores de ficheiros (datas, NaN, numeros do numpy) para JSON valido."""
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if value is None or isinstance(value, (str, int)):
        return value
    text = str(value)
    return None if text in {"NaT", "<NA>"} else text


def first(params: dict[str, list[str]], key: str) -> str:
    value = optional_first(params, key)
    if value is None:
        raise ValueError(f"Parametro obrigatorio em falta: {key}")
    return value


def optional_first(params: dict[str, list[str]], key: str) -> str | None:
    values = params.get(key)
    if not values:
        return None
    value = values[0].strip()
    return value or None


def parse_multipart(content_type: str, body: bytes) -> dict[str, FormField]:
    """Le um corpo multipart/form-data sem alterar os bytes dos ficheiros."""
    header = Message()
    header["Content-Type"] = content_type
    boundary = header.get_param("boundary")
    if header.get_content_type() != "multipart/form-data" or not boundary:
        raise ValueError("Pedido multipart/form-data invalido.")

    fields: dict[str, FormField] = {}
    for part in (b"\r\n" + body).split(b"\r\n--" + str(boundary).encode("utf-8"))[1:]:
        if part.startswith(b"--"):
            break
        raw_headers, separator, value = part.partition(b"\r\n\r\n")
        if not separator:
            continue
        for line in raw_headers.decode("utf-8", "replace").split("\r\n"):
            key, _, content = line.partition(":")
            if key.strip().lower() != "content-disposition":
                continue
            disposition = Message()
            disposition["Content-Disposition"] = content.strip()
            name = disposition.get_param("name", header="content-disposition")
            filename = disposition.get_param("filename", header="content-disposition")
            if name:
                fields[str(name)] = FormField(value, str(filename) if filename else None)
    return fields


def require_upload(fields: dict[str, FormField], key: str) -> FormField:
    item = fields.get(key)
    if item is None or not item.filename:
        raise ValueError(f"Upload obrigatorio em falta: {key}")
    return item


def field_value(fields: dict[str, FormField], key: str) -> str | None:
    if key not in fields:
        return None
    value = fields[key].value.decode("utf-8").strip()
    return value or None


def save_upload(item) -> Path:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = safe_output_name(item.filename or "upload.dat")
    path = UPLOAD_DIR / f"{uuid.uuid4().hex}_{name}"
    with path.open("wb") as output:
        shutil.copyfileobj(item.file, output)
    return path


def unique_output_path(name: str) -> Path:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = safe_output_name(name)
    path = OUTPUT_DIR / safe_name
    if path.exists():
        path = OUTPUT_DIR / f"{Path(safe_name).stem}_{uuid.uuid4().hex[:8]}{Path(safe_name).suffix}"
    return path


def safe_output_name(name: str) -> str:
    safe = Path(name).name.strip().replace(" ", "_")
    if not safe:
        raise ValueError("Nome de ficheiro invalido.")
    return safe


def main() -> None:
    parser = argparse.ArgumentParser(description="Servidor local da app Coordinate Locator.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    print(f"Coordinate Locator em http://{args.host}:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
