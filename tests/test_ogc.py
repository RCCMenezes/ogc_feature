import ssl
from urllib.error import URLError

import pytest

from ogc_locator import ogc


def test_list_collections_follows_landing_page(monkeypatch):
    responses = {
        "https://example.test/r/1": {"links": [{"rel": "data", "href": "https://api.test/collections"}]},
        "https://api.test/collections": {"collections": [{"id": "lugares"}]},
    }

    def fake_fetch(url, timeout=20):
        if url not in responses:
            raise ValueError("resposta invalida")
        return responses[url]

    monkeypatch.setattr(ogc, "fetch_json", fake_fetch)
    payload = ogc.list_collections("https://example.test/r/1")

    assert payload["request_url"] == "https://api.test/collections"
    assert payload["collections"][0]["id"] == "lugares"


def test_collections_link_requires_data_link():
    with pytest.raises(ValueError):
        ogc.collections_link({"links": [{"rel": "self", "href": "https://example.test"}]})


def test_bbox_query_sends_crs_uri_only_when_supported(monkeypatch):
    epsg_3763 = "http://www.opengis.net/def/crs/EPSG/0/3763"
    requested = []

    def fake_fetch(url, timeout=20):
        requested.append(url)
        if url.endswith("/collections/lugares"):
            return {"id": "lugares", "crs": [ogc.CRS84_URI, epsg_3763]}
        return {"features": [{}]}

    monkeypatch.setattr(ogc, "fetch_json", fake_fetch)
    bbox = [-9.2, 38.6, -9.0, 38.8]
    accepted = ogc.query_features_by_bbox("https://api.test", "lugares", bbox, ogc.CRS84_URI, "EPSG:3763")
    refused = ogc.query_features_by_bbox("https://api.test", "lugares", bbox, ogc.CRS84_URI, "EPSG:25829")

    assert accepted["output_crs"] == epsg_3763
    assert "&crs=http%3A%2F%2Fwww.opengis.net%2Fdef%2Fcrs%2FEPSG%2F0%2F3763" in accepted["request_url"]
    assert refused["output_crs"] == ogc.CRS84_URI
    assert "&crs=" not in refused["request_url"]


def test_capabilities_explains_non_xml_response(monkeypatch):
    monkeypatch.setattr(ogc, "fetch_bytes", lambda url, timeout=25: b'{"result": {}}')
    with pytest.raises(ValueError, match="catálogo"):
        ogc.inspect_service_capabilities("https://example.test/search")


def test_invalid_certificate_is_refused(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout, context):
        calls.append(context.verify_mode)
        raise URLError(ssl.SSLCertVerificationError("certificado expirado"))

    monkeypatch.setattr(ogc, "urlopen", fake_urlopen)
    with pytest.raises(ValueError, match="certificado"):
        ogc.fetch_bytes("https://example.org/wms")
    assert calls == [ssl.CERT_REQUIRED]
