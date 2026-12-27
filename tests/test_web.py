import pytest

from ogc_locator.web import field_value, parse_multipart, require_upload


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
