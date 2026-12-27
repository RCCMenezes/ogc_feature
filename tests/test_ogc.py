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
