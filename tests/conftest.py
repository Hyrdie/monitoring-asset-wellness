import os
import tempfile
from datetime import datetime
from io import BytesIO

import pytest
from openpyxl import Workbook

TEST_DB = os.getenv("TEST_DATABASE_URL")
os.environ.update({
    "DATABASE_URL": TEST_DB or "",
    "JWT_SECRET": "test-secret-" + "x" * 32,
    "COOKIE_SECURE": "false",
    "LOCAL_STORAGE_DIR": tempfile.mkdtemp(prefix="aw-storage-"),
    "USE_SUPABASE_STORAGE": "false",
})

MAXIMO_HEADER = ["Site", "Asset", "Description", "Kode Alias", "Description Kode Alias", "Last Wellness", "System Owner",
                 "Kondisi Saat ini", "Location", "Parent", "Last WO", "Jenis Pembangkit", "Unit", "Area SERP", "Periode",
                 "Last ACR", "Last MPI", "Last ACR Rank", "Last MPI RANK", "Maintenance Strategi", "Status",
                 "Tanggal Judgement", "Jadwal Program", "Estimasi Jadwal Program", "Rekomendasi Program",
                 "WO Eng. Judgement", "WO Eng. Judgement Status", "Insert by", "Install Date", "Created date"]
WO_HEADER = ["Work Order", "Description", "Site", "Work Type", "PM Type", "Is UBH", "Status", "Location", "Asset",
             "Description", "Nomor SR", "WO Report Date", "WO Report By", "Target Finish", "Sistem Owner", "Seksi",
             "Sub Seksi", "NO. Gangguan Pronia", "Priority", "Duration", "Scheduled Start", "Scheduled Finish",
             "Actual Start", "Actual Finish", "Unit"]


def maximo_row(asset, desc, parent, unit, wellness="", status="OPERATING", install=None):
    row = dict.fromkeys(MAXIMO_HEADER, "")
    row.update({"Site": "BKT", "Asset": asset, "Description": desc, "Parent": parent, "Unit": unit,
                "Last Wellness": wellness, "Status": status, "Install Date": install or ""})
    return [row[h] for h in MAXIMO_HEADER]


def wo_row(number, asset, work_type, desc, unit):
    values = {"Work Order": number, "Site": "BKT", "Work Type": work_type, "Status": "CLOSE", "Location": unit,
              "Asset": asset, "WO Report Date": datetime(2026, 3, 1, 8, 0), "Unit": unit}
    row = [values.get(h, "") for h in WO_HEADER]
    row[1], row[9] = desc, "[EQ] ASSET DESCRIPTION"  # the second "Description" is the asset's
    return row


def build_workbook(unit_rows=None) -> bytes:
    """A minimal Database for Dashboard Asset Wellness workbook with the same layout as the real one.
    Unit sheet columns B..O: KKS, Deskripsi, Kondisi Terkini, Kategori, Umur, Kategori umur, Rencana Tindak Lanjut,
    Ketersediaan Spare Part, Asset Wellness, ACR, MPI, Rekomendasi Program, Tindak Lanjut, Umur Operasi."""
    wb = Workbook()
    wb.remove(wb.active)
    sheets = {"BB": [], "BS": [], "BM": []}
    for sheet, row in unit_rows or [
        ("BS", ["BS01AAA10GH001-001", "(ASSET)\xa0\xa0PUMP", "Normal", "N", "20 tahun", "ST", None, "Ada", "MERAH", 40.0,
                50.0, "PM Rutin", "EM (2x), CD (1x)", "29 Tahun"]),
        ("BS", ["BS01AAA10GH002-001", "(ASSET) VALVE", "Normal", "N", "20 tahun ", "T", None, "Ada", "KUNING", 10.0,
                10.0, "PM Rutin", "CD (3x)", "29 Tahun"]),
        ("BB", ["BB00AAA10GH001-001", "(ASSET) PANEL", "Normal", "N", "5 tahun", "M", None, "Ada", "HIJAU", 20.0,
                20.0, "PM Rutin", None, "9 Tahun"]),
    ]:
        sheets[sheet].append(row)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        ws.append([None, "MERAH", 0])
        ws.append([None, "KKS Number", "Deskripsi"])
        ws.append([None, None, None, "Kondisi Terkini"])
        for row in rows:
            ws.append([None, *row])
    ws = wb.create_sheet("List of Assets")
    ws.append(MAXIMO_HEADER)
    for row in [
        maximo_row("BS01AAA10", "[SUBSYSTEM]\xa0PUMP\xa0SYSTEM", "BS01", "BS01"),
        maximo_row("BS01AAA10GH001-001", "[ASSET] PUMP", "BS01AAA10", "BS01", "MERAH", install=datetime(2000, 1, 1)),
        maximo_row("BS01AAA10GH002-001", "[ASSET] VALVE", "BS01AAA10", "BS01", "KUNING"),
        maximo_row("BB00AAA10GH001-001", "[ASSET] PANEL", "BB00AAA10GH001-001", "BB00", "HIJAU"),
        maximo_row("BT", "UBP", "", ""),
    ]:
        ws.append(row)
    ws = wb.create_sheet("List of Work Orders")
    ws.append(WO_HEADER)
    for row in [wo_row("WO-1", "BS01AAA10GH001-001", "EM", "EM SKRK #1 TRIP", "BS01"),
                wo_row("WO-2", "BS01AAA10GH001-001", "EM", "PERSIAPAN PEKERJAAN", "BS01"),
                wo_row("WO-3", "BS01AAA10GH002-001", "CD", "CD SKRK #1 PENCUCIAN", "BS01")]:
        ws.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def workbook_bytes():
    return build_workbook()


def to_xls(xlsx: bytes) -> bytes:
    """The same workbook saved in the Excel 97-2003 (.xls) format."""
    import xlwt
    from openpyxl import load_workbook

    source, target = load_workbook(BytesIO(xlsx)), xlwt.Workbook()
    date_style = xlwt.easyxf(num_format_str="yyyy-mm-dd hh:mm")
    for ws in source.worksheets:
        sheet = target.add_sheet(ws.title)
        for r, row in enumerate(ws.iter_rows(values_only=True)):
            for c, value in enumerate(row):
                if isinstance(value, datetime):
                    sheet.write(r, c, value, date_style)
                elif value is not None:
                    sheet.write(r, c, value)
    buffer = BytesIO()
    target.save(buffer)
    return buffer.getvalue()


def maximo_export(changes=None) -> bytes:
    """A List of Assets as MAXIMO exports it: an HTML table named .xls, every value as text, US-style dates.
    `changes` maps KKS to column updates."""
    from html import escape

    rows = [
        maximo_row("BS01AAA10", "[SUBSYSTEM]\xa0PUMP\xa0SYSTEM", "BS01", "BS01"),
        maximo_row("BS01AAA10GH001-001", "[ASSET] PUMP", "BS01AAA10", "BS01", "MERAH", install="1/1/00"),
        maximo_row("BS01AAA10GH002-001", "[ASSET] VALVE", "BS01AAA10", "BS01", "KUNING"),
        maximo_row("BB00AAA10GH001-001", "[ASSET] PANEL", "BB00AAA10GH001-001", "BB00", "HIJAU", install="1/1/97"),
    ]
    for row in rows:
        for column, value in (changes or {}).get(row[1], {}).items():
            row[MAXIMO_HEADER.index(column)] = value
    cells = lambda values: "".join(f"<td x:str>\n{escape(str(v))}\n</td>" for v in values)
    body = "".join(f"<tr>{cells(r)}</tr>" for r in [MAXIMO_HEADER, *rows])
    return ("\n\t<html xmlns:x='urn:schemas-microsoft-com:office:excel'><head><!--[if gte mso 9]><xml><x:ExcelWorkbook>"
            "<x:ExcelWorksheets><x:ExcelWorksheet><x:Name>List of Assets</x:Name></x:ExcelWorksheet></x:ExcelWorksheets>"
            f"</x:ExcelWorkbook></xml><![endif]--></head><body><table>{body}</table></body></html>").encode()
