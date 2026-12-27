from ogc_locator.csv_data import convert_csv_file


def test_convert_csv_file(tmp_path):
    src = tmp_path / "pontos.csv"
    dst = tmp_path / "pontos_convertidos.csv"
    src.write_text("nome,longitude,latitude\nLisboa,-9.1393,38.7223\n", encoding="utf-8")

    result = convert_csv_file(
        str(src),
        str(dst),
        "longitude",
        "latitude",
        target_crs="EPSG:3763",
        source_crs="EPSG:4326",
    )

    assert result["row_count"] == 1
    assert dst.exists()
    assert "x_converted" in dst.read_text(encoding="utf-8")
