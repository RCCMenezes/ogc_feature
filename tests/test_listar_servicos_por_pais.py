from scripts.listar_servicos_por_pais import expand_countries, flatten_payloads
from scripts.listar_servicos_dash import terms_from_values


def test_expand_countries_accepts_codes_and_all():
    countries = expand_countries(["pt", "Germany", "all"])

    assert countries[0] == "pt"
    assert countries[1] == "de"
    assert "fr" in countries


def test_flatten_payloads_filters_service_type():
    payloads = [
        {
            "country_filter": "pt",
            "results": [
                {
                    "country": "Portugal",
                    "country_code": "pt",
                    "catalog": "SNIG",
                    "title": "Edificios",
                    "description": "Edificios de teste",
                    "resource": "https://example.test/dataset",
                    "distributions": [
                        {
                            "service_type": "WFS",
                            "format": "WFS",
                            "title": "Servico WFS",
                            "urls": ["https://example.test/wfs"],
                        },
                        {
                            "service_type": "WMS",
                            "format": "WMS",
                            "title": "Servico WMS",
                            "urls": ["https://example.test/wms"],
                        },
                    ],
                }
            ],
        }
    ]

    rows = flatten_payloads(payloads, {"wfs"})

    assert len(rows) == 1
    assert rows[0]["country_filter"] == "pt"
    assert rows[0]["service_type"] == "WFS"
    assert rows[0]["url"] == "https://example.test/wfs"


def test_terms_from_values_combines_dropdown_and_extra_text():
    terms = terms_from_values(["WFS", "INSPIRE"], "buildings, parcels\nWFS")

    assert terms == ["WFS", "INSPIRE", "buildings", "parcels"]
