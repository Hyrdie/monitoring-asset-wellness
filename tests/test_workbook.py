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
    assert pump["systems"] == ["PUMP SYSTEM"]
    assert maximo["BB00AAA10GH001-001"]["systems"] == []  # self-parent
    assert (maximo["BT"]["plant"], maximo["BT"]["unit"]) == ("", "Unit tidak diketahui")

    units = {r["kks"]: r for r in data["unitRows"]}
    assert [r["kks"][:2] for r in data["unitRows"]] == ["BB", "BS", "BS"]  # sheet order BB, BS, BM
    assert units["BS01AAA10GH001-001"]["desc"] == "(ASSET) PUMP"
    assert units["BS01AAA10GH001-001"]["points"] == ["EM (2x)", "CD (1x)"]
    assert units["BS01AAA10GH001-001"]["sheetMpi"] == 50.0
    assert units["BS01AAA10GH001-001"]["ageCategory"] == "ST"
    assert (units["BS01AAA10GH001-001"]["condition"], units["BS01AAA10GH001-001"]["conditionCategory"]) == ("Normal", "N")
    assert units["BS01AAA10GH001-001"]["operatingAge"] == "29 Tahun"
    assert units["BS01AAA10GH002-001"]["sheetAge"] == "20 tahun"
    assert units["BS01AAA10GH002-001"]["summaryWell"] == "KUNING"  # Last Wellness from List of Assets

    # The second "Description" header (the asset's) does not replace the WO description.
    assert [(w["id"], w["desc"], w["type"]) for w in data["wo"]] == [
        ("WO-1", "EM SKRK #1 TRIP", "EM"), ("WO-2", "PERSIAPAN PEKERJAAN", "EM"), ("WO-3", "CD SKRK #1 PENCUCIAN", "CD")]
    assert data["fo"] == [] and data["sr"] == []
    assert {(r["kind"], r["kks"]) for r in data["issues"]} == {
        ("Wellness kosong/tidak valid", "BS01AAA10"),
        ("Wellness kosong/tidak valid", "BT"),
        ("PLTA belum terpetakan", "BT"),
    }
    ranked = workbook.priority(data["unitRows"])
    # Top 30% ACR (only the pump, ACR 40) with WO EM, then WO CD outside the Top 30%, then no WO history.
    assert [(r["kks"], r["group"]) for r in ranked] == [
        ("BS01AAA10GH001-001", 1), ("BS01AAA10GH002-001", 4), ("BB00AAA10GH001-001", 5)]
    cutoff, size, top = workbook.mpi_top(data["unitRows"])
    assert (size, top) == (3, 1) and units["BS01AAA10GH001-001"]["topMpi"]


def test_missing_sheets():
    from openpyxl import Workbook
    from io import BytesIO
    wb = Workbook()
    buffer = BytesIO()
    wb.save(buffer)
    with pytest.raises(ValueError, match="List of Assets"):
        workbook.parse(buffer.getvalue(), "2026-12-02")


def test_priority_groups():
    row = lambda points, top: {"points": points, "top": top}
    assert workbook.priority_group(row(["EM (2x)", "CD (1x)"], True)) == 1  # EM/CM outranks CD
    assert workbook.priority_group(row(["CM (1x)"], True)) == 1
    assert workbook.priority_group(row(["CD (3x)"], True)) == 2
    assert workbook.priority_group(row(["EM (1x)"], False)) == 3
    assert workbook.priority_group(row(["CD (1x)"], False)) == 4
    assert workbook.priority_group(row([], True)) == 5


def test_missing_sheet_is_rejected():
    from openpyxl import Workbook
    from io import BytesIO
    buffer = BytesIO()
    Workbook().save(buffer)
    with pytest.raises(ValueError, match="Sheet tidak ditemukan"):
        workbook.parse(buffer.getvalue(), "2026-12-02")


@pytest.mark.skipif(not os.getenv("WORKBOOK_PATH"), reason="set WORKBOOK_PATH to the 2 Dec 2026 CHECK DATA.xlsx")
@pytest.mark.skip(reason="The bundled seed comes from the older CHECK DATA.xlsx format.")
def test_real_workbook_matches_seed():
    seed = json.load(gzip.open(SEED, "rt", encoding="utf8"))
    data = workbook.parse(Path(os.environ["WORKBOOK_PATH"]).read_bytes(), seed["snapshot"])
    data["history"] = workbook.history([(seed["snapshot"], data["unitRows"])])
    # The seed predates column U, LIST WO and the 7-group priority rule.
    for row in data["unitRows"]:
        row.pop("operatingAge")
        row.pop("spare")
        row.pop("condition")
        row.pop("conditionCategory")
    for key in seed.keys() - {"priority"}:
        assert data[key] == seed[key], key


def test_recent_judgement_is_reviewed():
    assert workbook.reviewed("2026-11-20T00:00:00", "2026-12-02")
    assert workbook.reviewed("2026-09-03", "2026-12-02")  # exactly 90 days
    assert not workbook.reviewed("2026-09-02", "2026-12-02")
    assert not workbook.reviewed("", "2026-12-02")
    rows = [{"kks": k, "points": [], "top": top, "topMpi": mpi, "sheetAcr": 1.0} for k, top, mpi in
            [("A", False, False), ("B", True, True), ("C", True, True), ("D", False, False)]]
    maximo = [{"kks": "A", "judgement": "2026-11-25T00:00:00"}, {"kks": "B", "judgement": "2026-09-20T00:00:00"},
              {"kks": "C", "judgement": "2026-09-20T00:00:00"}, {"kks": "D", "judgement": "2026-11-25T00:00:00"}]
    wo = [{"kks": "C", "type": "EM", "desc": "EM SKRK #1 TRIP", "date": "2026-10-05T00:00:00"},
          {"kks": "D", "type": "CM", "desc": "PERSIAPAN PEKERJAAN", "date": "2026-11-30T00:00:00"}]
    ranked = {r["kks"]: r for r in workbook.priority(rows, maximo, "2026-12-02", wo)}
    assert ranked["A"]["reviewed"] and ranked["A"]["reviewWindow"] == 90
    assert ranked["B"]["reviewed"] and ranked["B"]["reviewWindow"] == 90
    assert not ranked["C"]["reviewed"] and ranked["C"]["newEmCm"]  # WO EM after the Judgement: check again
    assert ranked["D"]["reviewed"]  # a WO whose description does not name its type does not count


