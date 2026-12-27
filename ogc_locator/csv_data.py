from __future__ import annotations

import csv
from pathlib import Path

from .crs import normalize_crs, transform_point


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
    src = Path(input_path).expanduser().resolve()
    dst = Path(output_path).expanduser().resolve()
    if not src.exists():
        raise ValueError(f"CSV de entrada nao existe: {src}")

    source = normalize_crs(source_crs)
    target = normalize_crs(target_crs)
    dst.parent.mkdir(parents=True, exist_ok=True)

    converted_count = 0
    before_features: list[dict[str, object]] = []
    after_features: list[dict[str, object]] = []
    with src.open("r", newline="", encoding="utf-8-sig") as input_file:
        reader = csv.DictReader(input_file)
        if not reader.fieldnames:
            raise ValueError("CSV sem cabecalho.")
        if x_column not in reader.fieldnames or y_column not in reader.fieldnames:
            raise ValueError("As colunas X/Y indicadas nao existem no CSV.")

        fieldnames = list(reader.fieldnames)
        for column in (output_x_column, output_y_column):
            if column not in fieldnames:
                fieldnames.append(column)

        with dst.open("w", newline="", encoding="utf-8") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=fieldnames)
            writer.writeheader()
            for row in reader:
                x = float(row[x_column])
                y = float(row[y_column])
                tx, ty = transform_point(x, y, source, target)
                if converted_count < 500:
                    props = {key: value for key, value in row.items() if key not in {x_column, y_column}}
                    preview_x, preview_y = transform_point(x, y, source, "EPSG:4326")
                    after_x, after_y = transform_point(tx, ty, target, "EPSG:4326")
                    before_features.append(point_feature(preview_x, preview_y, props))
                    after_features.append(point_feature(after_x, after_y, props))
                row[output_x_column] = tx
                row[output_y_column] = ty
                writer.writerow(row)
                converted_count += 1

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
        "preview": {
            "before": {"type": "FeatureCollection", "features": before_features},
            "after": {"type": "FeatureCollection", "features": after_features},
        },
    }


def point_feature(x: float, y: float, properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "Feature",
        "properties": properties,
        "geometry": {
            "type": "Point",
            "coordinates": [x, y],
        },
    }
