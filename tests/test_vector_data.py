from ogc_locator.vector_data import driver_for_output


def test_driver_for_output_gpkg(tmp_path):
    assert driver_for_output(tmp_path / "dados.gpkg") == "GPKG"


def test_driver_for_output_shapefile(tmp_path):
    assert driver_for_output(tmp_path / "dados.shp") == "ESRI Shapefile"
