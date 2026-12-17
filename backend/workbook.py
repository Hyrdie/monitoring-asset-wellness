"""Converts the Database for Dashboard Asset Wellness workbook into the dashboard dataset."""
import re
from collections import Counter, defaultdict
from datetime import date, datetime
from html.parser import HTMLParser
from io import BytesIO

import openpyxl
import xlrd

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


# MAXIMO's HTML export writes dates as text, US style: "5/20/25", "1/1/97" or "5/20/25 10:32 AM".
US_DATE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AP]M)?)?", re.I)


def _text_date(value):
    found = US_DATE.fullmatch(text(value))
    if not found:
        try:
            return datetime.fromisoformat(text(value))
        except ValueError:
            return None
    month, day, year, hour, minute, second, half = found.groups()
    year = int(year)
    if year < 100:  # two-digit year: the latest century that is not in the future
        year += 2000 if 2000 + year <= date.today().year + 1 else 1900
    hour = int(hour or 0)
    if half:
        hour = hour % 12 + (12 if half.upper() == "PM" else 0)
    try:
        return datetime(year, int(month), int(day), hour, int(minute or 0), int(second or 0))
    except ValueError:
        return None


def iso(value):
    if isinstance(value, str):
        value = _text_date(value)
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
    header, seen = [], Counter()
    for h in next(it):
        name = text(h)
        seen[name] += 1
        # A repeated header (List of Work Orders has two "Description" columns) keeps the first one under its name.
        header.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    for row in it:
        if any(v not in (None, "") for v in row):
            yield dict(zip(header, row))


def unit_sheet_rows(ws):
    started = False
    for row in ws.iter_rows(values_only=True):
        row = list(row) + [None] * (15 - len(row))
        if not started:
            started = text(row[1]).upper() == "KKS NUMBER"
            continue
        kks = text(row[1]).upper()
        if kks and kks != "KKS NUMBER":
            yield kks, row


ASSETS_SHEET = "List of Assets"
WO_SHEET = "List of Work Orders"
NON_TACTICAL = ("EM", "CM")  # Work Order EM & CM: non-tactical maintenance
TACTICAL = ("CD",)           # Work Order CD: tactical maintenance


def wo_kinds(points):
    """Work-order types named in Tindak Lanjut (column N), e.g. "EM (1x), CD (3x)" gives {"EM", "CD"}."""
    return {m for p in points for m in re.findall(r"\b(EM|CM|CD)\b", p.upper())}


class _XlsSheet:
    """The part of openpyxl's worksheet API the parser uses, over an xlrd (.xls) sheet."""

    def __init__(self, sheet, datemode):
        self.sheet, self.datemode = sheet, datemode

    def _value(self, cell):
        if cell.ctype == xlrd.XL_CELL_DATE:
            return xlrd.xldate_as_datetime(cell.value, self.datemode)
        if cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK, xlrd.XL_CELL_ERROR):
            return None
        return bool(cell.value) if cell.ctype == xlrd.XL_CELL_BOOLEAN else cell.value

    def iter_rows(self, min_row=1, values_only=True):
        for r in range(min_row - 1, self.sheet.nrows):
            yield tuple(self._value(cell) for cell in self.sheet.row(r))


class _XlsBook:
    def __init__(self, content):
        self.book = xlrd.open_workbook(file_contents=content, on_demand=True)
        self.sheetnames = self.book.sheet_names()

    def __getitem__(self, name):
        return _XlsSheet(self.book.sheet_by_name(name), self.book.datemode)


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th") and self.row is not None:
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(text("".join(self.cell)) or None)
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(tuple(self.row))
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


class _RowsSheet:
    def __init__(self, rows):
        self.rows = rows

    def iter_rows(self, min_row=1, values_only=True):
        yield from self.rows[min_row - 1:]


class _HtmlBook:
    """An HTML table saved with an .xls name, as MAXIMO exports it: one sheet, every value as text."""

    def __init__(self, content):
        markup = content.decode("utf-8", errors="replace")
        name = re.search(r"<x:Name>(.*?)</x:Name>", markup, re.S | re.I)
        parser = _TableParser()
        parser.feed(markup)
        self.sheetnames = [text(name.group(1)) if name else "Sheet1"]
        self.sheet = _RowsSheet(parser.rows)

    def __getitem__(self, name):
        return self.sheet


XLS_SIGNATURE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # Excel 97-2003 (OLE2); .xlsx files are zip archives


def open_workbook(content):
    if content.startswith(XLS_SIGNATURE):
        return _XlsBook(content)
    head = content[:4096].lower()
    if b"<html" in head or b"<table" in head:
        return _HtmlBook(content)
    return openpyxl.load_workbook(BytesIO(content), read_only=True, data_only=True)


def _maximo(raw_assets):
    """List of Assets rows as dashboard assets; KKS must be unique."""
    desc_by_kks = {text(r.get("Asset")).upper(): text(r.get("Description")) for r in raw_assets}
    maximo = []
    for r in raw_assets:
        kks = text(r.get("Asset")).upper()
        if not kks:
            continue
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
    duplicates = sorted(k for k, n in Counter(r["kks"] for r in maximo).items() if n > 1)
    if duplicates:
        raise ValueError(f"KKS duplikat di {ASSETS_SHEET}: " + ", ".join(duplicates[:10]))
    return maximo


def _link(maximo, unit_rows, wo):
    """Fields of unit rows and WOs that come from the List of Assets, and the MAXIMO data checks."""
    by_kks = {r["kks"]: r for r in maximo}
    for r in unit_rows:
        official = by_kks.get(r["kks"])
        r["summaryWell"] = r["wellness"] = (official["wellness"] if official and official["wellness"] in VALID
                                            else r["sheetWell"])
        r["systems"] = official["systems"] if official else []
    for w in wo:
        w["systems"] = by_kks[w["kks"]]["systems"] if w["kks"] in by_kks else []
    issues = []
    for r in maximo:
        if r["wellness"] not in VALID:
            note = "Last Wellness kosong" if not r["wellness"] else f"Last Wellness tidak valid: {r['wellness']}"
            issues.append(issue("Wellness kosong/tidak valid", r, note))
        if not r["plant"]:
            issues.append(issue("PLTA belum terpetakan", r, "Kode unit tidak dikenali"))
    return issues


def _assets_sheet(wb):
    """The sheet holding a List of Assets: by name, or a single sheet with its columns (a MAXIMO export)."""
    if ASSETS_SHEET in wb.sheetnames:
        return wb[ASSETS_SHEET]
    if len(wb.sheetnames) == 1:
        header = {text(h) for h in next(wb[wb.sheetnames[0]].iter_rows(values_only=True), ())}
        if {"Asset", "Last Wellness"} <= header:
            return wb[wb.sheetnames[0]]
    return None


def read(content, snapshot):
    """("full", dataset) for the Database for Dashboard Asset Wellness workbook, or ("assets", maximo rows) for a
    List of Assets on its own, such as MAXIMO's export after an Engineering Judgement meeting."""
    wb = open_workbook(content)
    missing = [name for name in [*UNIT_SHEETS, ASSETS_SHEET, WO_SHEET] if name not in wb.sheetnames]
    if not missing:
        return "full", _parse(wb, snapshot)
    sheet = _assets_sheet(wb)
    if sheet is not None and not set(UNIT_SHEETS) & set(wb.sheetnames):
        return "assets", _maximo(list(rows(sheet, 1)))
    raise ValueError("Sheet tidak ditemukan: " + ", ".join(missing) + ". Unggah workbook Database for Dashboard "
                     "Asset Wellness lengkap, atau ekspor List of Assets dari MAXIMO.")


def parse(content, snapshot):
    """Database for Dashboard Asset Wellness (.xlsx or .xls): sheets BB, BS, BM, List of Assets and List of Work Orders."""
    kind, dataset = read(content, snapshot)
    if kind != "full":
        raise ValueError("Sheet tidak ditemukan: " + ", ".join([*UNIT_SHEETS, WO_SHEET]))
    return dataset


def with_assets(base, maximo):
    """A snapshot from a new List of Assets, keeping the unit sheets and work orders of `base`."""
    unit_rows = [dict(r) for r in base["unitRows"]]
    wo = [dict(w) for w in base["wo"]]
    issues = _link(maximo, unit_rows, wo)
    return {**base, "maximo": maximo, "unitRows": unit_rows, "wo": wo, "fo": [], "sr": [], "issues": issues}


def _parse(wb, snapshot):
    maximo = _maximo(list(rows(wb[ASSETS_SHEET], 1)))

    wo = []
    for r in rows(wb[WO_SHEET], 1):
        kks = text(r.get("Asset")).upper()
        number_ = text(r.get("Work Order"))
        if not kks or not number_:
            continue
        plant, unit = location(text(r.get("Unit")), text(r.get("Location")), kks)
        wo.append({
            "kks": kks, "plant": plant, "unit": unit, "id": number_, "desc": text(r.get("Description")),
            "type": text(r.get("Work Type")).upper(), "status": text(r.get("Status")).upper(),
            "date": iso(r.get("WO Report Date")), "finish": iso(r.get("Actual Finish")),
            "sr": text(r.get("Nomor SR")), "systems": [],
        })

    unit_rows = []
    for name in UNIT_SHEETS:
        for kks, row in unit_sheet_rows(wb[name]):
            plant, unit = location(kks)
            points = [p for p in (text(x) for x in text(row[13]).split(",")) if p]
            sheet_well = text(row[9]).upper()
            unit_rows.append({
                "kks": kks, "plant": plant, "unit": unit, "desc": text(row[2]),
                "sheetWell": sheet_well, "summaryWell": sheet_well, "wellness": sheet_well,
                "sheetAcr": number(row[10]), "sheetMpi": number(row[11]), "sheetAge": text(row[5]),
                "ageCategory": text(row[6]).upper(), "operatingAge": text(row[14]), "spare": text(row[8]), "points": points,
                "condition": text(row[3]), "conditionCategory": text(row[4]).upper(),
                "actionFO": bool(wo_kinds(points) & set(NON_TACTICAL)),
                "top": False, "systems": [],
            })
    issues = _link(maximo, unit_rows, wo)

    scores = sorted(r["sheetAcr"] for r in unit_rows if r["sheetAcr"] is not None)
    cutoff = percentile(scores, 0.7)
    for r in unit_rows:
        r["top"] = cutoff is not None and r["sheetAcr"] is not None and r["sheetAcr"] >= cutoff

    # This workbook has no OEE (FO) or SR sheet.
    return {
        "snapshot": snapshot, "maximo": maximo, "unitRows": unit_rows, "fo": [], "sr": [], "wo": wo, "issues": issues,
        "cutoff": cutoff, "size": len(scores), "topCount": sum(r["top"] for r in unit_rows),
        "observedMonths": [],
    }


def mpi_top(unit_rows):
    """Top 10% MPI (highest values): the 90th-percentile cutoff, rows at or above it flagged topMpi."""
    scores = sorted(r["sheetMpi"] for r in unit_rows if r.get("sheetMpi") is not None)
    cutoff = percentile(scores, 0.9)
    for r in unit_rows:
        r["topMpi"] = cutoff is not None and r.get("sheetMpi") is not None and r["sheetMpi"] >= cutoff
    return cutoff, len(scores), sum(r["topMpi"] for r in unit_rows)


def issue(kind, row, note):
    return {"kind": kind, "kks": row["kks"], "plant": row["plant"], "unit": row["unit"], "note": note, "systems": row["systems"]}


def percentile(values, q):
    if not values:
        return None
    position = (len(values) - 1) * q
    low = int(position)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (position - low)


PRIORITY_GROUPS = [
    "Top 30% ACR · Ada WO EM/CM", "Top 30% ACR · Ada WO CD",
    "Di luar Top 30% ACR · Ada WO EM/CM", "Di luar Top 30% ACR · Ada WO CD",
    "Tanpa riwayat WO · ACR tertinggi",
]


def priority_group(row):
    """1-5 from Tindak Lanjut (column N): Top 30% ACR with WO EM/CM, then with WO CD; the same outside the Top 30%;
    then assets without WO history. One occurrence is enough; the count does not matter."""
    kinds = wo_kinds(row["points"])
    if kinds & set(NON_TACTICAL):
        kind = 1
    elif kinds & set(TACTICAL):
        kind = 2
    else:
        return 5
    return kind if row["top"] else kind + 2


REVIEWED_DAYS = 90  # every asset is reviewed again 90 days after its last Engineering Judgement


def review_window(row):
    return REVIEWED_DAYS


def reviewed(judgement, snapshot, days=REVIEWED_DAYS):
    """Engineering Judgement updated within `days` before the data date: treated as already checked."""
    if not judgement or not snapshot:
        return False
    try:
        age = (date.fromisoformat(snapshot[:10]) - date.fromisoformat(judgement[:10])).days
    except ValueError:
        return False
    return age <= days


def em_cm_dates(wo):
    """Report dates of WO EM/CM per KKS, counting only WOs whose description names their type (as Tindak Lanjut does)."""
    dates = defaultdict(list)
    for w in wo or []:
        if w["type"] in NON_TACTICAL and re.search(rf"\b{w['type']}\b", w["desc"].upper()) and w.get("date"):
            dates[w["kks"]].append(w["date"][:10])
    return dates


def priority(unit_rows, maximo=None, snapshot=None, wo=None):
    """All unit rows ranked by group. An asset counts as already reviewed ("reviewed", left out of the review list)
    when its Engineering Judgement is within 90 days of the data date, unless a WO EM/CM was reported after that
    Judgement."""
    judgements = {m["kks"]: m.get("judgement", "") for m in maximo or []}
    later = em_cm_dates(wo)
    rows = []
    for r in unit_rows:
        judgement = judgements.get(r["kks"], "")
        new_em_cm = bool(judgement) and any(d > judgement[:10] for d in later.get(r["kks"], []))
        rows.append({**r, "group": priority_group(r), "judgement": judgement, "reviewWindow": review_window(r),
                     "newEmCm": new_em_cm, "reviewed": reviewed(judgement, snapshot, review_window(r)) and not new_em_cm})
    return sorted(rows, key=lambda r: (r["group"], -(r["sheetAcr"] if r["sheetAcr"] is not None else float("-inf")), r["kks"]))


def history(snapshots):
    return [{"date": date, "states": {r["kks"]: r["summaryWell"] for r in rows if r["summaryWell"] in VALID}}
            for date, rows in snapshots]


def wo_count(points):
    """Total WOs in Tindak Lanjut points such as "EM (2x)"; a point without a count is one WO."""
    total = 0
    for p in points:
        m = re.match(r"\s*(?:EM|CM|CD)\b(?:.*?\((\d+)\s*x\))?", p, re.I)
        if m:
            total += int(m.group(1) or 1)
    return total


def wo_kind(row):
    """EM, CM or CD when the WO description names its type, else ""."""
    found = set(re.findall(r"\b(EM|CM|CD)\b", row["desc"].upper()))
    return row["type"] if row["type"] in found else min(found, default="")


def _days(start, end):
    try:
        return (date.fromisoformat(end[:10]) - date.fromisoformat(start[:10])).days
    except (TypeError, ValueError):
        return None


def full_years(start, end):
    if not start or start[:10] > end[:10]:
        return None
    return int(end[:4]) - int(start[:4]) - (end[5:10] < start[5:10])


def judgement_age(judgement, snapshot):
    return _days(judgement, snapshot) if judgement else None


def judgement_bucket(judgement, snapshot):
    age = judgement_age(judgement, snapshot)
    if age is None:
        return "Tanggal kosong/tidak valid"
    if age < 0:
        return "Tanggal setelah acuan"
    for limit, label in [(30, "≤30 hari"), (90, "31–90 hari"), (180, "91–180 hari"), (365, "181–365 hari")]:
        if age <= limit:
            return label
    return ">1 tahun"


def quality_issues(maximo, unit_rows, snapshot):
    """MAXIMO data checks for the assets in the unit sheets, as on the Kualitas Data page."""
    by_kks = {m["kks"]: m for m in maximo}
    findings = []
    for unit in unit_rows:
        row = by_kks.get(unit["kks"])
        if row is None:
            findings.append({**unit, "kind": "KKS tidak ditemukan", "note": "KKS tidak ditemukan pada data aset",
                             "install": "", "maxAge": None})
            continue
        age = full_years(row["install"], snapshot)
        add = lambda kind, note: findings.append({**row, "kind": kind, "note": note, "maxAge": age})
        if row["wellness"] not in VALID:
            add("Last Wellness kosong/tidak valid", "Last Wellness: " + row["wellness"] if row["wellness"] else "Last Wellness kosong")
        if age is None:
            add("Install Date kosong/tidak valid", row["installRaw"] or "Install Date kosong")
        if not row["operation"]:
            add("Status operasi kosong", "Status operasi kosong")
        if not row["plant"]:
            add("PLTA belum terpetakan", "Kode unit tidak dikenali")
        if not row["judgement"]:
            add("Tanggal Judgement kosong/tidak valid", "Last Engineering Judgement kosong")
    return findings
