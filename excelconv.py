"""Конвертер таблиц Excel (.xlsx, .xlsm, .xls) в PDF с поддержкой кириллицы."""
import datetime
import os
import re
import zipfile
from xml.sax.saxutils import escape as xml_escape

from docconv import ConversionError, _BAD, _register_fonts
from i18n import T

FORMATS = ["xlsx", "xlsm", "xls"]
_ALIASES = {"xlsx": "xlsx", "xlsm": "xlsm", "xls": "xls"}


def detect(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    return _ALIASES.get(ext)


def _fmt_number(v, num_fmt=""):
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, int):
        return str(v)
    if "%" in (num_fmt or ""):
        pct = v * 100.0
        if abs(pct - round(pct)) < 1e-9:
            return f"{int(round(pct))}%"
        return f"{pct:.2f}".rstrip("0").rstrip(".") + "%"
    if abs(v) < 1e12 and abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    if 1e-6 <= abs(v) < 1e12:
        return f"{v:.6f}".rstrip("0").rstrip(".")
    return str(v)


def _fmt_value(v, num_fmt=""):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, datetime.datetime):
        if v.hour == 0 and v.minute == 0 and v.second == 0:
            return v.strftime("%d.%m.%Y")
        return v.strftime("%d.%m.%Y %H:%M")
    if isinstance(v, datetime.date):
        return v.strftime("%d.%m.%Y")
    if isinstance(v, datetime.time):
        return v.strftime("%H:%M:%S")
    if isinstance(v, (int, float)):
        return _fmt_number(v, num_fmt)
    return str(v).strip()


def _clean_text(s):
    return _BAD.sub("", s)


def _norm_align(raw, value):
    if raw in ("center", "centerContinuous"):
        return "C"
    if raw == "right":
        return "R"
    if raw == "left":
        return "L"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "R"
    return "L"


def _trim_grid(grid, col_hints, merges):
    """Удаляет полностью пустые внешние строки и столбцы, пересчитывает объединения."""
    non_empty_rows = [r for r, row in enumerate(grid) if any(c[0] for c in row)]
    if not non_empty_rows:
        return None
    r0, r1 = non_empty_rows[0], non_empty_rows[-1]
    non_empty_cols = [
        c for c in range(len(grid[0]))
        if any(grid[r][c][0] for r in range(r0, r1 + 1))
    ]
    if not non_empty_cols:
        return None
    c0, c1 = non_empty_cols[0], non_empty_cols[-1]

    trimmed = [row[c0:c1 + 1] for row in grid[r0:r1 + 1]]
    hints = col_hints[c0:c1 + 1]
    adj_merges = []
    for mr0, mc0, mr1, mc1 in merges:
        nr0, nc0 = max(0, mr0 - r0), max(0, mc0 - c0)
        nr1, nc1 = min(r1 - r0, mr1 - r0), min(c1 - c0, mc1 - c0)
        if nr0 <= nr1 and nc0 <= nc1 and (nr0 != nr1 or nc0 != nc1):
            adj_merges.append((nr0, nc0, nr1, nc1))
    return trimmed, hints, adj_merges


def _read_xlsx(path):
    # Зашифрованный XLSX/XLSM хранится в контейнере OLE2
    with open(path, "rb") as f:
        magic = f.read(8)
    if magic == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
        raise ConversionError(T("err_excel_pass"))

    import openpyxl
    from openpyxl.utils import get_column_letter
    from openpyxl.utils.exceptions import InvalidFileException

    try:
        wb = openpyxl.load_workbook(path, data_only=True)
    except (zipfile.BadZipFile, InvalidFileException) as e:
        raise ConversionError(T("err_read", e=e)) from e

    sheets = []
    try:
        visible = [ws for ws in wb.worksheets if ws.sheet_state == "visible"]
        targets = visible or list(wb.worksheets)
        for ws in targets:
            cells_dict = getattr(ws, "_cells", None)
            if cells_dict is not None:
                populated = [(r, c) for (r, c), cell in cells_dict.items()
                             if cell.value is not None and str(cell.value) != ""]
                if not populated:
                    continue
                min_r = min(r for r, _ in populated)
                max_r = max(r for r, _ in populated)
                min_c = min(c for _, c in populated)
                max_c = max(c for _, c in populated)
            else:
                if not ws.max_row or not ws.max_column:
                    continue
                min_r, max_r = 1, ws.max_row
                min_c, max_c = 1, ws.max_column

            grid = []
            for r in range(min_r, max_r + 1):
                row_data = []
                for c in range(min_c, max_c + 1):
                    cell = ws.cell(r, c)
                    val = cell.value
                    txt = _clean_text(_fmt_value(val, getattr(cell, "number_format", "")))
                    bold = bool(cell.font and cell.font.bold)
                    align_raw = cell.alignment.horizontal if cell.alignment else None
                    row_data.append((txt, bold, _norm_align(align_raw, val)))
                grid.append(row_data)

            col_hints = []
            for c in range(min_c, max_c + 1):
                dim = ws.column_dimensions.get(get_column_letter(c))
                col_hints.append(float(dim.width) if dim and dim.width else 0.0)

            merges = []
            for rng in ws.merged_cells.ranges:
                merges.append((
                    rng.min_row - min_r, rng.min_col - min_c,
                    rng.max_row - min_r, rng.max_col - min_c,
                ))

            res = _trim_grid(grid, col_hints, merges)
            if res:
                trimmed, hints, adj_merges = res
                sheets.append(dict(
                    name=_clean_text(ws.title),
                    rows=trimmed,
                    col_hints=hints,
                    merges=adj_merges,
                ))
    finally:
        wb.close()
    return sheets


def _read_xls(path):
    import xlrd
    from xlrd.biffh import XLRDError

    try:
        try:
            wb = xlrd.open_workbook(path, formatting_info=True)
        except NotImplementedError:
            wb = xlrd.open_workbook(path, formatting_info=False)
    except XLRDError as e:
        msg = str(e).lower()
        if "encrypt" in msg or "password" in msg:
            raise ConversionError(T("err_excel_pass")) from e
        raise ConversionError(T("err_read", e=e)) from e

    sheets = []
    try:
        for idx in range(wb.nsheets):
            ws = wb.sheet_by_index(idx)
            if ws.nrows == 0 or ws.ncols == 0:
                continue
            grid = []
            for r in range(ws.nrows):
                row_data = []
                for c in range(ws.ncols):
                    cell = ws.cell(r, c)
                    ctype, val = cell.ctype, cell.value
                    if ctype == xlrd.XL_CELL_EMPTY or ctype == xlrd.XL_CELL_BLANK:
                        txt, align = "", "L"
                    elif ctype == xlrd.XL_CELL_DATE:
                        dt = xlrd.xldate_as_datetime(val, wb.datemode)
                        txt, align = _fmt_value(dt), "L"
                    elif ctype == xlrd.XL_CELL_BOOLEAN:
                        txt, align = ("TRUE" if val else "FALSE"), "C"
                    elif ctype == xlrd.XL_CELL_ERROR:
                        txt, align = "#ERR", "C"
                    elif ctype == xlrd.XL_CELL_NUMBER:
                        txt, align = _fmt_number(val), "R"
                    else:
                        txt, align = str(val).strip(), "L"
                    bold = False
                    if wb.formatting_info and cell.xf_index is not None:
                        try:
                            xf = wb.xf_list[cell.xf_index]
                            bold = bool(wb.font_list[xf.font_index].bold)
                            ha = xf.alignment.hor_align
                            if ha == 2:
                                align = "C"
                            elif ha == 3:
                                align = "R"
                            elif ha == 1:
                                align = "L"
                        except Exception:  # noqa: BLE001
                            pass
                    row_data.append((_clean_text(txt), bold, align))
                grid.append(row_data)

            col_hints = []
            for c in range(ws.ncols):
                info = ws.colinfo_map.get(c) if hasattr(ws, "colinfo_map") else None
                col_hints.append(info.width / 256.0 if info and info.width else 0.0)

            merges = [
                (rlo, clo, rhi - 1, chi - 1)
                for rlo, rhi, clo, chi in getattr(ws, "merged_cells", ())
            ]
            res = _trim_grid(grid, col_hints, merges)
            if res:
                trimmed, hints, adj_merges = res
                sheets.append(dict(
                    name=_clean_text(ws.name),
                    rows=trimmed,
                    col_hints=hints,
                    merges=adj_merges,
                ))
    finally:
        wb.release_resources()
    return sheets


def sheet_count(path):
    """Быстрое определение количества листов для карточки файла."""
    fmt = detect(path)
    if fmt is None:
        return None
    try:
        if fmt in ("xlsx", "xlsm"):
            with open(path, "rb") as f:
                if f.read(8) == b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1":
                    return None
            import openpyxl
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            try:
                return len(wb.sheetnames)
            finally:
                wb.close()
        import xlrd
        wb = xlrd.open_workbook(path, on_demand=True)
        try:
            return wb.nsheets
        finally:
            wb.release_resources()
    except Exception:  # noqa: BLE001
        return None


def _col_widths(sheet, usable_w):
    rows = sheet["rows"]
    ncols = len(rows[0])
    merged_spans = {
        (r, c) for r1, c1, r2, c2 in sheet["merges"]
        if c2 > c1 for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)
    }
    weights = []
    for c in range(ncols):
        max_len = 0
        for r, row in enumerate(rows[:300]):
            if (r, c) in merged_spans:
                continue
            txt = row[c][0]
            if txt:
                longest = max((len(line) for line in txt.splitlines()), default=0)
                max_len = max(max_len, min(longest, 42))
        hint = sheet["col_hints"][c]
        est = max(max_len * 0.9, min(hint, 42.0) * 0.85, 4.0)
        weights.append(est)

    total = sum(weights) or ncols
    min_w = min(24.0, usable_w / max(ncols, 1) * 0.55)
    raw = [max(min_w, usable_w * (w / total)) for w in weights]
    scale = usable_w / sum(raw)
    return [w * scale for w in raw], sum(weights) * 5.2


def _write_pdf(sheets, path, title, orientation="auto"):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate, Frame, NextPageTemplate, PageBreak, PageTemplate,
        Paragraph, Spacer, Table, TableStyle,
    )

    font, bold = _register_fonts()
    if font == "Helvetica" and any(
        ord(ch) > 255
        for sh in sheets
        for ch in sh["name"] + "".join(c[0] for r in sh["rows"] for c in r)
    ):
        raise ConversionError(T("err_font"))

    margin = 14 * mm
    pw_port, ph_port = A4
    pw_land, ph_land = landscape(A4)
    usable_port = pw_port - 2 * margin
    usable_land = pw_land - 2 * margin

    ink = colors.HexColor("#1D1B20")
    muted = colors.HexColor("#79747E")
    head_bg = colors.HexColor("#F3EDF7")
    zebra_bg = colors.HexColor("#FAF8FC")
    grid_col = colors.HexColor("#CAC4D0")
    box_col = colors.HexColor("#79747E")

    def draw_page(canvas, doc):
        canvas.saveState()
        canvas.setFont(font, 8)
        canvas.setFillColor(muted)
        canvas.drawRightString(doc.pagesize[0] - margin, 8 * mm, str(doc.page))
        canvas.restoreState()

    def make_tmpl(name, size):
        frame = Frame(margin, margin, size[0] - 2 * margin, size[1] - 2 * margin,
                      leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id=name)
        return PageTemplate(id=name, frames=[frame], onPage=draw_page, pagesize=size)

    def choose_orient(sh):
        if orientation in ("portrait", "landscape"):
            return orientation
        ncols = len(sh["rows"][0])
        _, est_px = _col_widths(sh, usable_port)
        return "portrait" if ncols <= 5 and est_px <= usable_port * 1.05 else "landscape"

    first_orient = choose_orient(sheets[0])
    templates = [make_tmpl("portrait", A4), make_tmpl("landscape", landscape(A4))]
    if first_orient == "landscape":
        templates.reverse()

    title_style = ParagraphStyle("sh_title", fontName=bold, fontSize=13, leading=17,
                                 spaceAfter=6, textColor=ink)

    align_map = {"L": TA_LEFT, "C": TA_CENTER, "R": TA_RIGHT}
    style_cache = {}

    def cell_style(size, leading, is_bold, align):
        key = (size, is_bold, align)
        if key not in style_cache:
            style_cache[key] = ParagraphStyle(
                f"c_{size}_{int(is_bold)}_{align}",
                fontName=bold if is_bold else font,
                fontSize=size,
                leading=leading,
                alignment=align_map[align],
                textColor=ink,
                wordWrap="CJK",
            )
        return style_cache[key]

    story = []
    for idx, sh in enumerate(sheets):
        ori = choose_orient(sh)
        if idx > 0:
            story.append(NextPageTemplate(ori))
            story.append(PageBreak())

        usable_w = usable_port if ori == "portrait" else usable_land
        rows = sh["rows"]
        ncols = len(rows[0])
        widths, _ = _col_widths(sh, usable_w)

        if ncols <= 6:
            fsize, leading, pad = 9, 11.5, 5
        elif ncols <= 10:
            fsize, leading, pad = 8, 10, 4
        elif ncols <= 15:
            fsize, leading, pad = 7, 9, 3
        else:
            fsize, leading, pad = 6.5, 8.2, 2.5

        story.append(Paragraph(xml_escape(sh["name"]), title_style))
        story.append(Spacer(1, 2))

        merged_covered = {
            (r, c) for r1, c1, r2, c2 in sh["merges"]
            for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)
            if (r, c) != (r1, c1)
        }

        data = []
        for r_idx, row in enumerate(rows):
            out_row = []
            for c_idx, (txt, is_bold, align) in enumerate(row):
                if (r_idx, c_idx) in merged_covered or not txt:
                    out_row.append("")
                else:
                    st = cell_style(fsize, leading, is_bold or r_idx == 0, align)
                    html_txt = xml_escape(txt).replace("\n", "<br/>")
                    out_row.append(Paragraph(html_txt, st))
            data.append(out_row)

        can_repeat = len(rows) > 1 and not any(r1 == 0 and r2 > 0 for r1, _, r2, _ in sh["merges"])
        tbl = Table(data, colWidths=widths, repeatRows=1 if can_repeat else 0)

        tstyle = [
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), pad),
            ("RIGHTPADDING", (0, 0), (-1, -1), pad),
            ("TOPPADDING", (0, 0), (-1, -1), max(2, pad - 1)),
            ("BOTTOMPADDING", (0, 0), (-1, -1), max(2, pad - 1)),
            ("BACKGROUND", (0, 0), (-1, 0), head_bg),
            ("GRID", (0, 0), (-1, -1), 0.4, grid_col),
            ("BOX", (0, 0), (-1, -1), 0.75, box_col),
            ("LINEBELOW", (0, 0), (-1, 0), 0.75, box_col),
        ]
        if len(rows) > 1:
            tstyle.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, zebra_bg]))
        for r1, c1, r2, c2 in sh["merges"]:
            tstyle.append(("SPAN", (c1, r1), (c2, r2)))
        tbl.setStyle(TableStyle(tstyle))
        story.append(tbl)

    doc = BaseDocTemplate(path, title=title, pageTemplates=templates)
    doc.build(story)


def convert(src, dst, orientation="auto"):
    sfmt = detect(src)
    if sfmt is None:
        raise ConversionError(T("err_src_fmt"))
    if os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(dst)):
        raise ConversionError(T("err_same"))

    try:
        sheets = _read_xlsx(src) if sfmt in ("xlsx", "xlsm") else _read_xls(src)
    except ConversionError:
        raise
    except PermissionError as e:
        raise ConversionError(T("err_perm")) from e
    except Exception as e:  # noqa: BLE001
        raise ConversionError(T("err_read", e=e)) from e

    if not sheets:
        raise ConversionError(T("err_excel_empty"))

    title = os.path.splitext(os.path.basename(src))[0]
    try:
        _write_pdf(sheets, dst, title, orientation=orientation)
    except ConversionError:
        raise
    except PermissionError as e:
        raise ConversionError(T("err_perm")) from e
    except Exception as e:  # noqa: BLE001
        raise ConversionError(T("err_write", e=e)) from e
