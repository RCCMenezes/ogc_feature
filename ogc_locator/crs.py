from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable


CRS84_URI = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"


@dataclass(frozen=True)
class CrsCandidate:
    crs: str
    confidence: float
    reason: str


@dataclass(frozen=True)
class CrsSuggestion:
    crs: str
    code: str
    name: str
    category: str
    use_case: str
    area_name: str
    area_bounds: tuple[float, float, float, float]
    projection_method: str | None
    score: float


def normalize_crs(value: str) -> str:
    raw = value.strip()
    upper = raw.upper()

    if upper in {"CRS84", "OGC:CRS84"}:
        return CRS84_URI

    if upper.startswith("EPSG:"):
        return f"http://www.opengis.net/def/crs/EPSG/0/{upper.split(':', 1)[1]}"

    if "opengis.net/def/crs" in raw:
        return raw

    if upper.isdigit():
        return f"http://www.opengis.net/def/crs/EPSG/0/{upper}"

    return raw


def to_pyproj_crs(value: str) -> str:
    normalized = normalize_crs(value)
    if normalized == CRS84_URI:
        return "EPSG:4326"

    marker = "/def/crs/EPSG/0/"
    if marker in normalized:
        return f"EPSG:{normalized.rsplit('/', 1)[-1]}"

    return value


def detect_crs_candidates(x: float, y: float, context: str | None = None) -> list[CrsCandidate]:
    candidates: list[CrsCandidate] = []
    context_key = normalize_context(context)

    if -180 <= x <= 180 and -90 <= y <= 90:
        confidence = 0.95
        if context_key:
            confidence = 0.9
        candidates.append(
            CrsCandidate(
                crs=CRS84_URI,
                confidence=confidence,
                reason="Os valores encaixam em longitude/latitude.",
            )
        )

    if -180 <= y <= 180 and -90 <= x <= 90:
        candidates.append(
            CrsCandidate(
                crs="http://www.opengis.net/def/crs/EPSG/0/4326",
                confidence=0.65,
                reason="Os valores tambem podem representar latitude/longitude com eixos invertidos.",
            )
        )

    if -130_000 <= x <= 170_000 and -300_000 <= y <= 300_000:
        confidence = 0.75
        reason = "Os valores encaixam no intervalo tipico de PT-TM06/ETRS89 em Portugal continental."
        if context_key == "portugal":
            confidence = 0.92
            reason = "Os valores e o contexto Portugal apontam para PT-TM06/ETRS89."
        candidates.append(
            CrsCandidate(
                crs="http://www.opengis.net/def/crs/EPSG/0/3763",
                confidence=confidence,
                reason=reason,
            )
        )

    if -20_037_508 <= x <= 20_037_508 and -20_037_508 <= y <= 20_037_508:
        confidence = 0.55
        if abs(x) > 180 or abs(y) > 90:
            confidence = 0.7
        candidates.append(
            CrsCandidate(
                crs="http://www.opengis.net/def/crs/EPSG/0/3857",
                confidence=confidence,
                reason="Os valores cabem no dominio global de Web Mercator.",
            )
        )

    if 0 <= x <= 1_300_000 and 6_000_000 <= y <= 7_200_000:
        confidence = 0.72
        reason = "Os valores encaixam no dominio de Lambert-93 para Franca metropolitana."
        if context_key == "france":
            confidence = 0.9
            reason = "Os valores e o contexto Franca apontam para RGF93 / Lambert-93."
        candidates.append(
            CrsCandidate(
                crs="http://www.opengis.net/def/crs/EPSG/0/2154",
                confidence=confidence,
                reason=reason,
            )
        )

    # Zonas CC42 a CC50: a ordenada na latitude central e 1 200 000 m na CC42 e sobe 1 000 000 m por zona.
    cc_zone = 41 + round((y - 200_000) / 1_000_000)
    if 1_100_000 <= x <= 2_300_000 and 42 <= cc_zone <= 50 and abs(y - 200_000 - (cc_zone - 41) * 1_000_000) <= 250_000:
        confidence = 0.62
        reason = "Os valores encaixam em coordenadas France Conic Conformal."
        if context_key == "france":
            confidence = 0.78
            reason = "Os valores e o contexto Franca apontam para uma zona France Conic Conformal."
        candidates.append(
            CrsCandidate(
                crs=f"http://www.opengis.net/def/crs/EPSG/0/{3900 + cc_zone}",
                confidence=confidence,
                reason=reason,
            )
        )

    if 100_000 <= x <= 900_000 and 3_500_000 <= y <= 5_500_000:
        epsg_codes = ("25829", "25830", "32629", "32630")
        if context_key == "spain":
            epsg_codes = ("25829", "25830", "25831", "32629", "32630", "32631")
        elif context_key == "portugal":
            epsg_codes = ("25829", "32629")
        elif context_key == "france":
            epsg_codes = ("25830", "25831", "32630", "32631")

        for epsg in epsg_codes:
            confidence = 0.55
            reason = "Os valores encaixam em coordenadas UTM no hemisferio norte."
            if context_key in {"portugal", "spain", "france"} and epsg.startswith("258"):
                confidence = 0.8
                reason = "Os valores e o contexto regional apontam para UTM ETRS89."
            candidates.append(
                CrsCandidate(
                    crs=f"http://www.opengis.net/def/crs/EPSG/0/{epsg}",
                    confidence=confidence,
                    reason=reason,
                )
            )

    return sorted(candidates, key=lambda candidate: candidate.confidence, reverse=True)


def normalize_context(context: str | None) -> str | None:
    if not context:
        return None

    value = context.strip().lower()
    if not value:
        return None

    portugal_terms = ("portugal", "lisboa", "porto", "braga", "coimbra", "faro", "setubal", "aveiro")
    spain_terms = ("spain", "espanha", "madrid", "barcelona", "valencia", "sevilla", "galicia")
    france_terms = ("france", "franca", "frança", "bretagne", "rennes", "brest", "nantes", "paris")

    if any(term in value for term in portugal_terms):
        return "portugal"
    if any(term in value for term in spain_terms):
        return "spain"
    if any(term in value for term in france_terms):
        return "france"

    return value


def choose_source_crs(
    x: float,
    y: float,
    explicit_crs: str | None,
    context: str | None = None,
    area: list[float] | None = None,
) -> tuple[str, list[CrsCandidate]]:
    """Escolhe o CRS de origem.

    `area` e a bbox (oeste, sul, leste, norte) do local indicado em `context`. Com ela, so
    sao aceites os CRS que colocam o ponto dentro do local.
    """
    if explicit_crs:
        crs = normalize_crs(explicit_crs)
        return crs, [CrsCandidate(crs=crs, confidence=1.0, reason="CRS indicado pelo utilizador.")]

    if not context and -180 <= x <= 180 and -90 <= y <= 90:
        return CRS84_URI, [
            CrsCandidate(
                crs=CRS84_URI,
                confidence=0.5,
                reason="Sem CRS, local ou referencia; assumido WGS84/CRS84 por defeito.",
            )
        ]

    is_projected = abs(x) > 180 or abs(y) > 90
    if area and is_projected:
        in_area = detect_crs_in_area(x, y, area)
        if in_area and not has_distant_rivals(x, y, in_area):
            return in_area[0].crs, in_area

    candidates = detect_crs_candidates(x, y, context)
    if not candidates:
        raise ValueError("Nao foi possivel identificar o CRS. Indique o CRS de origem.")

    known_country = normalize_context(context) in {"portugal", "spain", "france"}
    could_be_utm = 100_000 <= x <= 900_000 and 0 <= y <= 10_000_000
    guessed_web_mercator = candidates[0].crs.endswith("/3857") and (
        area is not None or (could_be_utm and not known_country)
    )
    if is_projected and (guessed_web_mercator or has_distant_rivals(x, y, candidates)):
        raise ValueError(
            "Nao foi possivel saber o CRS: estas coordenadas servem em varios sistemas (por exemplo, em varios "
            "fusos UTM) ou nao caem no local indicado. Indique a cidade ou escolha o CRS de origem."
        )

    return candidates[0].crs, candidates


def detect_crs_in_area(x: float, y: float, area: list[float], limit: int = 6) -> list[CrsCandidate]:
    """CRS da base EPSG que colocam o ponto dentro da area, do mais para o menos indicado."""
    west, south, east, north = area
    pad = 0.1
    found: list[CrsCandidate] = []
    suggestions = suggest_crs_for_area(west, south, east, north, limit=1000)
    for suggestion in sorted(suggestions, key=lambda item: not is_current_crs(item.name)):
        try:
            lon, lat = transform_point(x, y, suggestion.crs, CRS84_URI)
        except Exception:
            continue
        if west - pad <= lon <= east + pad and south - pad <= lat <= north + pad:
            found.append(
                CrsCandidate(
                    crs=suggestion.crs,
                    confidence=0.6 if found else 0.95,
                    reason=f"{suggestion.name}: coloca o ponto dentro do local indicado.",
                )
            )
    if found and has_distant_rivals(x, y, [CrsCandidate(item.crs, 1.0, item.reason) for item in found]):
        return [CrsCandidate(item.crs, 0.5, item.reason) for item in found]
    return found[:limit]


def is_current_crs(name: str) -> bool:
    """Datum em uso e eixos na ordem habitual (os nomes com «N-E» trocam os eixos)."""
    current = ("ETRS89 /", "SIRGAS 2000 /", "RGF93 v1 /", "NAD83(2011) /", "JGD2011 /", "GDA2020 /", "WGS 84 /")
    return name.startswith(current) and "N-E" not in name


def has_distant_rivals(x: float, y: float, candidates: list[CrsCandidate], tolerance: float = 0.5) -> bool:
    """Indica se ha outro CRS com a mesma confianca que poe o ponto noutro sitio (tolerancia em graus)."""
    lon, lat = transform_point(x, y, candidates[0].crs, CRS84_URI)
    for rival in candidates[1:]:
        if rival.confidence < candidates[0].confidence:
            continue
        rival_lon, rival_lat = transform_point(x, y, rival.crs, CRS84_URI)
        if abs(rival_lon - lon) > tolerance or abs(rival_lat - lat) > tolerance:
            return True
    return False


@lru_cache(maxsize=512)
def get_transformer(source: str, target: str):
    try:
        from pyproj import Transformer
    except ImportError as exc:
        raise RuntimeError("Instale pyproj para converter coordenadas: pip install pyproj") from exc

    return Transformer.from_crs(source, target, always_xy=True)


def transform_point(x: float, y: float, source_crs: str, target_crs: str) -> tuple[float, float]:
    result = get_transformer(to_pyproj_crs(source_crs), to_pyproj_crs(target_crs)).transform(x, y)
    if not all(math.isfinite(value) for value in result):
        raise ValueError(f"As coordenadas {x}, {y} estao fora do dominio do CRS indicado.")
    return result


def candidates_to_dict(candidates: Iterable[CrsCandidate]) -> list[dict[str, object]]:
    return [
        {
            "crs": candidate.crs,
            "confidence": candidate.confidence,
            "reason": candidate.reason,
        }
        for candidate in candidates
    ]


def suggest_crs_for_area(
    west: float,
    south: float,
    east: float,
    north: float,
    limit: int = 12,
) -> list[CrsSuggestion]:
    try:
        from pyproj import database
        from pyproj.aoi import AreaOfInterest
    except ImportError as exc:
        raise RuntimeError("Instale pyproj para consultar a base EPSG.") from exc

    if west > east:
        west, east = east, west
    if south > north:
        south, north = north, south

    aoi = AreaOfInterest(west, south, east, north)
    infos = database.query_crs_info(
        auth_name="EPSG",
        pj_types="PROJECTED_CRS",
        area_of_interest=aoi,
        contains=False,
        allow_deprecated=False,
    )

    suggestions = dedupe_suggestions(
        crs_info_to_suggestion(info, west, south, east, north) for info in infos
    )
    suggestions = [item for item in suggestions if item.score > 0]
    suggestions.sort(key=lambda item: item.score, reverse=True)
    return suggestions[:limit]


def suggest_crs_for_point(lon: float, lat: float, limit: int = 12) -> list[CrsSuggestion]:
    pad = 0.05
    return suggest_crs_for_area(lon - pad, lat - pad, lon + pad, lat + pad, limit=limit)


def crs_suggestions_to_dict(suggestions: Iterable[CrsSuggestion]) -> list[dict[str, object]]:
    return [
        {
            "crs": item.crs,
            "code": item.code,
            "name": item.name,
            "category": item.category,
            "use_case": item.use_case,
            "area_name": item.area_name,
            "area_bounds": item.area_bounds,
            "projection_method": item.projection_method,
            "score": round(item.score, 4),
        }
        for item in suggestions
    ]


def dedupe_suggestions(suggestions: Iterable[CrsSuggestion]) -> list[CrsSuggestion]:
    best_by_code: dict[str, CrsSuggestion] = {}
    for suggestion in suggestions:
        current = best_by_code.get(suggestion.code)
        if current is None or suggestion.score > current.score:
            best_by_code[suggestion.code] = suggestion
    return list(best_by_code.values())


def crs_info_to_suggestion(info, west: float, south: float, east: float, north: float) -> CrsSuggestion:
    area = info.area_of_use
    area_bounds = (area.west, area.south, area.east, area.north)
    category, use_case = classify_crs(info.name, area.name, getattr(info, "projection_method_name", None))
    score = score_area(area_bounds, west, south, east, north, info.name, area.name)
    score += france_cc_zone_bonus(str(info.code), info.name, area_bounds, south, north)
    return CrsSuggestion(
        crs=f"http://www.opengis.net/def/crs/{info.auth_name}/0/{info.code}",
        code=f"{info.auth_name}:{info.code}",
        name=info.name,
        category=category,
        use_case=use_case,
        area_name=area.name,
        area_bounds=area_bounds,
        projection_method=getattr(info, "projection_method_name", None),
        score=score,
    )


def france_cc_zone_bonus(
    code: str,
    name: str,
    area_bounds: tuple[float, float, float, float],
    south: float,
    north: float,
) -> float:
    text = name.lower()
    if "rgf93" not in text or " / cc" not in text:
        return 0.0

    _, area_south, _, area_north = area_bounds
    center_lat = (south + north) / 2
    if not area_south <= center_lat <= area_north:
        return 0.0

    bonus = 0.18
    if text.startswith("rgf93 v1 / cc"):
        bonus += 0.08

    expected = 3900 + int(center_lat) + 1
    if code == str(expected):
        bonus += 0.16

    return bonus


def classify_crs(name: str, area_name: str, projection_method: str | None) -> tuple[str, str]:
    text = f"{name} {area_name} {projection_method or ''}".lower()

    if any(term in text for term in ("web mercator", "pseudo-mercator")):
        return "web_global", "Mapas web e tiles. Conveniente para visualizacao, fraco para medicao rigorosa."

    if any(term in text for term in ("world", "global", "hemisphere", "glance", "equi7")):
        return "global_regional", "Analise global ou regional ampla. Normalmente nao e o melhor para cadastro local."

    if "utm zone" in text:
        return "utm", "Trabalho regional em metros dentro de uma zona UTM. Bom compromisso para dados locais."

    if any(term in text for term in ("cadastre", "cadastral", "engineering survey", "topographic")):
        return "cadastre_engineering", "Cadastro, engenharia, topografia e medicao local com maior rigor."

    if any(term in text for term in ("lambert", "national", "france", "portugal", "brazil", "japan", "spain")):
        return "national_official", "Sistema nacional/oficial ou de cobertura territorial ampla."

    if any(term in text for term in ("ed50", "tokyo /", "sad69", "corrego alegre", "ntf", "datum 73")):
        return "legacy", "Sistema historico ou legado. Use quando os dados originais vierem nesse datum."

    return "other_projected", "CRS projetado aplicavel a area, mas confirme o uso pretendido nos metadados EPSG."


def score_area(
    area_bounds: tuple[float, float, float, float],
    west: float,
    south: float,
    east: float,
    north: float,
    name: str,
    area_name: str,
) -> float:
    area_west, area_south, area_east, area_north = area_bounds
    if not boxes_intersect(area_west, area_south, area_east, area_north, west, south, east, north):
        return 0

    aoi_area = max((east - west) * (north - south), 0.0001)
    crs_area = max((area_east - area_west) * (area_north - area_south), 0.0001)
    compactness = min(aoi_area / crs_area, 1.0)
    contains = (
        area_west <= west
        and area_east >= east
        and area_south <= south
        and area_north >= north
    )

    score = 0.45 if contains else 0.25
    score += min(compactness * 8, 0.35)

    text = f"{name} {area_name}".lower()
    if "world" in text or "global" in text or "hemisphere" in text:
        score -= 0.18
    if "utm zone" in text:
        score += 0.08
    if any(term in text for term in ("rgf93", "etrs89", "sirgas 2000", "jgd2011", "wgs 84")):
        score += 0.06
    if any(term in text for term in ("ed50", "tokyo /", "sad69", "corrego alegre")):
        score -= 0.08
    if "cadastre" in text or "engineering survey" in text or "topographic" in text:
        score += 0.08
    if any(term in text for term in ("web mercator", "pseudo-mercator")):
        score -= 0.22

    return max(score, 0)


def boxes_intersect(
    west_a: float,
    south_a: float,
    east_a: float,
    north_a: float,
    west_b: float,
    south_b: float,
    east_b: float,
    north_b: float,
) -> bool:
    return west_a <= east_b and east_a >= west_b and south_a <= north_b and north_a >= south_b
