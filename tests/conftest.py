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
    "SUPABASE_URL": "",
})

MAXIMO_HEADER = ["Site", "Asset", "Description", "Kode Alias", "Description Kode Alias", "Last Wellness", "System Owner",
                 "Kondisi Saat ini", "Location", "Parent", "Last WO", "Jenis Pembangkit", "Unit", "Area SERP", "Periode",
                 "Last ACR", "Last MPI", "Last ACR Rank", "Last MPI RANK", "Maintenance Strategi", "Status",
                 "Tanggal Judgement", "Jadwal Program", "Estimasi Jadwal Program", "Rekomendasi Program",
                 "WO Eng. Judgement", "WO Eng. Judgement Status", "Insert by", "Install Date", "Created date"]
SR_HEADER = ["Site", "Service Request", "Description", "Status", "Work Order", "Work Order Status", "Location", "Asset",
             "Asset Description", "Install Date", "Actual Start", "Actual Finish", "Sistem Owner", "Shift", "SR Type",
             "Unit", "Seksi", "Subseksi", "Reported By", "Priority", "Reported Date", "Target Start", "Target Finish"]
OEE_HEADER = [None, "NO", "NAMA UNIT", "NO ASSET", "SYSTEM/EQUIPMENT CAUSE CODE", "Desciption", "MULAI", "MWH LOSSES",
              "FREK.", "ACTION PLAN", "BERAKHIR", "STATUS PENYEBAB"]


def maximo_row(asset, desc, parent, unit, wellness="", status="OPERATING", install=None):
    row = dict.fromkeys(MAXIMO_HEADER, "")
    row.update({"Site": "BKT", "Asset": asset, "Description": desc, "Parent": parent, "Unit": unit,
                "Last Wellness": wellness, "Status": status, "Install Date": install or ""})
    return [row[h] for h in MAXIMO_HEADER]


def sr_row(number, asset, unit, status="CLOSED"):
    row = dict.fromkeys(SR_HEADER, "")
    row.update({"Site": "BKT", "Service Request": number, "Description": "SR\xa0TEST", "Status": status, "Asset": asset,
                "SR Type": "CM", "Unit": unit, "Reported Date": datetime(2026, 3, 1, 8, 0)})
    return [row[h] for h in SR_HEADER]


def build_workbook(unit_rows=None) -> bytes:
    """A minimal CHECK DATA.xlsx with the same layout as the real workbook."""
    wb = Workbook()
    wb.remove(wb.active)
    sheets = {"BB": [], "BS": [], "BM": []}
    for sheet, row in unit_rows or [
        ("BS", ["BS01AAA10GH001-001", "(ASSET)\xa0\xa0PUMP", "Normal", "N", "20 tahun", "M", None, "Ada", "MERAH", 40.0,
                50.0, "Sama", "MERAH", None, None, None, None, None, "Ada riwayat FO | Ada ≥2 SR"]),
        ("BS", ["BS01AAA10GH002-001", "(ASSET) VALVE", "Normal", "N", "20 tahun ", "M", None, "Ada", "HIJAU", 10.0,
                10.0, "Sama", "KUNING", None, None, None, None, None, "Ada ≥2 SR | a | b"]),
        ("BB", ["BB00AAA10GH001-001", "(ASSET) PANEL", "Normal", "N", "5 tahun", "M", None, "Ada", "HIJAU", 20.0,
                20.0, "Sama", "HIJAU", None, None, None, None, None, None]),
    ]:
        sheets[sheet].append(row)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        ws.append([None, "MERAH", 0])
        ws.append([None, "KKS Number", "Deskripsi"])
        ws.append([None, None, None, "Kondisi Terkini"])
        for row in rows:
            ws.append([None, *row])
    ws = wb.create_sheet("MAXIMO DATA")
    ws.append(MAXIMO_HEADER)
    for row in [
        maximo_row("BS01AAA10", "[SUBSYSTEM]\xa0PUMP\xa0SYSTEM", "BS01", "BS01"),
        maximo_row("BS01AAA10GH001-001", "[ASSET] PUMP", "BS01AAA10", "BS01", "MERAH", install=datetime(2000, 1, 1)),
        maximo_row("BS01AAA10GH002-001", "[ASSET] VALVE", "BS01AAA10", "BS01", "KUNING"),
        maximo_row("BB00AAA10GH001-001", "[ASSET] PANEL", "BB00AAA10GH001-001", "BB00", "HIJAU"),
        maximo_row("BT", "UBP", "", ""),
    ]:
        ws.append(row)
    ws = wb.create_sheet("DATA OEE 2026")
    ws.append([None] * 12)
    ws.append(OEE_HEADER)
    ws.append([None, 1, "PLTA SINGKARAK #1", "BS01AAA10GH001-001", "Hydro Turbine/Pump", "TRIP ", datetime(2026, 5, 3, 13, 56),
               15.5, 0, "Perbaikan", datetime(2026, 5, 3, 14, 50), "FO"])
    ws.append([None, 2, "PLTA SINGKARAK #2", "BS02ZZZ10GH001-001", "Generator", "GANGGUAN", datetime(2026, 6, 1, 8, 0),
               3.0, 0, "Cek", datetime(2026, 6, 1, 9, 0), "FO"])
    ws.append([None, 3, "PLTA SINGKARAK #1", None, "Hydro Turbine/Pump", "PM", datetime(2026, 7, 1, 8, 0),
               1.0, 0, "PM", datetime(2026, 7, 1, 9, 0), "MO"])
    ws = wb.create_sheet("LIST SR")
    ws.append(SR_HEADER)
    for row in [sr_row("SR-1", "BS01AAA10GH001-001", "BS01"), sr_row("SR-2", "BS01AAA10GH001-001", "BS01"),
                sr_row("SR-3", "BS01AAA10GH002-001", "BS01"), sr_row("SR-4", "BS01AAA10GH002-001", "BS01", "CANCEL")]:
        ws.append(row)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def workbook_bytes():
    return build_workbook()
