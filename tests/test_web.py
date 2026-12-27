import json
import threading
from datetime import datetime
from http.client import HTTPConnection

import pytest

from ogc_locator.web import (
    AppHandler,
    ThreadingHTTPServer,
    field_value,
    json_safe,
    parse_multipart,
    require_upload,
)


def build_body(boundary: str, content: bytes) -> bytes:
    return (
        f'--{boundary}\r\nContent-Disposition: form-data; name="target_crs"\r\n\r\nEPSG:3763\r\n'
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="endereços 1.gpkg"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")


def test_parse_multipart_preserves_binary_content():
    content = bytes(range(256)) + b"\r\n\n\r--abc\r\n"
    fields = parse_multipart("multipart/form-data; boundary=xyz", build_body("xyz", content))

    uploaded = require_upload(fields, "file")
    assert uploaded.file.read() == content
    assert uploaded.filename == "endereços 1.gpkg"
    assert field_value(fields, "target_crs") == "EPSG:3763"
    assert field_value(fields, "layer") is None


def test_parse_multipart_rejects_other_content_types():
    with pytest.raises(ValueError):
        parse_multipart("application/json", b"{}")


@pytest.fixture
def port():
    server = ThreadingHTTPServer(("127.0.0.1", 0), AppHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def ask(port, method, path, headers, body=None):
    connection = HTTPConnection("127.0.0.1", port, timeout=10)
    connection.request(method, path, body, headers)
    response = connection.getresponse()
    status, content = response.status, response.read()
    connection.close()
    return status, content


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://example.org"},
        {"Origin": "null"},
        {"Host": "example.org"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_requests_from_other_sites_are_refused(port, tmp_path, headers):
    source = tmp_path / "entrada.csv"
    target = tmp_path / "importante.txt"
    source.write_text("longitude,latitude\n-9.1,38.7\n", encoding="utf-8")
    target.write_text("original", encoding="utf-8")
    body = json.dumps({"input_path": str(source), "output_path": str(target)})

    assert ask(port, "POST", "/api/convert-csv", headers, body)[0] == 403
    assert ask(port, "GET", "/api/known-catalogs", headers)[0] == 403
    assert target.read_text(encoding="utf-8") == "original"


def test_requests_from_the_page_are_accepted(port):
    headers = {"Origin": f"http://127.0.0.1:{port}", "Sec-Fetch-Site": "same-origin"}
    assert ask(port, "GET", "/api/known-catalogs", headers)[0] == 200
    assert ask(port, "GET", "/", {})[0] == 200


def test_json_safe_handles_file_values():
    assert json_safe({"d": datetime(2024, 1, 2), "n": float("nan"), "i": (1, float("inf"))}) == {
        "d": "2024-01-02 00:00:00",
        "n": None,
        "i": [1, None],
    }
