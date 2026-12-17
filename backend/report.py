"""'Hasil Asset Wellness' report: a status table per PLTA unit for one or two periods, percent of total,
and comparison charts, as an Excel workbook or a PowerPoint slide. Charts are native so they stay editable."""
import io

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.chart.marker import Marker
from openpyxl.chart.series import SeriesLabel
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
STATUSES = ["HIJAU", "KUNING", "MERAH"]
HEAD = {"HIJAU": "92D050", "KUNING": "FFFF00", "MERAH": "FF0000"}
PERIOD_FILL = ["FFC000", "00B0F0"]
# Series colours: earlier period first (darker), later period second, as in the reference slide.
SERIES = {"HIJAU": ["00B050", "92D050"], "KUNING": ["FFC000", "FFFF00"], "MERAH": ["C00000", "FF0000"]}
LINE = {"HIJAU": "70AD47", "KUNING": "E6C700", "MERAH": "E00000"}
TITLE_COLOR = "1B5E78"
PERCENT_LABEL = "PERCENT (%) OF TOTAL ASSET"
COMPARISON_TITLE = "Perbandingan Asset Wellness"


def _percentages(report):
    """Share of each status in each period's total, per period."""
    result = []
    for p in range(len(report.periods)):
        totals = [sum(row.counts[p][s] for row in report.rows) for s in range(3)]
        grand = sum(totals) or 1
        result.append([t / grand for t in totals])
    return result


def _values_only():
    labels = DataLabelList()
    labels.showVal = True
    labels.showSerName = labels.showCatName = labels.showLegendKey = labels.showPercent = False
    return labels


def _short(label):
    return label.split(" · ")[0]


def report_xlsx(report) -> bytes:
    periods, rows = report.periods, report.rows
    wb = Workbook()
    ws = wb.active
    ws.title = "Hasil Asset Wellness"
    thin = Side(style="thin", color="808080")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    center = Alignment(horizontal="center", vertical="center")
    ws["A1"] = report.title.upper()
    ws["A1"].font = Font(size=18, bold=True, color=TITLE_COLOR)
    ws.column_dimensions["A"].width = 34
    for p, period in enumerate(periods):
        first = 2 + p * 3
        ws.merge_cells(start_row=3, start_column=first, end_row=3, end_column=first + 2)
        cell = ws.cell(3, first, period.upper())
        cell.fill, cell.alignment, cell.font = PatternFill("solid", fgColor=PERIOD_FILL[p % 2]), center, Font(bold=True)
        for s, status in enumerate(STATUSES):
            head = ws.cell(4, first + s, status)
            head.fill = PatternFill("solid", fgColor=HEAD[status])
            head.font = Font(bold=True, color="FFFFFF" if status == "MERAH" else "000000")
            head.alignment = center
            ws.column_dimensions[get_column_letter(first + s)].width = 11
    for column in range(1, 2 + 3 * len(periods)):
        for r in (3, 4):
            ws.cell(r, column).border = box
    first_row = 5
    for i, row in enumerate(rows):
        r = first_row + i
        label = ws.cell(r, 1, row.label.upper())
        label.font, label.fill, label.border = Font(bold=True), PatternFill("solid", fgColor="D9D9D9"), box
        for p in range(len(periods)):
            for s in range(3):
                cell = ws.cell(r, 2 + p * 3 + s, row.counts[p][s])
                cell.alignment, cell.border = center, box
    last_row = first_row + len(rows) - 1
    total_row, percent_row = last_row + 1, last_row + 2
    ws.cell(total_row, 1, "TOTAL ASSET").font = Font(bold=True)
    ws.cell(percent_row, 1, PERCENT_LABEL).font = Font(bold=True)
    for p in range(len(periods)):
        first = 2 + p * 3
        span = f"${get_column_letter(first)}${total_row}:${get_column_letter(first + 2)}${total_row}"
        for s in range(3):
            column = get_column_letter(first + s)
            total = ws.cell(total_row, first + s, f"=SUM({column}{first_row}:{column}{last_row})")
            share = ws.cell(percent_row, first + s, f"=IF(SUM({span})=0,0,{column}{total_row}/SUM({span}))")
            share.number_format = "0.00%"
            for cell in (total, share):
                cell.alignment, cell.border, cell.font = center, box, Font(bold=p == 0)
    for r in (total_row, percent_row):
        ws.cell(r, 1).border = box
        ws.row_dimensions[r].height = 22

    # Openpyxl writes formulas without results; Excel computes them on open. Charts read the cells.
    bar = BarChart()
    bar.type, bar.grouping = "col", "clustered"
    bar.title = "ASSET WELLNESS PERBANDINGAN" + (f" ({_short(periods[1]).upper()} VS {_short(periods[0]).upper()})" if len(periods) == 2 else "")
    bar.y_axis.number_format, bar.y_axis.majorGridlines = "0%", None
    bar.y_axis.scaling.min, bar.y_axis.scaling.max = 0, 1
    bar.height, bar.width = 9, 16
    for s, status in enumerate(STATUSES):
        for p, period in enumerate(periods):
            column = 2 + p * 3 + s
            ref = Reference(ws, min_col=column, min_row=percent_row, max_row=percent_row)
            bar.add_data(ref, titles_from_data=False)
            series = bar.series[-1]
            series.tx = SeriesLabel(v=f"{status} {_short(period).upper()}")
            series.graphicalProperties.solidFill = SERIES[status][p if len(periods) == 2 else 1]
            series.dLbls = _values_only()
            series.dLbls.numFmt = "0.00%"
    bar.set_categories(Reference(ws, min_col=1, min_row=percent_row, max_row=percent_row))
    bar.legend.position = "b"
    side = get_column_letter(3 * len(periods) + 3)
    ws.add_chart(bar, f"{side}3")

    for s, status in enumerate(STATUSES):
        line = LineChart()
        line.title = f"ASSET WELLNESS PERBANDINGAN ({status})" if len(periods) == 2 else f"ASSET WELLNESS ({status})"
        line.height, line.width = 8, 16
        for p, period in enumerate(periods):
            column = 2 + p * 3 + s
            line.add_data(Reference(ws, min_col=column, min_row=first_row, max_row=last_row), titles_from_data=False)
            series = line.series[-1]
            series.tx = SeriesLabel(v=f"{status} {_short(period).upper()}")
            series.graphicalProperties.line.solidFill = LINE[status]
            series.graphicalProperties.line.width = 28000
            if len(periods) == 2 and p == 0:
                series.graphicalProperties.line.dashStyle = "dash"
            series.marker = Marker(symbol="circle", size=6)
            series.marker.graphicalProperties.solidFill = "000000"
            series.smooth = False
            series.dLbls = _values_only()
        line.set_categories(Reference(ws, min_col=1, min_row=first_row, max_row=last_row))
        line.legend.position = "b"
        line.y_axis.majorGridlines = None
        ws.add_chart(line, f"{side}{21 + s * 17}")
    _plant_sheets(wb, report)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


PLANT_SHEETS = ["Batang Agam", "Maninjau", "Singkarak"]
UNCONFIRMED_FILL = "D9D9D9"  # age category not confirmed yet


def _plant_sheets(wb, report):
    """One sheet per PLTA laid out like the BB/BM/BS sheets of the database (columns B to L), with the age category
    as confirmed in the dashboard (unconfirmed categories shaded light grey), plus the last Engineering Judgement date
    in M."""
    assets = getattr(report, "assets", None) or []
    if not assets:
        return
    thin = Side(style="thin", color="000000")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill("solid", fgColor="FFFF00")
    center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    widths = {"A": 3, "B": 29, "C": 59, "D": 15, "E": 9, "F": 12, "G": 9, "H": 34, "I": 21.5, "J": 12, "K": 9, "L": 9, "M": 16}
    stamp = getattr(report, "downloadedAt", "") or ""
    for plant in PLANT_SHEETS:
        rows = [a for a in assets if a.plant == plant]
        ws = wb.create_sheet(plant)
        ws["B1"] = f"Diunduh: {stamp}" if stamp else "Diunduh"
        ws["B1"].font = Font(italic=True, color="595959")
        ws["C1"] = f"PLTA {plant} · {len(rows)} aset · Abu-abu: kategori umur belum dikonfirmasi"
        ws["C1"].font = Font(color="595959")
        for cell, text in [("B2", "KKS Number"), ("C2", "Deskripsi"), ("D2", "Kondisi Teknis"), ("F2", "Usia Operasi"),
                           ("H2", "Rencana Tindak Lanjut"), ("I2", "Ketersediaan Spare Part / RE / non OEM"),
                           ("J2", "Asset Wellness"), ("K2", "ACR"), ("L2", "MPI"), ("M2", "Engineering Judgement"),
                           ("D3", "Kondisi Terkini"), ("E3", "Kategori"), ("F3", "Umur"), ("G3", "Kategori")]:
            ws[cell] = text
        for column in "BCHIJKLM":
            ws.merge_cells(f"{column}2:{column}3")
        ws.merge_cells("D2:E2")
        ws.merge_cells("F2:G2")
        for r in (2, 3):
            for column in "BCDEFGHIJKLM":
                cell = ws[f"{column}{r}"]
                cell.fill, cell.font, cell.alignment, cell.border = head_fill, Font(bold=True), center, box
        for i, a in enumerate(rows):
            r = 4 + i
            values = [a.kks, a.desc, a.condition, a.conditionCategory, a.age, a.ageCategory, a.plan, a.spare, a.wellness, a.acr, a.mpi, a.judgement]
            for column, value in zip("BCDEFGHIJKLM", values):
                cell = ws[f"{column}{r}"]
                cell.value = value if value not in ("", None) else None
                cell.border = box
                cell.alignment = Alignment(vertical="top", wrap_text=column in "CH",
                                           horizontal="center" if column in "EGJM" else None)
                if column in "KL":
                    cell.number_format = "0.00"
            if a.ageCategory and not a.ageConfirmed:
                ws[f"G{r}"].fill = PatternFill("solid", fgColor=UNCONFIRMED_FILL)
        for column, width in widths.items():
            ws.column_dimensions[column].width = width
        ws.freeze_panes = "C4"


PIE_PLANTS = ["Singkarak", "Maninjau", "Batang Agam"]
PIE_COLORS = {"HIJAU": "00B050", "KUNING": "FFC000", "MERAH": "FF0000"}


def _plant_totals(report, period):
    """Hijau, Kuning and Merah counts per PLTA for one period, from the report rows ("Singkarak · Unit 1")."""
    totals = {plant: [0, 0, 0] for plant in PIE_PLANTS}
    for row in report.rows:
        plant = row.label.split(" · ")[0]
        if plant in totals:
            for s in range(3):
                totals[plant][s] += row.counts[period][s]
    return totals


def _distribution_slide(prs, report):
    """First slide: current Wellness (the latest period, after any change) per PLTA and for UBP Bukittinggi."""
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    rgb = lambda hex_: RGBColor.from_string(hex_)
    period = len(report.periods) - 1
    totals = _plant_totals(report, period)
    ubp = [sum(totals[p][s] for p in PIE_PLANTS) for s in range(3)]
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    title = slide.shapes.add_textbox(Inches(0.3), Inches(0.15), Inches(12.5), Inches(0.7)).text_frame
    title.text = "RINGKASAN ASSET WELLNESS SAAT INI"
    run = title.paragraphs[0].runs[0]
    run.font.size, run.font.bold, run.font.color.rgb = Pt(30), True, rgb(TITLE_COLOR)
    sub = title.add_paragraph()
    sub.text = f"UBP Bukittinggi · {report.periods[period]}"
    sub.runs[0].font.size, sub.runs[0].font.color.rgb = Pt(11), rgb("595959")

    def pie(x, name, counts, highlight=False):
        total = sum(counts)
        if highlight:
            frame = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x - Inches(0.05), Inches(1.05), Inches(3.15), Inches(3.75))
            frame.fill.solid()
            frame.fill.fore_color.rgb = rgb("EEF4F7")
            frame.line.color.rgb = rgb(TITLE_COLOR)
        data = CategoryChartData()
        data.categories = [f"{s.title()} ({counts[i]})" for i, s in enumerate(STATUSES)]
        data.add_series(name, [c / total if total else 0 for c in counts], number_format="0.0%")
        chart = slide.shapes.add_chart(XL_CHART_TYPE.PIE, x, Inches(1.1), Inches(3.05), Inches(3.65), data).chart
        chart.has_title = True
        chart.chart_title.text_frame.text = f"{name}\n{total} aset"
        for i, para in enumerate(chart.chart_title.text_frame.paragraphs):
            for r in para.runs:
                r.font.size, r.font.bold = (Pt(14), True) if i == 0 else (Pt(10), False)
        chart.has_legend, chart.legend.position, chart.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
        chart.legend.font.size = Pt(10)
        plot = chart.plots[0]
        for i, status in enumerate(STATUSES):
            point = plot.series[0].points[i]
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = rgb(PIE_COLORS[status])
            point.format.line.color.rgb = rgb("FFFFFF")
        plot.has_data_labels = True
        labels = plot.data_labels
        labels.show_value, labels.number_format, labels.number_format_is_linked = True, "0.0%", False
        labels.font.size, labels.position = Pt(9), XL_LABEL_POSITION.BEST_FIT

    for i, plant in enumerate(PIE_PLANTS):
        pie(Inches(0.3) + i * Inches(3.2), f"PLTA {plant}", totals[plant])
    pie(Inches(0.3) + 3 * Inches(3.2) + Inches(0.1), "UBP Bukittinggi", ubp, highlight=True)

    # Summary table: counts and shares per PLTA and for UBP Bukittinggi.
    headers = ["", "Hijau", "Kuning", "Merah", "Total", "% Hijau", "% Kuning", "% Merah"]
    rows = [(f"PLTA {p}", totals[p]) for p in PIE_PLANTS] + [("UBP Bukittinggi", ubp)]
    table = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(1.2), Inches(5.05), Inches(10.9), Inches(2.0)).table
    table.columns[0].width = Inches(2.8)
    for c in range(1, len(headers)):
        table.columns[c].width = Emu(int(Inches(8.1) / (len(headers) - 1)))
    head_fill = {"Hijau": HEAD["HIJAU"], "Kuning": HEAD["KUNING"], "Merah": HEAD["MERAH"]}

    def put(r, c, text, fill="FFFFFF", bold=False, color="000000", align=PP_ALIGN.CENTER):
        cell = table.cell(r, c)
        cell.text = str(text)
        para = cell.text_frame.paragraphs[0]
        para.alignment = align
        font = para.runs[0].font if para.runs else para.font
        font.size, font.bold, font.color.rgb = Pt(11), bold, rgb(color)
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(fill)

    for c, text in enumerate(headers):
        put(0, c, text, head_fill.get(text, "D9D9D9"), True, "FFFFFF" if text == "Merah" else "000000")
    for r, (name, counts) in enumerate(rows, 1):
        total = sum(counts) or 1
        last = r == len(rows)
        put(r, 0, name, "D9D9D9" if not last else "BDD7EE", True, align=PP_ALIGN.LEFT)
        for c, value in enumerate(counts + [sum(counts)], 1):
            put(r, c, value, "FFFFFF" if not last else "DDEBF7", last)
        for c, value in enumerate(counts, 5):
            put(r, c, f"{value / total * 100:.2f}%".replace(".", ","), "FFFFFF" if not last else "DDEBF7", last)


def report_pptx(report) -> bytes:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION, XL_MARKER_STYLE
    from pptx.enum.dml import MSO_LINE
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    periods, rows = report.periods, report.rows
    shares = _percentages(report)
    rgb = lambda hex_: RGBColor.from_string(hex_)
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    _distribution_slide(prs, report)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    title = slide.shapes.add_textbox(Inches(0.3), Inches(0.15), Inches(7.5), Inches(0.7)).text_frame
    title.text = COMPARISON_TITLE.upper()
    title.paragraphs[0].runs[0].font.size = Pt(24)
    title.paragraphs[0].runs[0].font.bold = True
    title.paragraphs[0].runs[0].font.color.rgb = rgb(TITLE_COLOR)
    if report.subtitle:
        p = title.add_paragraph()
        p.text = report.subtitle
        p.runs[0].font.size, p.runs[0].font.color.rgb = Pt(11), rgb("595959")

    columns = 1 + 3 * len(periods)
    table_rows = 2 + len(rows) + 1
    table_height = Inches(min(4.0, 0.24 * table_rows))
    shape = slide.shapes.add_table(table_rows, columns, Inches(0.3), Inches(1.05), Inches(6.4), table_height)
    table = shape.table
    table.columns[0].width = Inches(6.4 - 0.62 * (columns - 1))
    for c in range(1, columns):
        table.columns[c].width = Inches(0.62)
    for r in range(table_rows):
        table.rows[r].height = Emu(int(table_height / table_rows))

    def put(r, c, text, fill=None, bold=False, color="000000", align=PP_ALIGN.CENTER, size=8):
        cell = table.cell(r, c)
        cell.text = str(text)
        cell.margin_top = cell.margin_bottom = Emu(0)
        cell.margin_left = cell.margin_right = Inches(0.04)
        para = cell.text_frame.paragraphs[0]
        para.alignment = align
        font = para.runs[0].font if para.runs else para.font
        font.size, font.bold, font.color.rgb = Pt(size), bold, rgb(color)
        cell.fill.solid()
        cell.fill.fore_color.rgb = rgb(fill or "FFFFFF")

    put(0, 0, "")
    put(1, 0, "")
    for p, period in enumerate(periods):
        first = 1 + p * 3
        table.cell(0, first).merge(table.cell(0, first + 2))
        put(0, first, period.upper(), PERIOD_FILL[p % 2], True)
        for s, status in enumerate(STATUSES):
            put(1, first + s, status, HEAD[status], True, "FFFFFF" if status == "MERAH" else "000000")
    for i, row in enumerate(rows):
        put(2 + i, 0, row.label.upper(), "D9D9D9", True, align=PP_ALIGN.LEFT)
        for p in range(len(periods)):
            for s in range(3):
                put(2 + i, 1 + p * 3 + s, row.counts[p][s])
    last = table_rows - 1
    put(last, 0, PERCENT_LABEL, None, True, align=PP_ALIGN.LEFT)
    for p in range(len(periods)):
        for s in range(3):
            put(last, 1 + p * 3 + s, f"{shares[p][s] * 100:.2f}%".replace(".", ","), None, p == 0)

    # Percent of total: one category, one bar per status and period.
    chart_data = CategoryChartData()
    chart_data.categories = [PERCENT_LABEL]
    order = [(s, p) for s in range(3) for p in range(len(periods))]
    for s, p in order:
        chart_data.add_series(f"{STATUSES[s]} {_short(periods[p]).upper()}", [round(shares[p][s], 4)], number_format="0.00%")
    border = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(7.0), Inches(0.3), Inches(6.0), Inches(4.6))
    border.fill.background()
    border.line.color.rgb, border.line.width = rgb("000000"), Pt(1)
    frame = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(7.05), Inches(0.35), Inches(5.9), Inches(4.5), chart_data)
    chart = frame.chart
    chart.has_title = True
    chart.chart_title.text_frame.text = "ASSET WELLNESS PERBANDINGAN" + (
        f" ({_short(periods[1]).upper()} VS {_short(periods[0]).upper()})" if len(periods) == 2 else f" ({_short(periods[0]).upper()})")
    chart.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(12)
    chart.chart_title.text_frame.paragraphs[0].runs[0].font.bold = True
    chart.has_legend, chart.legend.position, chart.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
    chart.legend.font.size = Pt(9)
    chart.value_axis.tick_labels.number_format = "0.00%"
    chart.value_axis.tick_labels.number_format_is_linked = False
    chart.value_axis.tick_labels.font.size = Pt(9)
    chart.value_axis.has_major_gridlines = False
    chart.value_axis.maximum_scale, chart.value_axis.minimum_scale = 1.0, 0
    chart.category_axis.tick_labels.font.size = Pt(9)
    plot = chart.plots[0]
    plot.gap_width, plot.overlap = 60, 0
    for (s, p), series in zip(order, plot.series):
        series.format.fill.solid()
        series.format.fill.fore_color.rgb = rgb(SERIES[STATUSES[s]][p if len(periods) == 2 else 1])
        labels = series.data_labels
        labels.show_value, labels.number_format, labels.number_format_is_linked = True, "0.00%", False
        labels.font.size, labels.position = Pt(9), XL_LABEL_POSITION.OUTSIDE_END

    # One line chart per status across PLTA units; the earlier period is dashed.
    order_lines = ["MERAH", "KUNING", "HIJAU"]
    width = Inches(4.2)
    for i, status in enumerate(order_lines):
        s = STATUSES.index(status)
        data = CategoryChartData()
        data.categories = [row.label for row in rows]
        for p, period in enumerate(periods):
            data.add_series(f"{status} {_short(period).upper()}", [row.counts[p][s] for row in rows])
        frame = slide.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, Inches(0.3) + i * (width + Inches(0.15)), Inches(5.0),
                                       width, Inches(2.4), data)
        chart = frame.chart
        chart.has_title = True
        chart.chart_title.text_frame.text = (f"ASSET WELLNESS PERBANDINGAN ({status})" if len(periods) == 2 else f"ASSET WELLNESS ({status})")
        chart.chart_title.text_frame.paragraphs[0].runs[0].font.size = Pt(10)
        chart.has_legend, chart.legend.position, chart.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
        chart.legend.font.size = Pt(8)
        chart.value_axis.has_major_gridlines = False
        chart.value_axis.tick_labels.font.size = Pt(8)
        chart.category_axis.tick_labels.font.size = Pt(7)
        for p, series in enumerate(chart.plots[0].series):
            series.smooth = False
            series.format.line.color.rgb = rgb(LINE[status])
            series.format.line.width = Pt(2)
            if len(periods) == 2 and p == 0:
                series.format.line.dash_style = MSO_LINE.DASH
            series.marker.style, series.marker.size = XL_MARKER_STYLE.CIRCLE, 5
            series.marker.format.fill.solid()
            series.marker.format.fill.fore_color.rgb = rgb("000000")
            labels = series.data_labels
            labels.show_value, labels.font.size, labels.position = True, Pt(8), XL_LABEL_POSITION.ABOVE
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def changes_docx(body) -> bytes:
    """Word table of assets whose Wellness changed between two dates: No., Kode Aset, Deskripsi, Kondisi Terkini
    (left blank for the reviewer), Tindak Lanjut (MAXIMO Rekomendasi Program), using the data of date B."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.left_margin = section.right_margin = Cm(2)
    section.top_margin = section.bottom_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(11)

    title = doc.add_paragraph()
    run = title.add_run(body.title)
    run.bold, run.font.size, run.font.color.rgb = True, Pt(16), RGBColor.from_string(TITLE_COLOR)
    info = doc.add_paragraph()
    info.add_run(f"Perbandingan {body.periods[0]} dan {body.periods[1]} · {len(body.rows)} aset").font.size = Pt(10)
    if body.source:
        info.add_run(f"\nDeskripsi dan Tindak Lanjut dari data {body.source}").font.size = Pt(10)
    if body.subtitle:
        info.add_run("\n" + body.subtitle).font.size = Pt(10)

    widths = [Cm(1.1), Cm(4.0), Cm(4.2), Cm(4.2), Cm(3.5)]
    table = doc.add_table(rows=1, cols=5)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False

    def shade(cell, fill):
        props = cell._tc.get_or_add_tcPr()
        node = OxmlElement("w:shd")
        node.set(qn("w:val"), "clear")
        node.set(qn("w:color"), "auto")
        node.set(qn("w:fill"), fill)
        props.append(node)

    def write(cell, text, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT):
        cell.text = ""
        para = cell.paragraphs[0]
        para.alignment = align
        para.paragraph_format.space_after = Pt(0)
        run = para.add_run(text)
        run.bold, run.font.size = bold, Pt(10)

    headers = ["No.", "Kode Aset", "Deskripsi", "Kondisi Terkini", "Tindak Lanjut"]
    for i, cell in enumerate(table.rows[0].cells):
        write(cell, headers[i], True, WD_ALIGN_PARAGRAPH.CENTER)
        shade(cell, "D9E2F3")
    # Repeat the header row on every page.
    header_props = table.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    header_props.append(repeat)
    for number, row in enumerate(body.rows, 1):
        cells = table.add_row().cells
        write(cells[0], str(number), align=WD_ALIGN_PARAGRAPH.CENTER)
        write(cells[1], row.kks)
        write(cells[2], row.desc)
        write(cells[3], "")
        write(cells[4], row.program)
        table.rows[-1].height = Cm(1.0)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)
    for i, column in enumerate(table.columns):
        column.width = widths[i]
    for row in table.rows:
        for i, cell in enumerate(row.cells):
            cell.width = widths[i]
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
