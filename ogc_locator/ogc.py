from __future__ import annotations

import json
import ssl
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

import truststore

from .crs import CRS84_URI, normalize_crs
from .geocode import USER_AGENT


DATA_DIR = Path(__file__).parent / "data"
INDE_CATALOG_FILE = DATA_DIR / "inde_catalogo_geoservicos.json"


def fetch_json(url: str, timeout: int = 20) -> dict[str, object]:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json, application/json"})
    body = open_url_bytes(request, timeout=timeout)
    return json.loads(body.decode("utf-8"))


def fetch_json_value(url: str, timeout: int = 20) -> object:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    body = open_url_bytes(request, timeout=timeout)
    return json.loads(body.decode("utf-8"))


def fetch_bytes(url: str, timeout: int = 25) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/xml,text/xml,*/*"})
    return open_url_bytes(request, timeout=timeout)


def open_url_bytes(request: Request, timeout: int) -> bytes:
    # Valida pelo sistema operativo, que sabe completar certificados enviados sem a cadeia toda.
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        with urlopen(request, timeout=timeout, context=context) as response:
            return response.read()
    except URLError as exc:
        if isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise ValueError("O certificado de seguranca deste servico nao e valido. A ligacao foi recusada.") from exc
        raise


def load_json_file(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def inspect_service_capabilities(url: str) -> dict[str, object]:
    capabilities_url = ensure_capabilities_url(url)
    xml_bytes = fetch_bytes(capabilities_url)
    try:
        root = ElementTree.fromstring(xml_bytes)
    except ElementTree.ParseError as exc:
        raise ValueError(
            "Este endereço não devolve um serviço WMS, WFS, WCS ou OGC API. "
            "Se for um catálogo, pesquise o local com BBox e use «Procurar serviços para este local»."
        ) from exc
    service_type = detect_capabilities_type(url, root)

    if service_type == "WMS":
        resources = parse_wms_layers(root)
        resource_label = "camadas"
        operations = [
            "Visualizar mapa com GetMap.",
            "Consultar atributos pontuais com GetFeatureInfo, quando suportado.",
        ]
    elif service_type == "WFS":
        resources = parse_wfs_feature_types(root)
        resource_label = "tipos de feição"
        operations = [
            "Listar schemas com DescribeFeatureType.",
            "Obter dados vetoriais com GetFeature.",
            "Converter o output depois de descarregar GeoJSON/GML, quando disponível.",
        ]
    elif service_type == "WCS":
        resources = parse_wcs_coverages(root)
        resource_label = "coberturas"
        operations = [
            "Descrever cobertura com DescribeCoverage.",
            "Descarregar raster/cobertura com GetCoverage.",
        ]
    else:
        resources = []
        resource_label = "recursos"
        operations = ["Serviço detectado, mas ainda sem parser específico nesta app."]

    return {
        "type": "service_capabilities",
        "service_type": service_type,
        "service_url": service_endpoint_url(capabilities_url),
        "request_url": capabilities_url,
        "resource_label": resource_label,
        "count": len(resources),
        "resources": resources[:200],
        "truncated": len(resources) > 200,
        "operations": operations,
    }


def query_wfs_features_by_bbox(url: str, type_name: str, bbox: list[float], limit: int = 50) -> dict[str, object]:
    service_url = service_endpoint_url(url)
    attempts = [
        {
            "service": "WFS",
            "request": "GetFeature",
            "version": "2.0.0",
            "typeNames": type_name,
            "bbox": f"{','.join(str(value) for value in bbox)},EPSG:4326",
            "count": str(limit),
            "outputFormat": "application/json",
        },
        {
            "service": "WFS",
            "request": "GetFeature",
            "version": "1.1.0",
            "typename": type_name,
            "bbox": ",".join(str(value) for value in bbox),
            "maxFeatures": str(limit),
            "outputFormat": "json",
        },
    ]
    last_error: Exception | None = None
    for params in attempts:
        request_url = f"{service_url}?{urlencode(params)}"
        try:
            payload = fetch_json(request_url, timeout=35)
            features = payload.get("features", []) if isinstance(payload, dict) else []
            return {
                "type": "wfs_features",
                "request_url": request_url,
                "service_url": service_url,
                "type_name": type_name,
                "feature_count": len(features) if isinstance(features, list) else None,
                "response": payload,
            }
        except Exception as exc:
            last_error = exc
    raise ValueError(f"Nao foi possivel obter GeoJSON por WFS para {type_name}: {last_error}")


def list_collections(base_url: str) -> dict[str, object]:
    collections_url = f"{base_url.rstrip('/')}/collections"
    try:
        payload = fetch_json(collections_url)
    except (HTTPError, ValueError):
        # O endereco pode ser um redirecionamento: a pagina inicial indica onde estao as colecoes.
        collections_url = collections_link(fetch_json(base_url))
        payload = fetch_json(collections_url)
    collections = []
    for item in payload.get("collections", []):
        collections.append(
            {
                "id": item.get("id"),
                "title": item.get("title"),
                "description": item.get("description"),
                "extent": item.get("extent"),
                "item_type": item.get("itemType"),
                "crs": item.get("crs", []),
                "storage_crs": item.get("storageCrs"),
                "links": item.get("links", []),
            }
        )
    return {
        "request_url": collections_url,
        "count": len(collections),
        "collections": collections,
    }


def collections_link(landing_page: dict[str, object]) -> str:
    for link in landing_page.get("links") or []:
        if isinstance(link, dict) and str(link.get("rel") or "").rsplit("/", 1)[-1] == "data" and link.get("href"):
            return str(link["href"])
    raise ValueError("O servico nao indica as colecoes.")


def discover_geoservice_catalog(catalog_url: str) -> dict[str, object]:
    json_url = geoservice_catalog_json_url(catalog_url)
    source_mode = "online"
    if is_inde_catalog_url(catalog_url) and INDE_CATALOG_FILE.is_file():
        payload = load_json_file(INDE_CATALOG_FILE)
        source_mode = "local"
    else:
        try:
            payload = fetch_json_value(json_url)
        except Exception:
            if is_inde_catalog_url(catalog_url) and INDE_CATALOG_FILE.is_file():
                payload = load_json_file(INDE_CATALOG_FILE)
                source_mode = "local_fallback"
            else:
                raise

    records = geoservice_catalog_records(payload)

    services = geoservice_catalog_records_to_services(records)
    return {
        "type": "service_catalog",
        "request_url": json_url,
        "source_url": catalog_url,
        "source_mode": source_mode,
        "count": len(services),
        "services": services,
    }


def discover_known_catalogs(country_code: str | None, terms: list[str] | None = None) -> dict[str, object]:
    code = (country_code or "").strip().lower()
    if code in {"br", "bra", "brazil", "brasil"}:
        payload = discover_geoservice_catalog("https://inde.gov.br/CatalogoGeoservicos")
        total_count = int(payload.get("count") or 0)
        term_filter = [term.lower() for term in terms or [] if term.strip()]
        if term_filter:
            payload["services"] = [
                service
                for service in payload["services"]
                if any(
                    term in " ".join(
                        [
                            str(service.get("institution") or ""),
                            str(service.get("level") or ""),
                            str(service.get("service_type") or ""),
                            str(service.get("url") or ""),
                        ]
                    ).lower()
                    for term in term_filter
                )
            ]
            payload["count"] = len(payload["services"])
        payload["total_count"] = total_count
        payload["filter_terms"] = term_filter
        payload["country_filter"] = "br"
        payload["catalog_name"] = "INDE - Catálogo de Geosserviços"
        return payload

    raise ValueError("Ainda nao ha catalogo conhecido para este pais. Informe uma URL de catalogo ou servico.")


KNOWN_CATALOGS = [
    {
        "country_code": "br",
        "country": "Brasil",
        "name": "INDE - Catalogo de Geosservicos",
        "kind": "Geoservice catalog JSON",
        "url": "https://inde.gov.br/CatalogoGeoservicos",
        "api_url": "https://inde.gov.br/api/catalogo/get",
        "services": "WMS, WFS, WCS",
    },
    {
        "country_code": "eu",
        "country": "Uniao Europeia",
        "name": "data.europa.eu",
        "kind": "Search API",
        "url": "https://data.europa.eu/",
        "api_url": "https://data.europa.eu/api/hub/search/search",
        "services": "OGC API, WFS, WMS, WMTS, ATOM, downloads",
    },
    {
        "country_code": "it",
        "country": "Italia",
        "name": "RNDT / Geoportale Nazionale",
        "kind": "Catalogo nacional / CSW-RNDT",
        "url": "https://geodati.gov.it/geoportale/",
        "api_url": "",
        "services": "WMS, WFS, ATOM, metadados",
    },
    {
        "country_code": "fr",
        "country": "Franca",
        "name": "data.gouv.fr / geo.data.gouv.fr",
        "kind": "Catalogo nacional",
        "url": "https://www.data.gouv.fr/",
        "api_url": "https://www.data.gouv.fr/api/1/",
        "services": "WMS, WFS, OGC API, downloads",
    },
    {
        "country_code": "es",
        "country": "Espanha",
        "name": "IDEE - Infraestructura de Datos Espaciales de Espana",
        "kind": "Geoportal nacional",
        "url": "https://www.idee.es/",
        "api_url": "",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "de",
        "country": "Alemanha",
        "name": "GDI-DE / GovData",
        "kind": "Catalogos nacionais",
        "url": "https://www.geoportal.de/",
        "api_url": "",
        "services": "WMS, WFS, OGC API, downloads",
    },
    {
        "country_code": "pt",
        "country": "Portugal",
        "name": "SNIG / DGT",
        "kind": "Infraestrutura nacional de informacao geografica",
        "url": "https://snig.dgterritorio.gov.pt/",
        "api_url": "",
        "services": "WMS, WFS, WCS, ATOM, metadados",
    },
    {
        "country_code": "at",
        "country": "Austria",
        "name": "data.gv.at / geoland.at",
        "kind": "Catalogo nacional e infraestrutura geoespacial",
        "url": "https://www.data.gv.at/",
        "api_url": "https://www.geoland.at/",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "be",
        "country": "Belgica",
        "name": "geo.be",
        "kind": "Geoportal federal",
        "url": "https://www.geo.be/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "cz",
        "country": "Chequia",
        "name": "National Geoportal INSPIRE",
        "kind": "Geoportal nacional",
        "url": "https://geoportal.gov.cz/",
        "api_url": "",
        "services": "WMS, WFS, ATOM, metadados",
    },
    {
        "country_code": "dk",
        "country": "Dinamarca",
        "name": "Datafordeler / Dataforsyningen",
        "kind": "Plataformas nacionais de dados geograficos",
        "url": "https://dataforsyningen.dk/",
        "api_url": "https://datafordeler.dk/",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "ee",
        "country": "Estonia",
        "name": "Maa-amet Geoportal",
        "kind": "Geoportal nacional",
        "url": "https://geoportaal.maaamet.ee/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "fi",
        "country": "Finlandia",
        "name": "Paikkatietoikkuna / National Land Survey",
        "kind": "Geoportal nacional",
        "url": "https://www.paikkatietoikkuna.fi/",
        "api_url": "https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "gr",
        "country": "Grecia",
        "name": "geodata.gov.gr",
        "kind": "Catalogo nacional de dados abertos geoespaciais",
        "url": "https://geodata.gov.gr/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "hr",
        "country": "Croacia",
        "name": "Geoportal DGU",
        "kind": "Geoportal nacional",
        "url": "https://geoportal.dgu.hr/",
        "api_url": "",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "ie",
        "country": "Irlanda",
        "name": "GeoHive / data.gov.ie",
        "kind": "Geoportal e catalogo nacional",
        "url": "https://www.geohive.ie/",
        "api_url": "https://data.gov.ie/",
        "services": "WMS, WFS, ArcGIS REST, downloads",
    },
    {
        "country_code": "is",
        "country": "Islandia",
        "name": "Landmaelingar Islands",
        "kind": "Geoportal nacional",
        "url": "https://www.lmi.is/",
        "api_url": "",
        "services": "WMS, WFS, downloads",
    },
    {
        "country_code": "lt",
        "country": "Lituania",
        "name": "Lithuanian Spatial Information Portal",
        "kind": "Geoportal nacional",
        "url": "https://www.geoportal.lt/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "lu",
        "country": "Luxemburgo",
        "name": "Geoportail Luxembourg",
        "kind": "Geoportal nacional",
        "url": "https://geoportail.lu/",
        "api_url": "https://apiv3.geoportail.lu/",
        "services": "WMS, WMTS, REST, downloads",
    },
    {
        "country_code": "lv",
        "country": "Letonia",
        "name": "GeoLatvija.lv",
        "kind": "Geoportal nacional",
        "url": "https://geolatvija.lv/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "mt",
        "country": "Malta",
        "name": "Malta Spatial Data Infrastructure",
        "kind": "Infraestrutura nacional de dados espaciais",
        "url": "https://msdi.data.gov.mt/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "no",
        "country": "Noruega",
        "name": "Geonorge / Kartverket",
        "kind": "Catalogo nacional geoespacial",
        "url": "https://www.geonorge.no/",
        "api_url": "https://www.kartverket.no/en/api-and-data",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "pl",
        "country": "Polonia",
        "name": "Geoportal.gov.pl",
        "kind": "Geoportal nacional",
        "url": "https://www.geoportal.gov.pl/",
        "api_url": "",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "ro",
        "country": "Romenia",
        "name": "ANCPI Geoportal",
        "kind": "Geoportal nacional",
        "url": "https://geoportal.ancpi.ro/",
        "api_url": "",
        "services": "WMS, WFS, downloads",
    },
    {
        "country_code": "se",
        "country": "Suecia",
        "name": "Lantmateriet Geodata Portal",
        "kind": "Geoportal nacional",
        "url": "https://www.lantmateriet.se/en/geodata/geodata-portal/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "si",
        "country": "Eslovenia",
        "name": "eProstor",
        "kind": "Geoportal nacional",
        "url": "https://www.e-prostor.gov.si/",
        "api_url": "",
        "services": "WMS, WFS, downloads",
    },
    {
        "country_code": "sk",
        "country": "Eslovaquia",
        "name": "Geoportal.sk",
        "kind": "Geoportal nacional",
        "url": "https://www.geoportal.sk/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "gb",
        "country": "Reino Unido",
        "name": "data.gov.uk / DEFRA Data Services Platform",
        "kind": "Catalogo nacional e plataforma ambiental",
        "url": "https://www.data.gov.uk/",
        "api_url": "https://environment.data.gov.uk/",
        "services": "WMS, WFS, OGC Features, downloads",
    },
    {
        "country_code": "us",
        "country": "Estados Unidos",
        "name": "GeoPlatform / Data.gov",
        "kind": "Catalogo federal geoespacial",
        "url": "https://www.geoplatform.gov/",
        "api_url": "https://catalog.data.gov/dataset/?metadata_type=geospatial",
        "services": "WMS, WFS, WCS, ArcGIS REST, downloads",
    },
    {
        "country_code": "ca",
        "country": "Canada",
        "name": "GEO.ca / Open Maps",
        "kind": "Catalogo nacional geoespacial",
        "url": "https://geo.ca/",
        "api_url": "https://search.open.canada.ca/opendata/?collection=fgp",
        "services": "WMS, WFS, ESRI REST, downloads",
    },
    {
        "country_code": "au",
        "country": "Australia",
        "name": "Geoscience Australia / Data Catalogue",
        "kind": "Catalogos nacionais e servicos geocientificos",
        "url": "https://services.ga.gov.au/",
        "api_url": "https://data.gov.au/",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "nz",
        "country": "Nova Zelandia",
        "name": "LINZ Data Service",
        "kind": "Catalogo nacional geoespacial",
        "url": "https://data.linz.govt.nz/",
        "api_url": "https://data.linz.govt.nz/services/",
        "services": "WFS, WMTS, LDS API, downloads",
    },
    {
        "country_code": "za",
        "country": "Africa do Sul",
        "name": "SASDI / National Geo-spatial Information",
        "kind": "Infraestrutura nacional de dados espaciais",
        "url": "https://www.sasdi.gov.za/",
        "api_url": "https://ngi.dalrrd.gov.za/",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "mx",
        "country": "Mexico",
        "name": "INEGI / datos.gob.mx",
        "kind": "Geoportal e catalogo nacional",
        "url": "https://www.inegi.org.mx/",
        "api_url": "https://www.inegi.org.mx/servicios/",
        "services": "WMS, WFS, APIs, downloads",
    },
    {
        "country_code": "ar",
        "country": "Argentina",
        "name": "IDERA",
        "kind": "Infraestrutura de Dados Espaciais da Republica Argentina",
        "url": "https://www.idera.gob.ar/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "cl",
        "country": "Chile",
        "name": "IDE Chile",
        "kind": "Infraestrutura de Dados Geoespaciais do Chile",
        "url": "https://www.ide.cl/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "co",
        "country": "Colombia",
        "name": "ICDE / Datos Abiertos Colombia",
        "kind": "Infraestrutura Colombiana de Dados Espaciais",
        "url": "https://www.icde.gov.co/",
        "api_url": "https://www.datos.gov.co/",
        "services": "WMS, WFS, ArcGIS REST, downloads",
    },
    {
        "country_code": "pe",
        "country": "Peru",
        "name": "GEOIDEP",
        "kind": "Infraestrutura de Dados Espaciais do Peru",
        "url": "https://www.geoidep.gob.pe/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "uy",
        "country": "Uruguai",
        "name": "IDEuy",
        "kind": "Infraestrutura de Dados Espaciais do Uruguai",
        "url": "https://www.gub.uy/infraestructura-datos-espaciales/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "ec",
        "country": "Equador",
        "name": "Sistema Nacional de Informacion / IGM",
        "kind": "Catalogos nacionais",
        "url": "https://sni.gob.ec/",
        "api_url": "https://www.geoportaligm.gob.ec/",
        "services": "WMS, WFS, downloads",
    },
    {
        "country_code": "jp",
        "country": "Japao",
        "name": "GSI Maps / MLIT National Land Numerical Information",
        "kind": "Geoportais nacionais",
        "url": "https://maps.gsi.go.jp/",
        "api_url": "https://nlftp.mlit.go.jp/ksj/",
        "services": "Tiles, downloads, APIs",
    },
    {
        "country_code": "in",
        "country": "India",
        "name": "Bhuvan / India Geoportal",
        "kind": "Geoportal nacional",
        "url": "https://bhuvan.nrsc.gov.in/",
        "api_url": "",
        "services": "WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "sg",
        "country": "Singapura",
        "name": "OneMap / data.gov.sg",
        "kind": "Geoportal e dados abertos nacionais",
        "url": "https://www.onemap.gov.sg/",
        "api_url": "https://www.onemap.gov.sg/apidocs/",
        "services": "APIs, tiles, downloads",
    },
    {
        "country_code": "ph",
        "country": "Filipinas",
        "name": "Geoportal Philippines",
        "kind": "Geoportal nacional",
        "url": "https://www.geoportal.gov.ph/",
        "api_url": "",
        "services": "WMS, WFS, downloads, metadados",
    },
    {
        "country_code": "kr",
        "country": "Coreia do Sul",
        "name": "NSDI Korea",
        "kind": "Infraestrutura nacional de dados espaciais",
        "url": "https://www.nsdi.go.kr/",
        "api_url": "",
        "services": "WMS, WFS, downloads, APIs",
    },
    {
        "country_code": "tw",
        "country": "Taiwan",
        "name": "TGOS",
        "kind": "Geoportal nacional",
        "url": "https://www.tgos.tw/",
        "api_url": "",
        "services": "WMS, WFS, APIs, downloads",
    },
    {
        "country_code": "nl",
        "country": "Paises Baixos",
        "name": "PDOK",
        "kind": "Plataforma nacional de geodados",
        "url": "https://www.pdok.nl/",
        "api_url": "https://api.pdok.nl/",
        "services": "OGC API, WMS, WFS, WMTS, downloads",
    },
    {
        "country_code": "ch",
        "country": "Suica",
        "name": "geo.admin.ch",
        "kind": "Geoportal federal",
        "url": "https://www.geo.admin.ch/",
        "api_url": "https://api3.geo.admin.ch/",
        "services": "WMS, WMTS, REST, downloads",
    },
    {
        "country_code": "global",
        "country": "Global",
        "name": "ArcGIS Hub / Living Atlas",
        "kind": "Catalogos globais de servicos",
        "url": "https://hub.arcgis.com/",
        "api_url": "https://www.arcgis.com/sharing/rest/search",
        "services": "ArcGIS REST, OGC API, WMS, WFS, downloads",
    },
    {
        "country_code": "global",
        "country": "Global",
        "name": "STAC Index",
        "kind": "Catalogo de catalogos STAC",
        "url": "https://stacindex.org/",
        "api_url": "https://stacindex.org/catalogs",
        "services": "STAC API, OGC API Records, downloads",
    },
]


def list_known_catalogs() -> dict[str, object]:
    countries = world_country_catalog_coverage()
    return {
        "count": len(KNOWN_CATALOGS),
        "catalogs": KNOWN_CATALOGS,
        "country_count": len(countries),
        "countries": countries,
    }


def world_country_catalog_coverage() -> list[dict[str, object]]:
    try:
        import pycountry
    except Exception:
        return []

    catalogs_by_country: dict[str, list[dict[str, object]]] = {}
    for catalog in KNOWN_CATALOGS:
        code = str(catalog.get("country_code") or "").lower()
        if len(code) == 2:
            catalogs_by_country.setdefault(code, []).append(catalog)

    countries = []
    for country in pycountry.countries:
        code = country.alpha_2.lower()
        catalogs = catalogs_by_country.get(code, [])
        countries.append(
            {
                "country_code": code,
                "country": getattr(country, "name", code.upper()),
                "catalog_count": len(catalogs),
                "catalogs": catalogs,
                "status": "configured" if catalogs else "pending",
            }
        )
    return sorted(countries, key=lambda item: str(item["country"]))


def geoservice_catalog_json_url(catalog_url: str) -> str:
    parsed = urlparse(catalog_url)
    if parsed.netloc.endswith("inde.gov.br") and parsed.path.rstrip("/") == "/CatalogoGeoservicos":
        return urljoin(catalog_url, "/api/catalogo/get")
    return catalog_url


def is_inde_catalog_url(catalog_url: str) -> bool:
    parsed = urlparse(catalog_url)
    if parsed.netloc.endswith("inde.gov.br") and parsed.path.rstrip("/") in {"/CatalogoGeoservicos", "/api/catalogo/get"}:
        return True
    return False


def geoservice_catalog_records(payload: object) -> list[object]:
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        value = payload.get("value")
        if isinstance(value, list):
            return value
        records = payload.get("records")
        if isinstance(records, list):
            return records
    raise ValueError("Catalogo de geosservicos nao devolveu uma lista JSON.")


def geoservice_catalog_records_to_services(records: list[object]) -> list[dict[str, object]]:
    services: list[dict[str, object]] = []
    service_fields = [
        ("WMS", "wmsAvailable", "wmsGetCapabilities"),
        ("WFS", "wfsAvailable", "wfsGetCapabilities"),
        ("WCS", "wcsAvailable", "wcsGetCapabilities"),
    ]

    for record in records:
        if not isinstance(record, dict):
            continue
        for service_type, available_key, url_key in service_fields:
            url = record.get(url_key)
            if not record.get(available_key) or not url:
                continue
            services.append(
                {
                    "institution": record.get("descricao") or "Sem descricao",
                    "level": record.get("nivel_no") or "",
                    "service_type": service_type,
                    "url": str(url),
                    "base_url": record.get("url") or "",
                }
            )
    return services


def ensure_capabilities_url(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    has_request = any(key.lower() == "request" for key in query)
    if has_request:
        return url
    separator = "&" if parsed.query else "?"
    service = service_from_query(url)
    params = {"request": "GetCapabilities"}
    if service:
        params["service"] = service
    return f"{url}{separator}{urlencode(params)}"


def service_endpoint_url(url: str) -> str:
    parsed = urlparse(url)
    keep_params = []
    skip = {"service", "request", "version", "typename", "typenames", "layers", "coverage", "coverageid", "identifier", "outputformat"}
    for key, values in parse_qs(parsed.query, keep_blank_values=True).items():
        if key.lower() in skip:
            continue
        for value in values:
            keep_params.append((key, value))
    query = urlencode(keep_params)
    return parsed._replace(query=query).geturl()


def service_from_query(url: str) -> str:
    query = parse_qs(urlparse(url).query)
    for key, values in query.items():
        if key.lower() == "service" and values:
            return values[0].upper()
    return ""


def detect_capabilities_type(url: str, root: ElementTree.Element) -> str:
    query_type = service_from_query(url)
    if query_type in {"WMS", "WFS", "WCS"}:
        return query_type
    root_name = local_name(root.tag).lower()
    if "wms" in root_name or root_name == "wmt_ms_capabilities":
        return "WMS"
    if "wfs" in root_name:
        return "WFS"
    if "wcs" in root_name:
        return "WCS"
    return "OGC"


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def child_text(element: ElementTree.Element, name: str) -> str:
    for child in list(element):
        if local_name(child.tag) == name and child.text:
            return child.text.strip()
    return ""


def direct_children(element: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    return [child for child in list(element) if local_name(child.tag) == name]


def parse_wms_layers(root: ElementTree.Element) -> list[dict[str, object]]:
    resources: list[dict[str, object]] = []
    for layer in root.iter():
        if local_name(layer.tag) != "Layer":
            continue
        name = child_text(layer, "Name")
        if not name:
            continue
        crs_values = []
        for crs_tag in ("CRS", "SRS"):
            crs_values.extend(child.text.strip() for child in direct_children(layer, crs_tag) if child.text)
        resources.append(
            {
                "name": name,
                "title": child_text(layer, "Title"),
                "abstract": child_text(layer, "Abstract"),
                "crs": sorted(set(crs_values)),
            }
        )
    return dedupe_resources(resources)


def parse_wfs_feature_types(root: ElementTree.Element) -> list[dict[str, object]]:
    resources: list[dict[str, object]] = []
    for feature_type in root.iter():
        if local_name(feature_type.tag) != "FeatureType":
            continue
        name = child_text(feature_type, "Name")
        if not name:
            continue
        crs_values = []
        for crs_tag in ("DefaultCRS", "DefaultSRS", "OtherCRS", "OtherSRS", "SRS"):
            crs_values.extend(child.text.strip() for child in direct_children(feature_type, crs_tag) if child.text)
        resources.append(
            {
                "name": name,
                "title": child_text(feature_type, "Title"),
                "abstract": child_text(feature_type, "Abstract"),
                "crs": sorted(set(crs_values)),
            }
        )
    return dedupe_resources(resources)


def parse_wcs_coverages(root: ElementTree.Element) -> list[dict[str, object]]:
    resources: list[dict[str, object]] = []
    for coverage in root.iter():
        tag = local_name(coverage.tag)
        if tag not in {"CoverageSummary", "CoverageOfferingBrief"}:
            continue
        name = child_text(coverage, "CoverageId") or child_text(coverage, "Identifier") or child_text(coverage, "name")
        if not name:
            continue
        resources.append(
            {
                "name": name,
                "title": child_text(coverage, "Title") or child_text(coverage, "label"),
                "abstract": child_text(coverage, "Abstract") or child_text(coverage, "description"),
                "crs": [],
            }
        )
    return dedupe_resources(resources)


def dedupe_resources(resources: list[dict[str, object]]) -> list[dict[str, object]]:
    seen: set[str] = set()
    unique = []
    for resource in resources:
        name = str(resource.get("name") or "")
        if not name or name in seen:
            continue
        seen.add(name)
        unique.append(resource)
    return unique


def describe_collection(base_url: str, collection_id: str) -> dict[str, object]:
    base = base_url.rstrip("/")
    item = fetch_json(f"{base}/collections/{collection_id}")
    return {
        "request_url": f"{base}/collections/{collection_id}",
        "id": item.get("id", collection_id),
        "title": item.get("title"),
        "description": item.get("description"),
        "extent": item.get("extent"),
        "item_type": item.get("itemType"),
        "crs": item.get("crs", []),
        "storage_crs": item.get("storageCrs"),
        "links": item.get("links", []),
    }


def inspect_collection_items(base_url: str, collection_id: str, limit: int = 10) -> dict[str, object]:
    base = base_url.rstrip("/")
    url = f"{base}/collections/{collection_id}/items?{urlencode({'limit': str(limit)})}"
    payload = fetch_json(url)
    features = payload.get("features", [])
    if not isinstance(features, list):
        features = []

    geometry_types = sorted(
        {
            feature.get("geometry", {}).get("type")
            for feature in features
            if isinstance(feature.get("geometry"), dict) and feature.get("geometry", {}).get("type")
        }
    )

    return {
        "request_url": url,
        "collection": collection_id,
        "number_matched": payload.get("numberMatched"),
        "number_returned": payload.get("numberReturned", len(features)),
        "sample_size": len(features),
        "geometry_types": geometry_types,
        "properties": summarize_properties(features),
        "features": features,
    }


def summarize_properties(features: list[dict[str, object]]) -> list[dict[str, object]]:
    summary: dict[str, dict[str, object]] = {}
    for feature in features:
        properties = feature.get("properties", {})
        if not isinstance(properties, dict):
            continue
        for key, value in properties.items():
            item = summary.setdefault(
                key,
                {"name": key, "types": set(), "examples": [], "non_null_count": 0},
            )
            if value is not None:
                item["non_null_count"] += 1
                item["types"].add(type(value).__name__)
                if len(item["examples"]) < 3 and value not in item["examples"]:
                    item["examples"].append(value)

    return [
        {
            "name": item["name"],
            "types": sorted(item["types"]),
            "examples": item["examples"],
            "non_null_count": item["non_null_count"],
        }
        for item in sorted(summary.values(), key=lambda value: value["name"])
    ]


def query_features_at_point(
    base_url: str,
    collection_id: str,
    x: float,
    y: float,
    source_crs: str,
    output_crs: str | None = None,
    limit: int = 5,
) -> dict[str, object]:
    base = base_url.rstrip("/")
    params: dict[str, str] = {
        "bbox": f"{x},{y},{x},{y}",
        "bbox-crs": source_crs,
        "limit": str(limit),
    }
    accepted_crs = supported_output_crs(base, collection_id, output_crs)
    if accepted_crs:
        params["crs"] = accepted_crs

    url = f"{base}/collections/{collection_id}/items?{urlencode(params)}"
    payload = fetch_json(url)
    return {
        "request_url": url,
        "output_crs": accepted_crs or CRS84_URI,
        "feature_count": len(payload.get("features", [])) if isinstance(payload.get("features"), list) else None,
        "response": payload,
    }


def query_features_by_bbox(
    base_url: str,
    collection_id: str,
    bbox: list[float],
    bbox_crs: str,
    output_crs: str | None = None,
    limit: int = 20,
) -> dict[str, object]:
    base = base_url.rstrip("/")
    params: dict[str, str] = {
        "bbox": ",".join(str(value) for value in bbox),
        "bbox-crs": bbox_crs,
        "limit": str(limit),
    }
    accepted_crs = supported_output_crs(base, collection_id, output_crs)
    if accepted_crs:
        params["crs"] = accepted_crs

    url = f"{base}/collections/{collection_id}/items?{urlencode(params)}"
    payload = fetch_json(url)
    return {
        "request_url": url,
        "output_crs": accepted_crs or CRS84_URI,
        "feature_count": len(payload.get("features", [])) if isinstance(payload.get("features"), list) else None,
        "response": payload,
    }


def supported_output_crs(base_url: str, collection_id: str, output_crs: str | None) -> str | None:
    """Devolve o URI do CRS pedido, ou None se a colecao nao o disponibilizar."""
    if not output_crs:
        return None
    requested = normalize_crs(output_crs)
    supported = get_collection_crs(base_url, collection_id)["supported_crs"] or []
    return requested if requested in supported or "#/crs" in supported else None


def get_collection_crs(base_url: str, collection_id: str) -> dict[str, object]:
    base = base_url.rstrip("/")
    collection = fetch_json(f"{base}/collections/{collection_id}")
    return {
        "id": collection.get("id", collection_id),
        "storage_crs": collection.get("storageCrs"),
        "supported_crs": collection.get("crs", []),
    }

