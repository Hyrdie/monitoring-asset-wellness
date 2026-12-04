import gzip
import json
import os
from pathlib import Path

import pytest

from backend import workbook

SEED = Path(__file__).resolve().parents[1] / "seed" / "2026-12-02.json.gz"


def test_parse_rules(workbook_bytes):
    data = workbook.parse(workbook_bytes, "2026-12-02")
    maximo = {r["kks"]: r for r in data["maximo"]}
    pump = maximo["BS01AAA10GH001-001"]
    assert (pump["plant"], pump["unit"]) == ("Singkarak", "Unit 1")
    assert pump["install"] == "2000-01-01T00:00:00"
    assert pump["systems"] == ["Hydro Turbine/Pump"]  # FO cause code overrides the parent description
    assert maximo["BS01AAA10GH002-001"]["systems"] == ["PUMP SYSTEM"]
    assert maximo["BB00AAA10GH001-001"]["systems"] == []  # self-parent
    assert (maximo["BT"]["plant"], maximo["BT"]["unit"]) == ("", "Unit tidak diketahui")

    units = {r["kks"]: r for r in data["unitRows"]}
    assert [r["kks"][:2] for r in data["unitRows"]] == ["BB", "BS", "BS"]  # sheet order BB, BS, BM
    assert units["BS01AAA10GH001-001"]["desc"] == "(ASSET) PUMP"
    assert units["BS01AAA10GH001-001"]["points"] == ["Ada riwayat FO", "Ada ≥2 SR"]
    assert units["BS01AAA10GH001-001"]["actionFO"] is True
    # Only one non-cancelled SR, so the "≥2 SR" point is dropped.
    assert units["BS01AAA10GH002-001"]["points"] == ["a", "b"]
    assert units["BS01AAA10GH002-001"]["sheetAge"] == "20 tahun"

    assert [r["kks"] for r in data["fo"]] == ["BS01AAA10GH001-001", "BS02ZZZ10GH001-001"]
    assert data["fo"][0]["desc"] == "TRIP"
    assert [r["id"] for r in data["sr"]] == ["SR-1", "SR-2", "SR-3"]
    assert data["observedMonths"] == ["2026-05", "2026-06", "2026-07"]
    assert {(r["kind"], r["kks"]) for r in data["issues"]} == {
        ("Wellness MAXIMO kosong/tidak valid", "BS01AAA10"),
        ("Wellness MAXIMO kosong/tidak valid", "BT"),
        ("PLTA belum terpetakan", "BT"),
        ("FO tanpa pasangan MAXIMO", "BS02ZZZ10GH001-001"),
    }
    assert [r["kks"] for r in workbook.priority(data["unitRows"])] == ["BS01AAA10GH001-001"]


def test_missing_sheet_is_rejected():
    from openpyxl import Workbook
    from io import BytesIO
    buffer = BytesIO()
    Workbook().save(buffer)
    with pytest.raises(ValueError, match="Sheet tidak ditemukan"):
        workbook.parse(buffer.getvalue(), "2026-12-02")


@pytest.mark.skipif(not os.getenv("WORKBOOK_PATH"), reason="set WORKBOOK_PATH to the 2 Dec 2026 CHECK DATA.xlsx")
def test_real_workbook_matches_seed():
    seed = json.load(gzip.open(SEED, "rt", encoding="utf8"))
    data = workbook.parse(Path(os.environ["WORKBOOK_PATH"]).read_bytes(), seed["snapshot"])
    data["priority"] = workbook.priority(data["unitRows"])
    data["history"] = workbook.history([(seed["snapshot"], data["unitRows"])])
    for key in seed:
        assert data[key] == seed[key], key
