import csv
import io
import re
from datetime import date, timedelta

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from . import workbook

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


AGE_CATEGORIES = {"M": "Muda", "T": "Tua", "ST": "Sangat Tua"}


def _yes(value):
    return "Ya" if value else "Tidak"


def _plus_days(value, days):
    return (date.fromisoformat(value[:10]) + timedelta(days=days)).isoformat()


def snapshot_xlsx(payload: dict, confirmed_ages: dict[str, str] | None = None) -> bytes:
    """Full snapshot workbook, following the dashboard's current rules."""
    confirmed_ages = confirmed_ages or {}
    snapshot = payload["snapshot"]
    maximo = {m["kks"]: m for m in payload["maximo"]}
    wb = Workbook()
    info = wb.active
    info.title = "Info"
    for row in [
        ["Snapshot", snapshot], ["Batas Top 30% ACR", payload["cutoff"]], ["Aset dengan ACR", payload["size"]],
        ["Aset Top 30% ACR", payload["topCount"]], ["Batas Top 10% MPI", payload.get("mpiCutoff")],
        ["Aset dengan MPI", payload.get("mpiSize")], ["Aset Top 10% MPI", payload.get("topMpiCount")],
        ["Masa tinjau ulang (hari)", workbook.REVIEWED_DAYS],
    ]:
        info.append(row)
    info.column_dimensions["A"].width = 26

    def wellness(row):
        return maximo.get(row["kks"], {}).get("wellness") or row.get("summaryWell", "")

    def age_category(row):
        confirmed = confirmed_ages.get(row["kks"])
        return (AGE_CATEGORIES.get(confirmed, confirmed) + " (dikonfirmasi)") if confirmed else AGE_CATEGORIES.get(row["ageCategory"], row["ageCategory"])

    _add_sheet(wb, "Aset", ["KKS", "PLTA", "Unit", "Deskripsi", "Last Wellness", "Status operasi", "Last ACR", "Last MPI",
                            "Tanggal Judgement", "Install Date", "Rekomendasi Program", "Last WO", "WO Eng. Judgement",
                            "Status WO Eng. Judgement", "Parent"],
               ([m["kks"], m["plant"], m["unit"], m["desc"], m["wellness"], m["operation"], m["maxAcr"], m["mpi"],
                 m["judgement"], m["install"], m["program"], m["lastWO"], m["judgementWO"], m["judgementWOStatus"],
                 m["parent"]] for m in payload["maximo"]))
    _add_sheet(wb, "Unit", ["KKS", "PLTA", "Unit", "Deskripsi", "Kondisi Terkini", "Kategori Kondisi", "Last Wellness",
                            "ACR", "Top 30% ACR", "MPI", "Top 10% MPI", "Umur", "Kategori Umur", "Umur Operasi",
                            "Ketersediaan Spare Part", "Tindak Lanjut"],
               ([r["kks"], r["plant"], r["unit"], r["desc"], r.get("condition", ""), r.get("conditionCategory", ""),
                 wellness(r), r["sheetAcr"], _yes(r["top"]), r.get("sheetMpi"), _yes(r.get("topMpi")), r["sheetAge"],
                 age_category(r), r.get("operatingAge", ""), r.get("spare", ""), r["points"]] for r in payload["unitRows"]))
    _add_sheet(wb, "Prioritas", ["Kategori", "Keterangan Kategori", "KKS", "PLTA", "Unit", "Deskripsi", "Last Wellness",
                                 "ACR", "Top 30% ACR", "MPI", "Top 10% MPI", "Jumlah WO", "Tindak Lanjut", "Umur Operasi",
                                 "Last Engineering Judgement", f"Sudah ditinjau (Judgement ≤{workbook.REVIEWED_DAYS} hari)",
                                 "Jadwal tinjau ulang"],
               ([r["group"], workbook.PRIORITY_GROUPS[r["group"] - 1], r["kks"], r["plant"], r["unit"], r["desc"],
                 wellness(r), r["sheetAcr"], _yes(r["top"]), r.get("sheetMpi"), _yes(r.get("topMpi")),
                 workbook.wo_count(r["points"]), r["points"], r.get("operatingAge", ""), r["judgement"],
                 _yes(r["reviewed"]), _plus_days(r["judgement"], r["reviewWindow"]) if r["reviewed"] else ""]
                for r in payload["priority"]))
    _add_sheet(wb, "WO", ["No. WO", "Tanggal lapor", "PLTA", "Unit", "KKS", "Uraian", "Tipe", "Dihitung sebagai",
                          "Status", "Selesai", "No. SR"],
               ([w["id"], w["date"], w["plant"], w["unit"], w["kks"], w["desc"], w["type"], workbook.wo_kind(w),
                 w["status"], w["finish"], w["sr"]] for w in payload.get("wo", [])))
    _add_sheet(wb, "Usia Judgement", ["KKS", "PLTA", "Unit", "Deskripsi", "Last Wellness", "Tanggal Judgement",
                                      "Usia (hari)", "Kelompok usia"],
               ([r["kks"], m.get("plant", r["plant"]), m.get("unit", r["unit"]), m.get("desc") or r["desc"], wellness(r),
                 m.get("judgement", ""), workbook.judgement_age(m.get("judgement"), snapshot),
                 workbook.judgement_bucket(m.get("judgement"), snapshot)]
                for r in payload["unitRows"] for m in [maximo.get(r["kks"], {})]))
    _add_sheet(wb, "Kualitas Data", ["Temuan", "PLTA", "Unit", "KKS", "Catatan", "Install Date",
                                     "Usia dari Install Date (tahun)"],
               ([f["kind"], f["plant"], f["unit"], f["kks"], f["note"], f.get("install", ""), f["maxAge"]]
                for f in workbook.quality_issues(payload["maximo"], payload["unitRows"], snapshot)))
    return _save(wb)
