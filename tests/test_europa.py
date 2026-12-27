from ogc_locator.europa import classify_distribution, dataset_matches_country, normalize_dataset


def test_dataset_country_filter_uses_iso_code():
    dataset = normalize_dataset(
        {
            "id": "porto",
            "title": {"en": "Porto buildings"},
            "country": {"label": "Portugal", "id": "pt"},
            "catalog": {"id": "catalog"},
            "distributions": [{"format": {"label": "WFS"}, "access_url": "https://example.test?service=WFS"}],
        }
    )

    assert dataset_matches_country(dataset, "pt")
    assert not dataset_matches_country(dataset, "pl")


def test_classify_distribution_recognises_ogc_api_and_files():
    assert classify_distribution(["https://example.test/api/"], "ogcapi-features") == "OGC API"
    assert classify_distribution(["https://example.test/ATOM/dados.zip"], "HTML") == "Download"
    assert classify_distribution(["https://example.test/atom/feed.xml"], "XML") == "ATOM"
