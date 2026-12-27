from __future__ import annotations

import csv
import os
import tempfile
from pathlib import Path

from .crs import normalize_crs, transform_point


PREVIEW_LIMIT = 500


def convert_csv_file(
    input_path: str,
    output_path: str,
    x_column: str,
    y_column: str,
    target_crs: str,
    source_crs: str = "EPSG:4326",
    output_x_column: str = "x_converted",
    output_y_column: str = "y_converted",
) -> dict[str, object]:
    """Converte um CSV, mantendo o separador, a virgula decimal e a codificacao de origem.

    As linhas sem coordenadas validas ficam no ficheiro, com as colunas convertidas vazias.
    """
    src = Path(input_path).expanduser().resolve()
    dst = Path(output_path).expanduser().resolve()
    if not src.exists():
        raise ValueError(f"CSV de entrada nao existe: {src}")

    source = normalize_crs(source_crs)
    target = normalize_crs(target_crs)
    encoding = detect_encoding(src)

    converted_count = 0
    skipped_lines: list[int] = []
    before_features: list[dict[str, object]] = []
    after_features: list[dict[str, object]] = []

    # Grava num ficheiro temporario: a entrada pode ser o proprio destino, e um erro nao deixa restos.
    dst.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".ogc_", suffix=".tmp", dir=dst.parent)
    try:
        with (
            src.open("r", newline="", encoding=encoding) as input_file,
            os.fdopen(descriptor, "w", newline="", encoding=encoding) as output_file,
        ):
            delimiter = detect_delimiter(input_file.readline())
            input_file.seek(0)
            reader = csv.DictReader(input_file, delimiter=delimiter)
            if not reader.fieldnames:
                raise ValueError("CSV sem cabecalho.")
            if x_column not in reader.fieldnames or y_column not in reader.fieldnames:
                raise ValueError(
                    f"As colunas {x_column} e {y_column} nao existem no CSV. "
                    f"Colunas encontradas: {', '.join(reader.fieldnames)}"
                )

            fieldnames = list(reader.fieldnames)
            for column in (output_x_column, output_y_column):
                if column not in fieldnames:
                    fieldnames.append(column)

            writer = csv.DictWriter(output_file, fieldnames=fieldnames, delimiter=delimiter, extrasaction="ignore")
            writer.writeheader()
            for row in reader:
                try:
                    x = parse_number(row[x_column])
                    y = parse_number(row[y_column])
                    tx, ty = transform_point(x, y, source, target)
                except ValueError:
                    row[output_x_column] = row[output_y_column] = ""
                    writer.writerow(row)
                    skipped_lines.append(reader.line_num)
                    continue

                if converted_count < PREVIEW_LIMIT:
                    props = {
                        str(key): value for key, value in row.items() if key not in {x_column, y_column, None}
                    }
                    before_features.append(point_feature(*transform_point(x, y, source, "EPSG:4326"), props))
                    after_features.append(point_feature(*transform_point(tx, ty, target, "EPSG:4326"), props))
                decimal_comma = "," in row[x_column] or "," in row[y_column]
                row[output_x_column] = format_number(tx, decimal_comma)
                row[output_y_column] = format_number(ty, decimal_comma)
                writer.writerow(row)
                converted_count += 1

        if not converted_count:
            raise ValueError("Nenhuma linha do CSV tem coordenadas validas para o CRS de origem.")
        os.replace(temporary, dst)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise

    return {
        "input_path": str(src),
        "output_path": str(dst),
        "source_crs": source,
        "target_crs": target,
        "x_column": x_column,
        "y_column": y_column,
        "output_x_column": output_x_column,
        "output_y_column": output_y_column,
        "row_count": converted_count,
        "skipped_count": len(skipped_lines),
        "skipped_lines": skipped_lines[:50],
        "preview": {
            "before": {"type": "FeatureCollection", "features": before_features},
            "after": {"type": "FeatureCollection", "features": after_features},
        },
    }


def detect_encoding(path: Path) -> str:
    """UTF-8, ou Windows-1252 para os CSV gravados pelo Excel em portugues."""
    with path.open("rb") as file:
        if file.read(3) == b"\xef\xbb\xbf":
            return "utf-8-sig"
    try:
        with path.open("r", encoding="utf-8") as file:
            while file.read(1 << 20):
                pass
        return "utf-8"
    except UnicodeDecodeError:
        return "cp1252"


def detect_delimiter(header: str) -> str:
    return max((",", ";", "\t"), key=header.count)


def parse_number(value: str | None) -> float:
    """Le numeros com ponto ou virgula decimal, com ou sem separador de milhares."""
    text = (value or "").strip().replace(" ", "").replace("\u00a0", "")
    if "," in text and "." in text:
        thousands = "." if text.rfind(",") > text.rfind(".") else ","
        text = text.replace(thousands, "")
    for separator in (",", "."):
        if text.count(separator) > 1:
            text = text.replace(separator, "")
    return float(text.replace(",", "."))


def format_number(value: float, decimal_comma: bool) -> str:
    text = repr(float(value))
    return text.replace(".", ",") if decimal_comma else text


def point_feature(x: float, y: float, properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "Feature",
        "properties": properties,
        "geometry": {
            "type": "Point",
            "coordinates": [x, y],
        },
    }
