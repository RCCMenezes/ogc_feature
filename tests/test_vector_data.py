import json

import geopandas as gpd
import pandas as pd
from shapely.geometry import Point

from ogc_locator.vector_data import convert_vector_file, driver_for_output
from ogc_locator.web import json_safe


def test_driver_for_output_gpkg(tmp_path):
    assert driver_for_output(tmp_path / "dados.gpkg") == "GPKG"


def test_driver_for_output_shapefile(tmp_path):
    assert driver_for_output(tmp_path / "dados.shp") == "ESRI Shapefile"


def test_file_with_dates_and_empty_values_gives_valid_json(tmp_path):
    source = tmp_path / "entrada.gpkg"
    gpd.GeoDataFrame(
        {"data": pd.to_datetime(["2024-01-02", None]), "valor": [1.5, None]},
        geometry=[Point(-9.1, 38.7), Point(-9.2, 38.8)],
        crs=4326,
    ).to_file(source)
    result = convert_vector_file(str(source), str(tmp_path / "saida.gpkg"), "EPSG:3763")

    assert result["feature_count"] == 2
    json.dumps(json_safe(result), allow_nan=False)
