"""Антиалиасинговый (supersampled) рендер фигур и значков Material You на Pillow."""
from collections import OrderedDict
import math

from PIL import Image, ImageDraw, ImageTk

_CACHE = OrderedDict()
_MAX_CACHE = 320
_SS = 3  # 3x supersampling для идеально ровных краёв


def clear_cache():
    _CACHE.clear()


def _cached(key, builder):
    im = _CACHE.get(key)
    if im is not None:
        _CACHE.move_to_end(key)
        return im
    pil_im = builder()
    tk_im = ImageTk.PhotoImage(pil_im)
    _CACHE[key] = tk_im
    if len(_CACHE) > _MAX_CACHE:
        _CACHE.popitem(last=False)
    return tk_im


def _rgba(hex_col, alpha=255):
    hx = hex_col.lstrip("#")
    return (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), alpha)


def _new(w, h, ss=_SS):
    return Image.new("RGBA", (max(1, int(w * ss)), max(1, int(h * ss))), (0, 0, 0, 0))


def _finish(im, w, h):
    return im.resize((max(1, int(w)), max(1, int(h))), Image.Resampling.LANCZOS)


def round_rect_img(w, h, r, fill=None, outline=None, width=1, pad=1):
    """Гладкий скруглённый прямоугольник."""
    key = ("rrect", w, h, round(r, 1), fill, outline, round(width, 2), pad)

    def build():
        ss = _SS
        im = _new(w, h, ss)
        d = ImageDraw.Draw(im)
        p = pad * ss
        rad = min(r * ss, (w * ss - 2 * p) / 2, (h * ss - 2 * p) / 2)
        box = [p, p, w * ss - 1 - p, h * ss - 1 - p]
        if fill:
            d.rounded_rectangle(box, radius=rad, fill=_rgba(fill))
        if outline:
            d.rounded_rectangle(box, radius=rad, outline=_rgba(outline), width=max(1, round(width * ss)))
        return _finish(im, w, h)

    return _cached(key, build)


def circle_img(size, fill=None, outline=None, width=1, pad=1):
    """Гладкий круг."""
    key = ("circle", size, fill, outline, round(width, 2), pad)

    def build():
        ss = _SS
        im = _new(size, size, ss)
        d = ImageDraw.Draw(im)
        p = pad * ss
        box = [p, p, size * ss - 1 - p, size * ss - 1 - p]
        if fill:
            d.ellipse(box, fill=_rgba(fill))
        if outline:
            d.ellipse(box, outline=_rgba(outline), width=max(1, round(width * ss)))
        return _finish(im, size, size)

    return _cached(key, build)


def icon_img(size, icon, fill, fg, scale=1.0, badge=None, font_obj=None):
    """Гладкая круглая кнопка-значок (menu, gear, swap) или плюсик в круге."""
    key = ("icon", size, icon, fill, fg, round(scale, 2), badge)

    def build():
        ss = 4
        im = _new(size, size, ss)
        d = ImageDraw.Draw(im)
        cx = cy = size * ss / 2.0
        r = (size / 2.0 - 1.5) * ss * scale
        if fill:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=_rgba(fill))

        col = _rgba(fg)
        lw = max(2, round(2.0 * ss * (size / 48.0)))

        if icon == "menu":
            hw = 9.0 * ss * (size / 48.0)
            gap = 6.0 * ss * (size / 48.0)
            for dy in (-gap, 0.0, gap):
                d.rounded_rectangle([cx - hw, cy + dy - lw / 2, cx + hw, cy + dy + lw / 2],
                                    radius=lw / 2, fill=col)
        elif icon == "gear":
            k = size / 48.0
            r_out, r_in = 10.2 * ss * k, 7.6 * ss * k
            pts = []
            for i in range(8):
                for ang, rad in ((i * 45 - 17, r_in), (i * 45 - 10, r_out),
                                 (i * 45 + 10, r_out), (i * 45 + 17, r_in)):
                    t = math.radians(ang)
                    pts.append((cx + rad * math.cos(t), cy + rad * math.sin(t)))
            d.polygon(pts, fill=col)
            hr = 3.3 * ss * k
            hole_col = _rgba(fill) if fill else (0, 0, 0, 0)
            d.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=hole_col)
        elif icon == "swap":
            k = size / 48.0
            hw = 8.0 * ss * k
            dy = 4.4 * ss * k
            ah = 3.6 * ss * k
            aw = 4.5 * ss * k
            # Верхняя стрелка вправо
            y1 = cy - dy
            d.rounded_rectangle([cx - hw, y1 - lw / 2, cx + hw - aw * 0.6, y1 + lw / 2],
                                radius=lw / 2, fill=col)
            d.polygon([(cx + hw, y1), (cx + hw - aw, y1 - ah), (cx + hw - aw, y1 + ah)], fill=col)
            # Нижняя стрелка влево
            y2 = cy + dy
            d.rounded_rectangle([cx - hw + aw * 0.6, y2 - lw / 2, cx + hw, y2 + lw / 2],
                                radius=lw / 2, fill=col)
            d.polygon([(cx - hw, y2), (cx - hw + aw, y2 - ah), (cx - hw + aw, y2 + ah)], fill=col)
        elif icon == "plus":
            arm = r * 0.38
            plw = max(2, round(r * 0.10))
            d.rounded_rectangle([cx - arm, cy - plw / 2, cx + arm, cy + plw / 2],
                                radius=plw / 2, fill=col)
            d.rounded_rectangle([cx - plw / 2, cy - arm, cx + plw / 2, cy + arm],
                                radius=plw / 2, fill=col)
        return _finish(im, size, size)

    return _cached(key, build)


def check_img(size, fg, stroke=2.0):
    """Гладкая галочка для чипов и кнопок."""
    key = ("chk", size, fg, round(stroke, 2))

    def build():
        ss = 4
        im = _new(size, size, ss)
        d = ImageDraw.Draw(im)
        col = _rgba(fg)
        lw = max(2, round(stroke * ss))
        s = size * ss
        pts = [(s * 0.18, s * 0.54), (s * 0.42, s * 0.77), (s * 0.84, s * 0.25)]
        d.line(pts, fill=col, width=lw, joint="curve")
        r = lw / 2.0
        for px, py in pts:
            d.ellipse([px - r, py - r, px + r, py + r], fill=col)
        return _finish(im, size, size)

    return _cached(key, build)


def swatch_img(size, pcol, ccol, selected, custom, has_custom,
               ring_col, on_prim, surf_col, out_col, text_col, bg_outline, ring_t=1.0):
    """Гладкий двухтональный кружок-свотч Material You."""
    rt = round(ring_t, 2)
    key = ("sw", size, pcol, ccol, selected, custom, has_custom,
           ring_col, on_prim, surf_col, out_col, text_col, bg_outline, rt)

    def build():
        ss = 4
        im = _new(size, size, ss)
        d = ImageDraw.Draw(im)
        cx = cy = size * ss / 2.0

        if selected and rt > 0.05:
            rr = (size / 2.0 - 2.0) * ss
            rw = max(2, round(2.2 * ss * (size / 42.0)))
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                      outline=_rgba(ring_col, round(255 * min(1.0, rt))), width=rw)

        r = (size / 2.0 - 5.5) * ss
        if custom and not has_custom:
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=_rgba(surf_col), outline=_rgba(out_col),
                      width=max(1, round(1.3 * ss)))
            arm = 5.5 * ss * (size / 42.0)
            lw = max(2, round(2.0 * ss * (size / 42.0)))
            col = _rgba(ring_col)
            d.rounded_rectangle([cx - arm, cy - lw / 2, cx + arm, cy + lw / 2],
                                radius=lw / 2, fill=col)
            d.rounded_rectangle([cx - lw / 2, cy - arm, cx + lw / 2, cy + arm],
                                radius=lw / 2, fill=col)
            return _finish(im, size, size)

        box = [cx - r, cy - r, cx + r, cy + r]
        # Диагональный двухтональный круг (Pillow: 0° = 3 часа, по часовой)
        d.pieslice(box, start=135, end=315, fill=_rgba(pcol))
        d.pieslice(box, start=315, end=135, fill=_rgba(ccol))
        d.ellipse(box, outline=_rgba(bg_outline), width=max(1, round(1.0 * ss)))

        if selected:
            rb = 7.6 * ss * (size / 42.0) * max(0.3, min(1.0, rt))
            d.ellipse([cx - rb, cy - rb, cx + rb, cy + rb], fill=_rgba(ring_col))
            if rt > 0.45:
                k = size / 42.0 * ss
                lw = max(2, round(1.9 * k))
                pts = [(cx - 3.3 * k, cy + 0.4 * k),
                       (cx - 0.8 * k, cy + 2.8 * k),
                       (cx + 3.6 * k, cy - 2.5 * k)]
                d.line(pts, fill=_rgba(on_prim), width=lw, joint="curve")
                cr = lw / 2.0
                for px, py in pts:
                    d.ellipse([px - cr, py - cr, px + cr, py + cr], fill=_rgba(on_prim))
        elif custom:
            rb = 6.5 * ss * (size / 42.0)
            d.ellipse([cx - rb, cy - rb, cx + rb, cy + rb], fill=_rgba(surf_col))
            arm = 3.2 * ss * (size / 42.0)
            lw = max(1, round(1.6 * ss * (size / 42.0)))
            col = _rgba(text_col)
            d.rounded_rectangle([cx - arm, cy - lw / 2, cx + arm, cy + lw / 2],
                                radius=lw / 2, fill=col)
            d.rounded_rectangle([cx - lw / 2, cy - arm, cx + lw / 2, cy + arm],
                                radius=lw / 2, fill=col)

        return _finish(im, size, size)

    return _cached(key, build)
