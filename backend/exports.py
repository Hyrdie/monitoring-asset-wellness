import csv
import io
import re

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_FORMULA = re.compile(r"^[=+\-@\t\r]")


def _safe_text(value):
    """Neutralize spreadsheet formula injection in text cells."""
    return "'" + value if isinstance(value, str) and _FORMULA.match(value) else value


def table_csv(headers: list[str], rows: list[list[str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\r\n")
    for row in [headers, *rows]:
        writer.writerow([_safe_text(cell) for cell in row])
    return ("﻿" + buffer.getvalue()).encode("utf-8")


def _add_sheet(wb: Workbook, title: str, headers: list[str], rows):
    ws = wb.create_sheet(title[:31])
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    widths = [len(h) for h in headers]
    for row in rows:
        values = [", ".join(v) if isinstance(v, list) else v for v in row]
        ws.append(values)
        for cell in ws[ws.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = "s"  # never let text become a formula
        widths = [max(w, len(str(v or ""))) for w, v in zip(widths, values)]
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = min(max(width + 2, 8), 60)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def _save(wb: Workbook) -> bytes:
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def table_xlsx(title: str, headers: list[str], rows: list[list[str]]) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    _add_sheet(wb, title or "Data", headers, rows)
    return _save(wb)


_SNAPSHOT_SHEETS = [
    ("Aset", "maximo", [
        ("KKS", "kks"), ("PLTA", "plant"), ("Unit", "unit"), ("Deskripsi", "desc"), ("Last Wellness", "wellness"),
        ("Status operasi", "operation"), ("Last ACR", "maxAcr"), ("Last MPI", "mpi"), ("Tanggal Judgement", "judgement"),
        ("Install Date", "install"), ("Rekomendasi Program", "program"), ("Last WO", "lastWO"),
        ("WO Eng. Judgement", "judgementWO"), ("Status WO Eng. Judgement", "judgementWOStatus"), ("Parent", "parent"),
        ("Sistem", "systems"),
    ]),
    ("Unit", "unitRows", [
        ("KKS", "kks"), ("PLTA", "plant"), ("Unit", "unit"), ("Deskripsi", "desc"),
        ("Last Wellness", "summaryWell"), ("ACR", "sheetAcr"), ("Umur KK Asset Wellness", "sheetAge"), ("Umur Operasi", "operatingAge"), ("Ketersediaan Spare Part", "spare"), ("Tindak lanjut", "points"),
        ("Riwayat FO", "actionFO"), ("Top 30% ACR", "top"), ("Sistem", "systems"),
    ]),
    ("Prioritas", "priority", [
        ("Kategori", "group"), ("KKS", "kks"), ("PLTA", "plant"), ("Unit", "unit"), ("Deskripsi", "desc"), ("Last Wellness", "wellness"),
        ("ACR", "sheetAcr"), ("Top 30% ACR", "top"), ("Tindak lanjut", "points"),
        ("Umur Operasi", "operatingAge"), ("Last Engineering Judgement", "judgement"),
        ("Sudah ditinjau (Judgement < 1 bulan)", "reviewed"),
    ]),
    ("FO", "fo", [
        ("Mulai", "start"), ("Berakhir", "end"), ("PLTA", "plant"), ("Unit", "unit"), ("KKS", "kks"), ("Sistem", "system"),
        ("Uraian FO", "desc"), ("Losses (MWh)", "mwh"), ("Action plan", "action"),
    ]),
    ("SR & WO", "sr", [
        ("No. SR", "id"), ("Reported Date", "date"), ("PLTA", "plant"), ("Unit", "unit"), ("KKS", "kks"), ("Uraian", "desc"),
        ("Jenis", "type"), ("Status SR", "status"), ("WO", "wo"), ("Status WO", "woStatus"),
    ]),
    ("WO", "wo", [
        ("No. WO", "id"), ("Tanggal lapor", "date"), ("PLTA", "plant"), ("Unit", "unit"), ("KKS", "kks"), ("Uraian", "desc"),
        ("Tipe", "type"), ("Status", "status"), ("Selesai", "finish"), ("No. SR", "sr"),
    ]),
    ("Kualitas Data", "issues", [
        ("Temuan", "kind"), ("PLTA", "plant"), ("Unit", "unit"), ("KKS", "kks"), ("Catatan", "note"),
    ]),
]


def snapshot_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    info = wb.active
    info.title = "Info"
    info.append(["Snapshot", payload["snapshot"]])
    info.append(["Batas ACR Top 30%", payload["cutoff"]])
    info.append(["Aset dengan ACR", payload["size"]])
    info.append(["Aset Top 30%", payload["topCount"]])
    for title, key, columns in _SNAPSHOT_SHEETS:
        rows = ([("Ya" if row[field] else "Tidak") if isinstance(row[field], bool) else row[field]
                 for _, field in columns] for row in payload[key])
        _add_sheet(wb, title, [label for label, _ in columns], rows)
    return _save(wb)
