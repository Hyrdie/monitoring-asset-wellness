import pytest

from backend import workbook

from .conftest import build_workbook, maximo_export, to_xls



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




def test_wo_count_and_kind():
    assert workbook.wo_count(["EM (2x)", "CD (3x)", "CM", "catatan lain"]) == 6
    assert workbook.wo_kind({"type": "EM", "desc": "EM POMPA BOCOR"}) == "EM"
    assert workbook.wo_kind({"type": "PM", "desc": "CD PENGGANTIAN SEAL"}) == "CD"
    assert workbook.wo_kind({"type": "EM", "desc": "PERSIAPAN PEKERJAAN"}) == ""


def test_judgement_bucket():
    bucket = lambda judgement: workbook.judgement_bucket(judgement, "2026-12-02")
    assert [bucket(d) for d in ["2026-11-02", "2026-09-03", "2026-06-05", "2025-12-02", "2025-12-01", "", "2026-12-03"]] == [
        "≤30 hari", "31–90 hari", "91–180 hari", "181–365 hari", ">1 tahun", "Tanggal kosong/tidak valid", "Tanggal setelah acuan"]


def test_quality_issues():
    asset = {"kks": "A", "plant": "Singkarak", "unit": "Unit 1", "desc": "(ASSET) PUMP", "wellness": "", "operation": "",
             "install": "", "installRaw": "", "judgement": "", "systems": []}
    unit = {"kks": "A", "plant": "Singkarak", "unit": "Unit 1", "systems": []}
    kinds = [f["kind"] for f in workbook.quality_issues([asset], [unit, {**unit, "kks": "B"}], "2026-12-02")]
    assert kinds == ["Last Wellness kosong/tidak valid", "Install Date kosong/tidak valid", "Status operasi kosong",
                     "Tanggal Judgement kosong/tidak valid", "KKS tidak ditemukan"]


def test_xls_reads_like_xlsx():
    xlsx = build_workbook()
    assert workbook.parse(to_xls(xlsx), "2026-12-02") == workbook.parse(xlsx, "2026-12-02")


def test_maximo_html_export_is_a_list_of_assets():
    kind, maximo = workbook.read(maximo_export({"BS01AAA10GH002-001": {
        "Last Wellness": "merah", "Tanggal Judgement": "12/5/26", "Last ACR": "28.4"}}), "2026-12-17")
    assert kind == "assets" and len(maximo) == 4
    valve = next(m for m in maximo if m["kks"] == "BS01AAA10GH002-001")
    assert (valve["wellness"], valve["judgement"], valve["maxAcr"], valve["systems"]) == (
        "MERAH", "2026-12-05T00:00:00", 28.4, ["PUMP SYSTEM"])
    assert [m["install"][:4] for m in maximo if m["install"]] == ["2000", "1997"]


def test_text_dates():
    assert workbook.iso("5/20/25 1:39 PM") == "2025-05-20T13:39:00"
    assert workbook.iso("12/31/2026") == "2026-12-31T00:00:00"
    assert workbook.iso("1/1/76") == "1976-01-01T00:00:00"
    assert workbook.iso("2026-10-05") == "2026-10-05T00:00:00"
    assert workbook.iso("13/45/26") == workbook.iso("bukan tanggal") == ""


def test_with_assets_keeps_unit_sheets_and_work_orders():
    base = workbook.parse(build_workbook(), "2026-12-02")
    _, maximo = workbook.read(maximo_export({"BS01AAA10GH002-001": {"Last Wellness": "MERAH"}}), "2026-12-17")
    data = workbook.with_assets({**base, "snapshot": "2026-12-17"}, maximo)
    assert [r["kks"] for r in data["unitRows"]] == [r["kks"] for r in base["unitRows"]] and data["wo"] == base["wo"]
    valve = next(r for r in data["unitRows"] if r["kks"] == "BS01AAA10GH002-001")
    assert valve["summaryWell"] == "MERAH" and valve["sheetAcr"] == 10.0  # sheet values stay
    assert next(r for r in base["unitRows"] if r["kks"] == valve["kks"])["summaryWell"] == "KUNING"  # base untouched


def test_unrelated_workbook_is_rejected():
    from io import BytesIO
    from openpyxl import Workbook
    wb, buffer = Workbook(), BytesIO()
    wb.active.append(["Nama", "Nilai"])
    wb.save(buffer)
    with pytest.raises(ValueError, match="ekspor List of Assets dari MAXIMO"):
        workbook.read(buffer.getvalue(), "2026-12-02")
