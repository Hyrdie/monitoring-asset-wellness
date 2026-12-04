"""Converts the CHECK DATA.xlsx workbook into the dashboard dataset."""
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from io import BytesIO

import openpyxl

PLANTS = {"BB": "Batang Agam", "BS": "Singkarak", "BM": "Maninjau"}
UNIT_SHEETS = ["BB", "BS", "BM"]
VALID = {"MERAH", "KUNING", "HIJAU"}
UNKNOWN_UNIT = "Unit tidak diketahui"
CODE = re.compile(r"^(B[BSM])(\d\d)")


def text(value):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"\s+", " ", str(value).replace("\xa0", " ")).strip()


def iso(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day).isoformat(timespec="seconds")
    return ""


def number(value):
    if isinstance(value, bool) or value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(text(value).replace(",", "."))
    except ValueError:
        return None


def location(*codes):
    for code in codes:
        found = CODE.match(code or "")
        if found:
            plant, unit = found.groups()
            return PLANTS[plant], "Common" if unit == "00" else f"Unit {int(unit)}"
    return "", UNKNOWN_UNIT


def strip_bracket(value):
    return re.sub(r"^\[[^\]]*\]\s*", "", value)


def rows(ws, header_row):
    it = ws.iter_rows(min_row=header_row, values_only=True)
    header = [text(h) for h in next(it)]
    for row in it:
        if any(v not in (None, "") for v in row):
            yield dict(zip(header, row))


def unit_sheet_rows(ws):
    started = False
    for row in ws.iter_rows(values_only=True):
        row = list(row) + [None] * (20 - len(row))
        if not started:
            started = text(row[1]).upper() == "KKS NUMBER"
            continue
        kks = text(row[1]).upper()
        if kks and kks != "KKS NUMBER":
            yield kks, row


def parse(content, snapshot):
    wb = openpyxl.load_workbook(BytesIO(content), read_only=True, data_only=True)
    missing = [name for name in [*UNIT_SHEETS, "MAXIMO DATA", "DATA OEE 2026", "LIST SR"] if name not in wb.sheetnames]
    if missing:
        raise ValueError("Sheet tidak ditemukan: " + ", ".join(missing))

    raw_maximo = list(rows(wb["MAXIMO DATA"], 1))
    desc_by_kks = {text(r.get("Asset")).upper(): text(r.get("Description")) for r in raw_maximo}
    maximo = []
    for r in raw_maximo:
        kks = text(r.get("Asset")).upper()
        parent = text(r.get("Parent")).upper()
        plant, unit = location(text(r.get("Unit")), kks)
        install = r.get("Install Date")
        maximo.append({
            "kks": kks, "plant": plant, "unit": unit, "desc": text(r.get("Description")),
            "wellness": text(r.get("Last Wellness")).upper(), "operation": text(r.get("Status")),
            "maxAcr": number(r.get("Last ACR")), "mpi": number(r.get("Last MPI")),
            "judgement": iso(r.get("Tanggal Judgement")), "install": iso(install), "installRaw": text(install),
            "program": text(r.get("Rekomendasi Program")), "lastWO": text(r.get("Last WO")),
            "judgementWO": text(r.get("WO Eng. Judgement")), "judgementWOStatus": text(r.get("WO Eng. Judgement Status")),
            "parent": parent,
            "systems": [strip_bracket(desc_by_kks[parent])] if parent != kks and parent in desc_by_kks else [],
        })
    by_kks = {r["kks"]: r for r in maximo}
    duplicates = sorted(k for k, n in Counter(r["kks"] for r in maximo).items() if n > 1)
    if duplicates:
        raise ValueError("KKS duplikat di MAXIMO DATA: " + ", ".join(duplicates[:10]))

    fo = []
    observed = set()
    for r in rows(wb["DATA OEE 2026"], 2):
        start = r.get("MULAI")
        if isinstance(start, datetime):
            observed.add(start.strftime("%Y-%m"))
        if text(r.get("STATUS PENYEBAB")).upper() != "FO":
            continue
        name = text(r.get("NAMA UNIT")).upper()
        found = re.search(r"PLTA (BATANG AGAM|SINGKARAK|MANINJAU)\s*#\s*(\d+)", name)
        fo.append({
            "kks": text(r.get("NO ASSET")).upper(),
            "plant": found.group(1).title() if found else "", "unit": f"Unit {int(found.group(2))}" if found else UNKNOWN_UNIT,
            "system": text(r.get("SYSTEM/EQUIPMENT CAUSE CODE")), "desc": text(r.get("Desciption")),
            "start": iso(start), "end": iso(r.get("BERAKHIR")), "mwh": number(r.get("MWH LOSSES")),
            "action": text(r.get("ACTION PLAN")), "_source": text(r.get("NAMA UNIT")),
        })

    for event in fo:
        if event["kks"] in by_kks and event["system"]:
            by_kks[event["kks"]]["systems"] = [event["system"]]

    sr = []
    for r in rows(wb["LIST SR"], 1):
        status = text(r.get("Status")).upper()
        if status == "CANCEL":
            continue
        kks = text(r.get("Asset")).upper()
        plant, unit = location(text(r.get("Unit")), kks)
        sr.append({
            "kks": kks, "plant": plant, "unit": unit, "id": text(r.get("Service Request")),
            "desc": text(r.get("Description")), "status": status, "wo": text(r.get("Work Order")),
            "woStatus": text(r.get("Work Order Status")), "type": text(r.get("SR Type")),
            "date": iso(r.get("Reported Date")), "systems": by_kks[kks]["systems"] if kks in by_kks else [],
        })

    sr_ids = defaultdict(set)
    for request in sr:
        sr_ids[request["kks"]].add(request["id"])

    unit_rows = []
    for name in UNIT_SHEETS:
        for kks, row in unit_sheet_rows(wb[name]):
            official = by_kks.get(kks)
            plant, unit = location(kks)
            points = [p for p in (text(x) for x in text(row[19]).split("|")) if p]
            if len(sr_ids[kks]) < 2:
                points = [p for p in points if not p.upper().startswith("ADA ≥2 SR")]
            unit_rows.append({
                "kks": kks, "plant": plant, "unit": unit, "desc": text(row[2]),
                "sheetWell": text(row[9]).upper(), "summaryWell": text(row[13]).upper(),
                "sheetAcr": number(row[10]), "sheetAge": text(row[5]), "points": points,
                "actionFO": any(p.upper().startswith("ADA RIWAYAT FO") for p in points),
                "top": False, "systems": official["systems"] if official else [],
                "wellness": text(row[13]).upper(),
            })

    scores = sorted(r["sheetAcr"] for r in unit_rows if r["sheetAcr"] is not None)
    cutoff = percentile(scores, 0.7)
    for r in unit_rows:
        r["top"] = cutoff is not None and r["sheetAcr"] is not None and r["sheetAcr"] >= cutoff

    issues = []
    for r in maximo:
        if r["wellness"] not in VALID:
            note = "Last Wellness kosong" if not r["wellness"] else f"Last Wellness tidak valid: {r['wellness']}"
            issues.append(issue("Wellness MAXIMO kosong/tidak valid", r, note))
        if not r["plant"]:
            issues.append(issue("PLTA belum terpetakan", r, "MAXIMO DATA"))
    for r in fo:
        if r["kks"] not in by_kks:
            issues.append(issue("FO tanpa pasangan MAXIMO", {**r, "systems": [r["system"]] if r["system"] else []}, r.pop("_source")))
        else:
            r.pop("_source")

    return {
        "snapshot": snapshot, "maximo": maximo, "unitRows": unit_rows, "fo": fo, "sr": sr, "issues": issues,
        "cutoff": cutoff, "size": len(scores), "topCount": sum(r["top"] for r in unit_rows),
        "observedMonths": sorted(observed),
    }


def issue(kind, row, note):
    return {"kind": kind, "kks": row["kks"], "plant": row["plant"], "unit": row["unit"], "note": note, "systems": row["systems"]}


def percentile(values, q):
    if not values:
        return None
    position = (len(values) - 1) * q
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


def priority(unit_rows):
    rows = [r for r in unit_rows if r["actionFO"] or len(r["points"]) >= 3]
    return sorted(rows, key=lambda r: -(r["sheetAcr"] or 0))


def history(snapshots):
    return [{"date": date, "states": {r["kks"]: r["summaryWell"] for r in rows if r["summaryWell"] in VALID}}
            for date, rows in snapshots]
