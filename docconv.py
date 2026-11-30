"""Ядро конвертера документов: файл -> список блоков -> файл.

Общий промежуточный формат (блоки):
    ("h", уровень, текст)         заголовок
    ("p", текст)                  абзац
    ("li", текст, нумерованный)   пункт списка

Поддерживаются TXT, MD, HTML, DOCX, PDF (PDF - только если есть текстовый слой).
Сохраняются заголовки, абзацы и списки; картинки и сложное оформление - нет.
"""
import os
import re
from html import escape as html_escape
from html.parser import HTMLParser
from xml.sax.saxutils import escape as xml_escape

from i18n import T

FORMATS = ["txt", "md", "html", "docx", "pdf"]
_ALIASES = {"markdown": "md", "htm": "html", "text": "txt"}


class ConversionError(Exception):
    """Ошибка с понятным пользователю текстом."""


def detect(path):
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    ext = _ALIASES.get(ext, ext)
    return ext if ext in FORMATS else None


# --------------------------------------------------------------------------
# Чтение
# --------------------------------------------------------------------------

def _read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", errors="replace")


def read_txt(path):
    text = _read_text(path).replace("\r\n", "\n").replace("\r", "\n")
    blocks = []
    for part in re.split(r"\n\s*\n", text):
        if part.strip():
            blocks.append(("p", "\n".join(l.strip() for l in part.strip().split("\n"))))
    return blocks


def _strip_inline(t):
    t = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"(\*\*|__)(.+?)\1", r"\2", t)
    t = re.sub(r"(?<!\w)([*_])(.+?)\1(?!\w)", r"\2", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    return t


def read_md(path):
    blocks, buf = [], []

    def flush():
        if buf:
            blocks.append(("p", _strip_inline(" ".join(buf))))
            buf.clear()

    for raw in _read_text(path).splitlines():
        s = raw.strip()
        if not s:
            flush()
            continue
        if s.startswith("```") or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            flush()
            continue
        m = re.match(r"(#{1,6})\s+(.*?)\s*#*$", s)
        if m:
            flush()
            blocks.append(("h", len(m.group(1)), _strip_inline(m.group(2))))
            continue
        m = re.match(r"[-*+]\s+(.*)", s)
        if m:
            flush()
            blocks.append(("li", _strip_inline(m.group(1)), False))
            continue
        m = re.match(r"\d+[.)]\s+(.*)", s)
        if m:
            flush()
            blocks.append(("li", _strip_inline(m.group(1)), True))
            continue
        buf.append(s)
    flush()
    return blocks


class _HtmlReader(HTMLParser):
    SKIP = ("script", "style", "head", "title")
    PARA = ("p", "div", "blockquote", "pre", "tr", "section", "article")
    END = PARA + ("li",)

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks, self.buf, self.kind = [], [], None
        self.skip, self.lists = 0, []

    def _start(self, kind):
        self._end()
        self.kind = kind

    def _end(self):
        text = "".join(self.buf)
        self.buf = []
        kind, self.kind = self.kind, None
        if not kind:
            return
        text = re.sub(r"[ \t\r\n\f\v]+", " ", text).replace("\x00", "\n")
        text = re.sub(r" *\n *", "\n", text).strip()
        if not text:
            return
        if kind[0] == "h":
            self.blocks.append(("h", kind[1], text))
        elif kind[0] == "li":
            self.blocks.append(("li", text, kind[1]))
        else:
            self.blocks.append(("p", text))

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in ("ul", "ol"):
            self._end()
            self.lists.append(tag == "ol")
        elif re.fullmatch(r"h[1-6]", tag):
            self._start(("h", int(tag[1])))
        elif tag == "li":
            self._start(("li", self.lists[-1] if self.lists else False))
        elif tag in self.PARA:
            if self.kind is None or self.kind[0] == "p":
                self._start(("p",))
        elif tag == "br" and self.kind:
            self.buf.append("\x00")
        elif tag in ("td", "th") and self.kind:
            self.buf.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in ("ul", "ol"):
            self._end()
            if self.lists:
                self.lists.pop()
        elif re.fullmatch(r"h[1-6]", tag) or tag in self.END:
            self._end()

    def handle_data(self, data):
        if self.skip:
            return
        if self.kind is None:
            if not data.strip():
                return
            self.kind = ("p",)
        self.buf.append(data)


def read_html(path):
    parser = _HtmlReader()
    parser.feed(_read_text(path))
    parser.close()
    parser._end()
    return parser.blocks


def read_docx(path):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    blocks = []
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            p = Paragraph(child, doc)
            text = p.text.strip()
            if not text:
                continue
            try:
                name = p.style.name or ""
            except Exception:
                name = ""
            m = re.match(r"(?:Heading|Заголовок)\s*(\d)", name)
            if name == "Title":
                blocks.append(("h", 1, text))
            elif m:
                blocks.append(("h", max(1, min(int(m.group(1)), 6)), text))
            elif "List Number" in name or "Нумерован" in name:
                blocks.append(("li", text, True))
            elif "List" in name or "Список" in name:
                blocks.append(("li", text, False))
            else:
                mo = re.match(r"^(\d{1,3})[.)]\s+(.*)$", text, re.S)
                mb = re.match(r"^[•▪●◦-]\s+(.*)$", text, re.S)
                if mo:
                    blocks.append(("li", mo.group(2), True))
                elif mb:
                    blocks.append(("li", mb.group(1), False))
                else:
                    blocks.append(("p", text))
        elif child.tag.endswith("}tbl"):
            for row in Table(child, doc).rows:
                cells = []
                for c in row.cells:
                    t = c.text.strip().replace("\n", " ")
                    if t and (not cells or cells[-1] != t):
                        cells.append(t)
                if cells:
                    blocks.append(("p", " | ".join(cells)))
    return blocks


def _join_lines(lines):
    res = ""
    for l in lines:
        if res.endswith("-") and l[:1].islower():
            res = res[:-1] + l
        elif res:
            res += " " + l
        else:
            res = l
    return res


def read_pdf(path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception:
            pass
        if reader.is_encrypted:
            raise ConversionError(T("err_pdf_pass"))
    blocks = []
    for page in reader.pages:
        lines = [l.strip() for l in (page.extract_text() or "").splitlines()]
        longest = max((len(l) for l in lines), default=0)
        cur = []

        def flush():
            if cur:
                blocks.append(("p", _join_lines(cur)))
                cur.clear()

        for l in lines:
            if not l:
                flush()
                continue
            mb = re.match(r"^[•▪●◦]\s*(.*)$", l)
            mo = re.match(r"^(\d{1,3})[.)]\s+(.*)$", l)
            if mb and mb.group(1):
                flush()
                blocks.append(("li", mb.group(1), False))
                continue
            if mo:
                flush()
                blocks.append(("li", mo.group(2), True))
                continue
            short = len(l) < 0.6 * longest
            if short and cur and cur[-1][-1] in ".!?…»”\"":
                flush()  # короткая строка после законченного предложения - отдельный блок
            cur.append(l)
            # строка заметно короче остальных - вероятно, конец абзаца или заголовок
            if len(l) < 0.6 * longest or (len(l) < 0.85 * longest and l[-1] in '.!?…»”"'):
                flush()
        flush()
    if not blocks:
        raise ConversionError(T("err_pdf_scan"))
    return blocks


# --------------------------------------------------------------------------
# Запись
# --------------------------------------------------------------------------

def _group(blocks):
    """Склеивает подряд идущие пункты списка в один список."""
    out = []
    for b in blocks:
        if b[0] == "li":
            if out and out[-1][0] == "list" and out[-1][1] == b[2]:
                out[-1][2].append(b[1])
            else:
                out.append(("list", b[2], [b[1]]))
        else:
            out.append(b)
    return out


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def write_txt(blocks, path, title):
    parts = []
    for b in _group(blocks):
        if b[0] == "h":
            parts.append(b[2])
        elif b[0] == "p":
            parts.append(b[1])
        else:
            parts.append("\n".join(
                (f"{i}. " if b[1] else "• ") + t.replace("\n", " ")
                for i, t in enumerate(b[2], 1)))
    _write(path, "\n\n".join(parts) + "\n")


def _md_escape(line):
    line = re.sub(r"^([#>+\-*])", r"\\\1", line)
    return re.sub(r"^(\d+)([.)])", r"\1\\\2", line)


def write_md(blocks, path, title):
    parts = []
    for b in _group(blocks):
        if b[0] == "h":
            parts.append("#" * min(b[1], 6) + " " + b[2].replace("\n", " "))
        elif b[0] == "p":
            parts.append("  \n".join(_md_escape(l) for l in b[1].split("\n")))
        else:
            parts.append("\n".join(
                (f"{i}. " if b[1] else "- ") + t.replace("\n", " ")
                for i, t in enumerate(b[2], 1)))
    _write(path, "\n\n".join(parts) + "\n")


_HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  body { font-family: "Segoe UI", system-ui, sans-serif; max-width: 46rem;
         margin: 3rem auto; padding: 0 1.25rem; line-height: 1.65;
         color: #1d1b20; background: #fef7ff; }
  h1, h2, h3, h4, h5, h6 { line-height: 1.25; margin: 1.8em 0 .6em; color: #21005d; }
  p { margin: 0 0 1em; }
</style>
</head>
<body>
__BODY__
</body>
</html>
"""


def _esc(t):
    return html_escape(t).replace("\n", "<br>\n")


def write_html(blocks, path, title):
    body = []
    for b in _group(blocks):
        if b[0] == "h":
            n = min(b[1], 6)
            body.append(f"<h{n}>{_esc(b[2])}</h{n}>")
        elif b[0] == "p":
            body.append(f"<p>{_esc(b[1])}</p>")
        else:
            tag = "ol" if b[1] else "ul"
            items = "\n".join(f"  <li>{_esc(t)}</li>" for t in b[2])
            body.append(f"<{tag}>\n{items}\n</{tag}>")
    _write(path, _HTML.replace("__TITLE__", html_escape(title))
                      .replace("__BODY__", "\n".join(body)))


def write_docx(blocks, path, title):
    from docx import Document
    from docx.shared import Cm

    doc = Document()
    doc.core_properties.title = title
    for b in _group(blocks):
        if b[0] == "h":
            doc.add_heading(b[2], level=min(b[1], 6))
        elif b[0] == "p":
            doc.add_paragraph(b[1])
        else:
            for i, t in enumerate(b[2], 1):
                if b[1]:
                    p = doc.add_paragraph(f"{i}. {t}")
                    p.paragraph_format.left_indent = Cm(1.27)
                    p.paragraph_format.first_line_indent = Cm(-0.63)
                else:
                    doc.add_paragraph(t, style="List Bullet")
    doc.save(path)


def _font_candidates():
    win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
    return [
        (os.path.join(win, "segoeui.ttf"), os.path.join(win, "segoeuib.ttf")),
        (os.path.join(win, "arial.ttf"), os.path.join(win, "arialbd.ttf")),
        (os.path.join(win, "calibri.ttf"), os.path.join(win, "calibrib.ttf")),
        ("/System/Library/Fonts/Supplemental/Arial.ttf",
         "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
    ]


def _register_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for regular, bold in _font_candidates():
        if not os.path.isfile(regular):
            continue
        try:
            pdfmetrics.registerFont(TTFont("DocBody", regular))
            pdfmetrics.registerFont(
                TTFont("DocBody-Bold", bold if os.path.isfile(bold) else regular))
            pdfmetrics.registerFontFamily(
                "DocBody", normal="DocBody", bold="DocBody-Bold",
                italic="DocBody", boldItalic="DocBody-Bold")
            return "DocBody", "DocBody-Bold"
        except Exception:
            continue
    return "Helvetica", "Helvetica-Bold"


def write_pdf(blocks, path, title):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    font, bold = _register_fonts()
    if font == "Helvetica" and any(
            ord(c) > 255 for b in blocks for x in b if isinstance(x, str) for c in x):
        raise ConversionError(T("err_font"))

    ink = colors.HexColor("#1D1B20")
    body = ParagraphStyle("body", fontName=font, fontSize=11, leading=16,
                          spaceAfter=7, textColor=ink)
    item = ParagraphStyle("item", parent=body, leftIndent=20, bulletIndent=4,
                          spaceAfter=3, bulletFontName=font)
    sizes = {1: 22, 2: 17, 3: 14}
    heads = {}

    def head_style(level):
        level = min(level, 4)
        if level not in heads:
            size = sizes.get(level, 12)
            heads[level] = ParagraphStyle(
                f"h{level}", fontName=bold, fontSize=size, leading=size * 1.25,
                spaceBefore=8, spaceAfter=8, keepWithNext=1, textColor=ink)
        return heads[level]

    def para(text):
        return xml_escape(text).replace("\n", "<br/>")

    story = []
    for b in _group(blocks):
        if b[0] == "h":
            story.append(Paragraph(para(b[2]), head_style(b[1])))
        elif b[0] == "p":
            story.append(Paragraph(para(b[1]), body))
        else:
            for i, t in enumerate(b[2], 1):
                story.append(Paragraph(para(t), item, bulletText=f"{i}." if b[1] else "•"))
            story.append(Spacer(1, 5))

    SimpleDocTemplate(path, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm,
                      topMargin=20 * mm, bottomMargin=20 * mm, title=title).build(story)


# --------------------------------------------------------------------------
# Главная функция
# --------------------------------------------------------------------------

READERS = {"txt": read_txt, "md": read_md, "html": read_html,
           "docx": read_docx, "pdf": read_pdf}
WRITERS = {"txt": write_txt, "md": write_md, "html": write_html,
           "docx": write_docx, "pdf": write_pdf}

_BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _sanitize(blocks):
    out = []
    for b in blocks:
        b = tuple(_BAD.sub("", x) if isinstance(x, str) else x for x in b)
        text = b[2] if b[0] == "h" else b[1]
        if text.strip():
            out.append(b)
    return out


def convert(src, dst, target=None):
    sfmt = detect(src)
    tfmt = target or detect(dst)
    if sfmt is None:
        raise ConversionError(T("err_src_fmt"))
    if tfmt not in FORMATS:
        raise ConversionError(T("err_dst_fmt"))
    if os.path.normcase(os.path.realpath(src)) == os.path.normcase(os.path.realpath(dst)):
        raise ConversionError(T("err_same"))

    try:
        blocks = READERS[sfmt](src)
    except ConversionError:
        raise
    except Exception as e:
        raise ConversionError(T("err_read", e=e)) from e

    blocks = _sanitize(blocks)
    if not blocks:
        raise ConversionError(T("err_empty"))

    title = os.path.splitext(os.path.basename(src))[0]
    try:
        WRITERS[tfmt](blocks, dst, title)
    except ConversionError:
        raise
    except PermissionError:
        raise ConversionError(T("err_perm"))
    except Exception as e:
        raise ConversionError(T("err_write", e=e)) from e
