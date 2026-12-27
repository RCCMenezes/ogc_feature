import pytest

from ogc_locator.csv_data import convert_csv_file, parse_number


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


def convert(src, dst):
    return convert_csv_file(str(src), str(dst), "longitude", "latitude", target_crs="EPSG:3763")


def test_csv_can_be_saved_over_itself(tmp_path):
    src = tmp_path / "pontos.csv"
    src.write_text("nome,longitude,latitude\n" + "ponto,-9.1,38.7\n" * 2000, encoding="utf-8")

    assert convert(src, src)["row_count"] == 2000
    assert len(src.read_text(encoding="utf-8").splitlines()) == 2001


def test_portuguese_csv_keeps_its_format(tmp_path):
    src = tmp_path / "pontos.csv"
    src.write_bytes("nome;longitude;latitude\r\nSetúbal;-8,89;38,52\r\n".encode("cp1252"))
    convert(src, tmp_path / "saida.csv")

    header, row = (tmp_path / "saida.csv").read_text(encoding="cp1252").splitlines()
    assert header == "nome;longitude;latitude;x_converted;y_converted"
    assert row.startswith("Setúbal;-8,89;38,52;-")
    assert "." not in row


def test_rows_without_coordinates_are_kept_and_reported(tmp_path):
    src = tmp_path / "pontos.csv"
    src.write_text("nome,longitude,latitude\nA,-9.1,38.7\nB,,\nC,x,38.7\nD,-9.2,38.8\n", encoding="utf-8")
    result = convert(src, tmp_path / "saida.csv")

    assert result["row_count"] == 2
    assert result["skipped_lines"] == [3, 4]
    assert (tmp_path / "saida.csv").read_text(encoding="utf-8").splitlines()[2] == "B,,,,"


def test_failed_conversion_leaves_existing_output_untouched(tmp_path):
    src = tmp_path / "pontos.csv"
    dst = tmp_path / "saida.csv"
    src.write_text("nome,longitude,latitude\nA,,\n", encoding="utf-8")
    dst.write_text("original", encoding="utf-8")

    with pytest.raises(ValueError):
        convert(src, dst)
    assert dst.read_text(encoding="utf-8") == "original"
    assert len(list(tmp_path.iterdir())) == 2


@pytest.mark.parametrize(
    ("text", "number"),
    [("-9,1393", -9.1393), ("-9.1393", -9.1393), ("4.285.999,5", 4285999.5), ("4,285,999.5", 4285999.5), ("487 884", 487884)],
)
def test_parse_number(text, number):
    assert parse_number(text) == number
