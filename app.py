"""Конвертер: документы, фотографии, валюта. Окно в духе Material You (Material 3)."""
import math
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import colorchooser, filedialog

import currency
import docconv
import excelconv
import gfx
import i18n
import imgconv
import store
import theme
from i18n import T

C = theme.build_palette("light")  # меняется на месте при смене темы или цвета оформления

SCALE = 1.0
W_CONTENT = 392  # ширина содержимого в логических пикселях


def S(v):
    """Логические пиксели -> физические (учёт масштаба Windows)."""
    return int(round(v * SCALE))


_FONT_FAMILY = "Helvetica Neue" if sys.platform == "darwin" else "Segoe UI"


def font(size, bold=False, underline=False):
    f = (_FONT_FAMILY, size, "bold" if bold else "normal")
    return f + ("underline",) if underline else f


def mix(a, b, t):
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


def round_rect(cv, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


def human_size(n):
    units = [T("unit_b"), T("unit_kb"), T("unit_mb"), T("unit_gb")]
    for i, unit in enumerate(units):
        if n < 1024 or i == len(units) - 1:
            return f"{n:.0f} {unit}" if i == 0 else f"{n:.1f} {unit}"
        n /= 1024


# --------------------------------------------------------------------------
# Виджеты
# --------------------------------------------------------------------------

class _Base(tk.Canvas):
    """Кликабельный холст с плавным наведением и нажатием Material You."""

    def __init__(self, master, command, width, height, bg=None):
        self._W, self._H = S(width), S(height)
        self._bgc = bg or C["bg"]
        super().__init__(master, width=self._W, height=self._H, bg=self._bgc,
                         highlightthickness=0, bd=0, cursor="hand2")
        self._cb = command
        self._on, self._hov = True, False
        self._ht, self._pt = 0.0, 0.0  # плавные коэффициенты наведения и нажатия
        self._ht_target, self._pt_target = 0.0, 0.0
        self._anim_id = None
        self._imgs = []
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: (self._set_hover(False), self._set_press(False)))
        self.bind("<ButtonPress-1>", lambda e: self._set_press(True))
        self.bind("<ButtonRelease-1>", self._release)

    def _put(self, x, y, img, anchor="nw", tags=()):
        self._imgs.append(img)
        return self.create_image(x, y, image=img, anchor=anchor, tags=tags)

    def _clear_imgs(self):
        self._imgs.clear()

    def _anim_step(self):
        self._anim_id = None
        changed = False
        for attr, targ, spd in (("_ht", "_ht_target", 0.22), ("_pt", "_pt_target", 0.34)):
            cur, dst = getattr(self, attr), getattr(self, targ)
            if abs(dst - cur) < 0.03:
                if cur != dst:
                    setattr(self, attr, dst)
                    changed = True
            else:
                setattr(self, attr, cur + (dst - cur) * spd)
                changed = True
        if changed:
            try:
                self._draw()
            except tk.TclError:
                return
        if abs(self._ht - self._ht_target) >= 0.03 or abs(self._pt - self._pt_target) >= 0.03:
            self._anim_id = self.after(16, self._anim_step)

    def _ensure_anim(self):
        if self._anim_id is None:
            self._anim_id = self.after(0, self._anim_step)

    def _set_hover(self, v):
        self._hov = v
        self._ht_target = 1.0 if (v and self._on) else 0.0
        self._ensure_anim()

    def _set_press(self, v):
        self._pt_target = 1.0 if (v and self._on) else 0.0
        self._ensure_anim()

    def _release(self, e):
        self._set_press(False)
        if self._on and 0 <= e.x <= self._W and 0 <= e.y <= self._H:
            self._cb()

    def set_enabled(self, on):
        self._on = on
        if not on:
            self._hov = False
            self._ht = self._ht_target = 0.0
            self._pt = self._pt_target = 0.0
        self.configure(cursor="hand2" if on else "arrow")
        self._draw()


class Button(_Base):
    def __init__(self, master, text, command, kind="filled", width=W_CONTENT, height=56):
        self._txt, self._kind = text, kind
        super().__init__(master, command, width, height)
        self._draw()

    def set_text(self, text):
        self._txt = text
        self._draw()

    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        if not self._on:
            fill, fg = (C["dis_bg"] if self._kind != "text" else None), C["dis_fg"]
        else:
            fill, fg = {"filled": (C["primary"], C["on_primary"]),
                        "tonal": (C["container"], C["on_container"]),
                        "text": (None, C["primary"])}[self._kind]
            t = round(0.10 * self._ht + 0.08 * self._pt, 2)
            if t > 0:
                fill = mix(fill or self._bgc, fg, t)
        if fill:
            self._put(0, 0, gfx.round_rect_img(self._W, self._H, self._H / 2, fill=fill))
        self.create_text(self._W // 2, self._H // 2, text=self._txt, fill=fg, font=font(11, True))


def _smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class ConvertButton(_Base):
    """«Конвертировать». Во время работы превращается в бегущую волну прогресса;
    после успеха волна выпрямляется, заливает кнопку, и появляется «✓ Готово»."""

    SEQ = (("flatten", 0.30), ("morph", 0.35), ("reveal", 0.45),
           ("hold", 1.60), ("fadeout", 0.20), ("fadein", 0.20))

    def __init__(self, master, label, command, width=W_CONTENT, height=56):
        self._txt = label
        self._st, self._seq, self._dur = "idle", [], 1.0
        self._wt, self._fr, self._nd, self._nt = 0.0, 0.0, 0, 1
        self._tlast = self._ts = self._tprev = 0.0
        self._running = False
        super().__init__(master, command, width, height)
        self._draw()

    # --- управление ---
    def set_text(self, text):
        self._txt = text
        self._draw()

    def _release(self, e):
        if self._st == "idle":
            super()._release(e)

    def begin(self, total, done=0):
        self._nt, self._nd = max(1, total), done
        self._fr = done / self._nt
        self._tlast = time.perf_counter()
        self._st = "busy"
        if not self._running:
            self._running = True
            self._tprev = self._tlast
            self.after(0, self._tick)

    def sync(self, busy, total, done):
        """Вызывается при перерисовке окна: возобновляет волну, если работа идёт."""
        if busy and self._st == "idle":
            self.begin(total, done)

    def progress(self, done, total):
        self._nd, self._nt = done, max(1, total)
        self._tlast = time.perf_counter()

    def finish(self, ok):
        if self._st != "busy":
            return
        if ok:
            self._st = "filling"
        else:
            self._st = "idle"
            self._draw()

    # --- анимация ---
    def _next_phase(self, now):
        if self._seq:
            self._st, self._dur = self._seq.pop(0)
            self._ts = now
        else:
            self._st = "idle"

    def _p(self):
        return max(0.0, min(1.0, (time.perf_counter() - self._ts) / self._dur))

    def _tick(self):
        if self._st == "idle":
            self._running = False
            return
        now = time.perf_counter()
        dt = min(now - self._tprev, 0.1)
        self._tprev = now
        self._wt += dt
        st = self._st
        if st in ("busy", "filling"):
            if st == "filling":
                target, rate = 1.0, 16
            else:  # между отчётами о файлах полоса плавно «ползёт» вперёд
                creep = 0.9 * (1 - math.exp(-(now - self._tlast) / 0.7))
                target, rate = (self._nd + creep) / self._nt, 8
            self._fr += (target - self._fr) * (1 - math.exp(-dt * rate))
            if st == "filling" and self._fr > 0.996:
                self._fr = 1.0
                self._seq = list(self.SEQ)
                self._next_phase(now)
        elif now - self._ts >= self._dur:
            self._next_phase(now)
        try:
            self._draw()
        except tk.TclError:
            self._running = False
            return
        if self._st == "idle":
            self._running = False
        else:
            self.after(16, self._tick)

    # --- отрисовка ---
    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        st, W, H = self._st, self._W, self._H
        if st == "idle":
            self._draw_idle()
            return
        x0, x1, yw, lw = S(12), W - S(12), S(38), max(3, S(4))
        if st in ("busy", "filling"):
            self._wave(x0, x1, yw, lw, S(5), self._fr, 1.0)
        elif st == "flatten":
            p = self._p()
            self._wave(x0, x1, yw, lw, S(5) * (1 - _smooth(p)), 1.0, 1 - _smooth(p * 1.6))
        elif st == "morph":
            e = _smooth(self._p())
            h = max(lw, round(lw + (H - 2 - lw) * e))
            cy = yw + (H / 2 - yw) * e
            mx0 = round(x0 + (1 - x0) * e)
            mx1 = round(x1 + (W - 1 - x1) * e)
            mw = max(2, mx1 - mx0)
            self._put(mx0, round(cy - h / 2), gfx.round_rect_img(mw, h, h / 2, fill=C["primary"], pad=0))
        else:
            self._put(0, 0, gfx.round_rect_img(W, H, H / 2, fill=C["primary"]))
            p = self._p()
            if st == "fadein":
                self.create_text(W // 2, H // 2, text=self._txt, font=font(11, True),
                                 fill=mix(C["primary"], C["on_primary"], _smooth(p)))
                return
            if st == "reveal":
                a, check, rise = _smooth(p * 1.5), _smooth(p / 0.7), (1 - _smooth(p)) * S(6)
            elif st == "hold":
                a, check, rise = 1.0, 1.0, 0
            else:  # fadeout
                a, check, rise = 1 - _smooth(p), 1.0, 0
            self._done_mark(a, check, rise)

    def _draw_idle(self):
        W, H = self._W, self._H
        if not self._on:
            fill, fg = C["dis_bg"], C["dis_fg"]
        else:
            fill, fg = C["primary"], C["on_primary"]
            t = round(0.10 * self._ht + 0.08 * self._pt, 2)
            if t > 0:
                fill = mix(fill, fg, t)
        self._put(0, 0, gfx.round_rect_img(W, H, H / 2, fill=fill))
        self.create_text(W // 2, H // 2, text=self._txt, fill=fg, font=font(11, True))

    def _wave(self, x0, x1, y, lw, amp, frac, label_alpha):
        if label_alpha > 0.02:
            text = T("converting")
            if self._nt > 1:
                text += f"  {min(self._nd, self._nt)} / {self._nt}"
            self.create_text(self._W // 2, S(15), text=text, font=font(10, True),
                             fill=mix(C["bg"], C["text_var"], label_alpha))
        self.create_line(x0, y, x1, y, fill=C["container"], width=lw, capstyle="round")
        xe = x0 + (x1 - x0) * frac
        if xe - x0 > 1:
            k, ph = 2 * math.pi / S(34), self._wt * 2 * math.pi * 1.8
            pts, x = [], x0
            while x < xe:
                pts += [x, y + amp * math.sin(k * x - ph)]
                x += S(3)
            pts += [xe, y + amp * math.sin(k * xe - ph)]
            self.create_line(*pts, fill=C["primary"], width=lw, capstyle="round",
                             joinstyle="round", smooth=True)
        r = S(2.5)
        self.create_oval(x1 - r, y - r, x1 + r, y + r, fill=C["primary"], outline="")

    def _done_mark(self, alpha, check, rise):
        W, H = self._W, self._H
        text = T("done")
        total = S(24) + S(10) + len(text) * S(9)
        left, cy = (W - total) / 2, H / 2 + rise
        col = mix(C["primary"], C["on_primary"], alpha)
        r = S(12)
        self._put(left, cy - r, gfx.circle_img(2 * r, fill=col, pad=0))
        if check >= 0.99:
            self._put(left + r, cy, gfx.check_img(S(15), C["primary"], stroke=2.2), anchor="center")
        else:
            pts = [(-6.5, 0.8), (-2, 5), (6.5, -4.5)]
            segs = [math.dist(pts[0], pts[1]), math.dist(pts[1], pts[2])]
            want, path = check * sum(segs), [pts[0]]
            for i in (0, 1):
                a, b = pts[i], pts[i + 1]
                if want >= segs[i]:
                    path.append(b)
                    want -= segs[i]
                else:
                    f = want / segs[i]
                    path.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
                    break
            if len(path) > 1:
                flat = []
                for px, py in path:
                    flat += [left + r + px * SCALE, cy + py * SCALE]
                self.create_line(*flat, fill=C["primary"], width=max(2, S(2.4)),
                                 capstyle="round", joinstyle="round")
        self.create_text(left + 2 * r + S(10), cy, text=text, anchor="w", fill=col, font=font(13, True))


class IconButton(_Base):
    """Круглая кнопка-значок: menu (три полоски), gear (настройки), swap (обмен)."""

    def __init__(self, master, icon, command, size=48):
        self._icon = icon
        super().__init__(master, command, size, size)
        self._draw()

    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        t = round(0.10 * self._ht + 0.08 * self._pt, 2)
        if self._icon == "swap":
            fill = mix(C["container"], C["on_container"], t) if t > 0 else C["container"]
            fg = C["on_container"]
        else:
            fill = mix(C["bg"], C["text"], t) if t > 0 else C["bg"]
            fg = C["text"]
        scale = 1.0 - 0.06 * self._pt
        self._put(0, 0, gfx.icon_img(self._W, self._icon, fill, fg, scale=scale))


class Chip(_Base):
    def __init__(self, master, label, command, width=72, height=36):
        self._lbl, self.selected = label, False
        self._sel_t = 0.0
        self._sel_target = 0.0
        self._sel_anim = None
        super().__init__(master, command, width, height)
        self._draw()

    def set_selected(self, v, animate=True):
        if self.selected == v and not animate:
            return
        self.selected = v
        self._sel_target = 1.0 if v else 0.0
        if not animate:
            self._sel_t = self._sel_target
            self._draw()
            return
        if self._sel_anim is None:
            self._sel_anim = self.after(0, self._sel_step)

    def _sel_step(self):
        self._sel_anim = None
        diff = self._sel_target - self._sel_t
        if abs(diff) < 0.04:
            self._sel_t = self._sel_target
            try:
                self._draw()
            except tk.TclError:
                pass
            return
        self._sel_t += diff * 0.28
        try:
            self._draw()
        except tk.TclError:
            return
        self._sel_anim = self.after(16, self._sel_step)

    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        label = self._lbl
        if not self._on:
            fill, line, fg = C["bg"], C["dis_bg"], C["dis_fg"]
            self._put(0, 0, gfx.round_rect_img(self._W, self._H, S(8), fill=fill, outline=line, width=1.1))
            self.create_text(self._W // 2, self._H // 2, text=label, fill=fg, font=font(10, True))
            return

        st = round(_smooth(self._sel_t), 2)
        ht = round(0.08 * self._ht + 0.06 * self._pt, 2)
        base_fill = mix(C["bg"], C["chip_sel"], st)
        fg = mix(C["text_var"], C["on_chip_sel"], st)
        if ht > 0:
            base_fill = mix(base_fill, fg, ht)
        line = mix(C["outline"], base_fill, st)
        self._put(0, 0, gfx.round_rect_img(self._W, self._H, S(8), fill=base_fill, outline=line, width=1.1))

        if st > 0.25:
            chk_s = S(13)
            gap = S(4)
            # Оцениваем ширину текста, чтобы галочка + текст были ровно по центру
            tw = self.tk.call("font", "measure", font(10, True), label)
            total_w = chk_s + gap + tw
            x_left = (self._W - total_w) / 2.0
            chk_col = mix(base_fill, fg, min(1.0, (st - 0.25) / 0.75))
            self._put(x_left + chk_s / 2, self._H / 2, gfx.check_img(chk_s, chk_col, stroke=1.9), anchor="center")
            self.create_text(x_left + chk_s + gap, self._H // 2, text=label, anchor="w",
                             fill=fg, font=font(10, True))
        else:
            self.create_text(self._W // 2, self._H // 2, text=label, fill=fg, font=font(10, True))


class ColorSwatch(_Base):
    """Круглая двухтональная кнопка выбора акцента в стиле Material You."""

    def __init__(self, master, primary_col, container_col, command,
                 selected=False, custom=False, has_custom=False, size=42, animate=False):
        self._pcol, self._ccol = primary_col, container_col
        self._sel, self._custom, self._has_custom = selected, custom, has_custom
        self._ring_t = 0.2 if (selected and animate) else (1.0 if selected else 0.0)
        self._ring_id = None
        super().__init__(master, command, size, size)
        self._draw()
        if selected and animate:
            self._ring_id = self.after(16, self._ring_step)

    def _ring_step(self):
        self._ring_id = None
        self._ring_t = min(1.0, self._ring_t + 0.14)
        try:
            self._draw()
        except tk.TclError:
            return
        if self._ring_t < 1.0:
            self._ring_id = self.after(16, self._ring_step)

    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        ht = round(0.10 * self._ht + 0.08 * self._pt, 2)
        pcol = mix(self._pcol, C["text"], ht) if ht > 0 else self._pcol
        ccol = mix(self._ccol, C["text"], ht * 0.8) if ht > 0 else self._ccol
        surf = mix(C["surface"], C["primary"], 0.12 * self._ht) if (self._custom and not self._has_custom) else C["surface"]
        self._put(0, 0, gfx.swatch_img(
            self._W, pcol, ccol, self._sel, self._custom, self._has_custom,
            C["primary"], C["on_primary"], surf, C["outline"],
            C["text"], mix(C["bg"], C["outline"], 0.25), ring_t=self._ring_t,
        ))


class Card(_Base):
    """Карточка выбора файла."""

    def __init__(self, master, command, hint, width=W_CONTENT, height=104):
        self._title, self._sub, self._badge = T("pick_file"), hint, None
        self._pop_t = 1.0
        self._pop_id = None
        super().__init__(master, command, width, height)
        self._draw()

    def set(self, title, sub, badge, animate=True):
        changed = (title, sub, badge) != (self._title, self._sub, self._badge)
        self._title, self._sub, self._badge = title, sub, badge
        if animate and changed and badge:
            self._pop_t = 0.0
            if self._pop_id is None:
                self._pop_id = self.after(0, self._pop_step)
        self._draw()

    def _pop_step(self):
        self._pop_id = None
        self._pop_t = min(1.0, self._pop_t + 0.12)
        try:
            self._draw()
        except tk.TclError:
            return
        if self._pop_t < 1.0:
            self._pop_id = self.after(16, self._pop_step)

    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        ht = round(0.06 * self._ht + 0.05 * self._pt, 2)
        fill = mix(C["surface"], C["primary"], ht) if ht > 0 else C["surface"]
        self._put(0, 0, gfx.round_rect_img(self._W, self._H, S(28), fill=fill))

        cx, cy = S(48), self._H // 2
        d = S(52)
        # Мягкий пружинный импульс при выборе файла
        if self._pop_t < 1.0:
            scale = 0.88 + 0.16 * math.sin(self._pop_t * math.pi) + 0.12 * self._pop_t
        else:
            scale = 1.0 - 0.04 * self._pt

        if self._badge:
            cd = max(S(36), round(d * scale))
            self._put(cx, cy, gfx.circle_img(cd, fill=C["container"], pad=0), anchor="center")
            self.create_text(cx, cy, text=self._badge, fill=C["on_container"], font=font(10, True))
        else:
            self._put(cx, cy, gfx.icon_img(d, "plus", C["container"], C["on_container"], scale=scale),
                      anchor="center")

        name = self._title
        if len(name) > 26:
            name = name[:14] + "…" + name[-10:]
        self.create_text(S(88), cy - S(12), text=name, anchor="w", fill=C["text"], font=font(13, True))
        self.create_text(S(88), cy + S(12), text=self._sub, anchor="w", fill=C["text_var"], font=font(10))


class CurField(_Base):
    """Поле выбора валюты: подпись, код и название."""

    def __init__(self, master, label, code, command, width=164, height=68):
        self._label, self._code = label, code
        super().__init__(master, command, width, height)
        self._draw()

    def set(self, code):
        self._code = code
        self._draw()

    def _draw(self):
        self.delete("all")
        self._clear_imgs()
        ht = round(self._ht, 2)
        line = mix(C["outline"], C["primary"], ht)
        fill = mix(C["bg"], C["text"], round(0.04 * ht + 0.04 * self._pt, 2))
        self._put(0, 0, gfx.round_rect_img(self._W, self._H, S(14), fill=fill, outline=line, width=1.1 + 0.5 * ht))
        name = currency.name(self._code, i18n.LANG)
        if len(name) > 21:
            name = name[:20] + "…"
        self.create_text(S(16), S(15), text=self._label, anchor="w", fill=C["text_var"], font=font(9))
        self.create_text(S(16), S(37), text=self._code, anchor="w", fill=C["text"], font=font(15, True))
        self.create_text(S(16), S(55), text=name, anchor="w", fill=C["text_var"], font=font(9))
        self.create_text(self._W - S(16), S(37), text="▾", fill=C["text_var"], font=font(11))


class InputField(tk.Canvas):
    """Поле ввода с плавающей подписью и скруглённой рамкой."""

    def __init__(self, master, var, label, size=18, width=W_CONTENT, height=64):
        self._W, self._H = S(width), S(height)
        super().__init__(master, width=self._W, height=self._H, bg=C["bg"],
                         highlightthickness=0, bd=0)
        self._label, self._focus = label, False
        self._ft, self._ft_target, self._ft_id = 0.0, 0.0, None
        self._bg_img = None
        self.entry = tk.Entry(self, textvariable=var, font=font(size), bg=C["bg"], fg=C["text"],
                              insertbackground=C["text"], selectbackground=C["container"],
                              selectforeground=C["on_container"], relief="flat", bd=0,
                              highlightthickness=0)
        self._draw()
        self.create_window(S(16), S(40), window=self.entry, anchor="w",
                           width=self._W - S(32), height=S(28))
        self.entry.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.entry.bind("<FocusOut>", lambda e: self._set_focus(False))
        self.bind("<Button-1>", lambda e: self.entry.focus_set())

    def _set_focus(self, v):
        self._focus = v
        self._ft_target = 1.0 if v else 0.0
        if self._ft_id is None:
            self._ft_id = self.after(0, self._ft_step)

    def _ft_step(self):
        self._ft_id = None
        diff = self._ft_target - self._ft
        if abs(diff) < 0.05:
            self._ft = self._ft_target
            try:
                self._draw()
            except tk.TclError:
                pass
            return
        self._ft += diff * 0.28
        try:
            self._draw()
        except tk.TclError:
            return
        self._ft_id = self.after(16, self._ft_step)

    def _draw(self):
        self.delete("bg")
        t = round(_smooth(self._ft), 2)
        col = mix(C["outline"], C["primary"], t)
        self._bg_img = gfx.round_rect_img(self._W, self._H, S(14), fill=C["bg"],
                                          outline=col, width=1.1 + 0.9 * t)
        self.create_image(0, 0, image=self._bg_img, anchor="nw", tags="bg")
        self.create_text(S(16), S(16), text=self._label, anchor="w", tags="bg",
                         fill=mix(C["text_var"], C["primary"], t), font=font(9))
        self.tag_lower("bg")


class ResultCard(tk.Canvas):
    def __init__(self, master, width=W_CONTENT, height=112):
        self._W, self._H = S(width), S(height)
        self._bg_img = None
        super().__init__(master, width=self._W, height=self._H, bg=C["bg"],
                         highlightthickness=0, bd=0)
        self.set("", "…", "")

    def set(self, l1, l2, l3):
        self.delete("all")
        self._bg_img = gfx.round_rect_img(self._W, self._H, S(28), fill=C["surface"])
        self.create_image(0, 0, image=self._bg_img, anchor="nw")
        n = len(l2)
        size = 24 if n <= 16 else 20 if n <= 20 else 16 if n <= 26 else 12
        self.create_text(S(24), S(24), text=l1, anchor="w", fill=C["text_var"], font=font(10))
        self.create_text(S(24), S(56), text=l2, anchor="w", fill=C["primary"], font=font(size, True))
        self.create_text(S(24), S(90), text=l3, anchor="w", fill=C["text_var"], font=font(10))


class MenuPanel(tk.Canvas):
    """Выпадающее меню выбора режима с плавным появлением."""

    def __init__(self, master, entries, current, on_pick):
        self.entries, self.current, self.on_pick, self.hov = entries, current, on_pick, None
        self.row, self.pv = S(52), S(8)
        self._W, self._H = S(264), self.row * len(entries) + 2 * self.pv
        self._imgs = []
        self._open_t = 0.0
        self._open_id = None
        super().__init__(master, width=self._W, height=self._H, bg=C["bg"],
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._hover(None))
        self.bind("<ButtonRelease-1>", self._click)
        self._draw()

    def reveal(self, x, y):
        self._open_t = 0.0
        self._base_x, self._base_y = x, y
        self._step_open()

    def _step_open(self):
        self._open_id = None
        self._open_t = min(1.0, self._open_t + 0.16)
        e = 1.0 - (1.0 - self._open_t) ** 3  # ease-out cubic
        h = max(S(48), round(self._H * (0.72 + 0.28 * e)))
        dy = round(-S(6) * (1.0 - e))
        try:
            self.configure(height=h)
            self.place(x=self._base_x, y=self._base_y + dy)
            self._draw(cur_h=h)
        except tk.TclError:
            return
        if self._open_t < 1.0:
            self._open_id = self.after(16, self._step_open)

    def _index(self, y):
        i = (y - self.pv) // self.row
        return i if 0 <= i < len(self.entries) else None

    def _motion(self, e):
        self._hover(self._index(e.y))

    def _hover(self, i):
        if i != self.hov:
            self.hov = i
            self._draw()

    def _click(self, e):
        i = self._index(e.y)
        if i is not None:
            self.on_pick(self.entries[i][0])

    def _draw(self, cur_h=None):
        self.delete("all")
        self._imgs.clear()
        H = cur_h or self._H
        bg_im = gfx.round_rect_img(self._W, H, S(20), fill=C["surface"],
                                   outline=mix(C["bg"], C["outline"], 0.35), width=1.1)
        self._imgs.append(bg_im)
        self.create_image(0, 0, image=bg_im, anchor="nw")
        for i, (key, label) in enumerate(self.entries):
            y = self.pv + i * self.row
            if y + self.row > H + S(4):
                break
            fill = None
            if key == self.current:
                fill = C["chip_sel"]
            elif i == self.hov:
                fill = mix(C["surface"], C["text"], 0.08)
            if fill:
                pw, ph = self._W - S(16), self.row - S(4)
                p_im = gfx.round_rect_img(pw, ph, ph / 2, fill=fill, pad=0)
                self._imgs.append(p_im)
                self.create_image(S(8), y + S(2), image=p_im, anchor="nw")
            self.create_text(S(28), y + self.row // 2, text=label, anchor="w",
                             fill=C["on_chip_sel"] if key == self.current else C["text"],
                             font=font(12, key == self.current))


class CurrencyPicker(tk.Toplevel):
    """Окно выбора валюты с поиском."""

    def __init__(self, app, codes, on_pick):
        super().__init__(app.root)
        self.codes, self.on_pick, self.visible = codes, on_pick, []
        self.configure(bg=C["bg"])
        self.title(T("cur_pick"))
        self.transient(app.root)
        self.resizable(False, False)
        w, h = S(340), S(440)
        x = app.root.winfo_rootx() + (app.root.winfo_width() - w) // 2
        y = app.root.winfo_rooty() + S(40)
        self.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")

        self.var = tk.StringVar()
        box = InputField(self, self.var, T("cur_search"), size=14, width=300, height=60)
        box.pack(padx=S(20), pady=(S(20), S(8)))
        self.entry = box.entry
        self.lb = tk.Listbox(self, bg=C["surface"], fg=C["text"], font=font(11), relief="flat", bd=0,
                             highlightthickness=0, activestyle="none", exportselection=False,
                             selectbackground=C["container"], selectforeground=C["on_container"])
        self.lb.pack(fill="both", expand=True, padx=S(20), pady=(0, S(20)))
        self.var.trace_add("write", lambda *a: self.refill())
        self.entry.bind("<Return>", lambda e: self.pick())
        self.entry.bind("<Down>", lambda e: (self.lb.focus_set(), self.lb.selection_set(0)))
        self.lb.bind("<Return>", lambda e: self.pick())
        self.lb.bind("<ButtonRelease-1>", lambda e: self.pick())
        self.bind("<Escape>", lambda e: self.destroy())
        self.refill()
        app.dark_titlebar(self)
        self.after(60, self._focus)

    def _focus(self):
        try:
            self.entry.focus_set()
            self.grab_set()
        except tk.TclError:
            pass

    def refill(self):
        q = self.var.get().strip().lower()
        self.visible = [c for c in self.codes
                        if not q or q in c.lower() or q in currency.name(c, "ru").lower()
                        or q in currency.name(c, "en").lower()]
        self.lb.delete(0, "end")
        for c in self.visible:
            n = currency.name(c, i18n.LANG)
            self.lb.insert("end", f"  {c}" + (f"  ·  {n}" if n else ""))
        if self.visible:
            self.lb.selection_set(0)

    def pick(self):
        sel = self.lb.curselection()
        if not self.visible:
            return
        code = self.visible[sel[0] if sel else 0]
        self.destroy()
        self.on_pick(code)


# --------------------------------------------------------------------------
# Режимы
# --------------------------------------------------------------------------

DOCS = dict(
    formats=docconv.FORMATS, detect=docconv.detect, convert=docconv.convert,
    default="pdf", per_row=5, hint="TXT · MD · HTML · DOCX · PDF",
    filetypes=lambda: [(T("ft_docs"), "*.txt *.md *.markdown *.html *.htm *.docx *.pdf")],
    describe=lambda p, f: f"{f.upper()} · {human_size(os.path.getsize(p))}",
)


def _describe_excel(path, fmt):
    cnt = excelconv.sheet_count(path)
    parts = [fmt.upper()] + ([i18n.n_sheets(cnt)] if cnt else []) + [human_size(os.path.getsize(path))]
    return " · ".join(parts)


EXCEL = dict(
    formats=excelconv.FORMATS,
    options=[("auto", "opt_auto"), ("portrait", "opt_portrait"), ("landscape", "opt_landscape")],
    option_label="pdf_orientation",
    fixed_target="pdf",
    detect=excelconv.detect,
    convert=excelconv.convert,
    default="auto",
    per_row=3,
    hint="XLSX · XLSM · XLS  →  PDF",
    filetypes=lambda: [(T("ft_excel"), "*.xlsx *.xlsm *.xls")],
    describe=_describe_excel,
)


def _describe_photo(path, fmt):
    dim = imgconv.dimensions(path)
    parts = [fmt.upper()] + ([f"{dim[0]}×{dim[1]}"] if dim else []) + [human_size(os.path.getsize(path))]
    return " · ".join(parts)


PHOTOS = dict(
    formats=imgconv.FORMATS, detect=imgconv.detect, convert=imgconv.convert,
    default="png", per_row=4, hint="JPG · PNG · WEBP · BMP · TIFF · GIF · ICO",
    filetypes=lambda: [(T("ft_images"), "*.jpg *.jpeg *.jfif *.png *.webp *.bmp *.gif *.tif *.tiff *.ico")],
    describe=_describe_photo,
)


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _unique(folder, stem, ext):
    """Имя файла, которое не затрёт существующий."""
    path, k = os.path.join(folder, f"{stem}.{ext}"), 1
    while os.path.exists(path):
        path = os.path.join(folder, f"{stem} ({k}).{ext}")
        k += 1
    return path


def _err_text(e, limit=80):
    text = str(e) if isinstance(e, docconv.ConversionError) else T("generic_err", e=e)
    return text if len(text) <= limit else text[:limit - 1] + "…"


class FilePanel:
    """Общий сценарий для документов и фотографий: файлы -> формат -> результат."""

    def __init__(self, app, cfg):
        self.app, self.cfg = app, cfg
        self.files, self.fmt, self.dst = [], None, None  # fmt: общий формат или None
        self.target = cfg["default"]
        self.status, self.busy, self.prog = ("", "info"), False, (0, 1)

    # --- состояние ---
    def accept(self, paths):
        if isinstance(paths, str):
            paths = [paths]
        cfg = self.cfg
        good, bad = [], []
        for p in dict.fromkeys(paths):
            (good if os.path.isfile(p) and cfg["detect"](p) else bad).append(p)
        if not good:
            p = bad[0] if bad else ""
            if not os.path.isfile(p):
                self.status = (T("file_missing"), "error")
            else:
                ext = os.path.splitext(p)[1] or T("no_ext")
                self.status = (T("unsupported", ext=ext,
                                 list=", ".join(f.upper() for f in cfg["formats"])), "error")
            return False
        self.files, self.dst = good, None
        fmts = {cfg["detect"](p) for p in good}
        self.fmt = next(iter(fmts)) if len(fmts) == 1 else None
        if not cfg.get("fixed_target") and self.target == self.fmt:
            self.target = next(f for f in cfg["formats"] if f != self.fmt)
        self.status = (T("ignored_n", n=len(bad)), "info") if bad else ("", "info")
        return True

    # --- интерфейс ---
    def build(self, parent):
        cfg = self.cfg
        self.card = Card(parent, self.pick, cfg["hint"])
        self.card.pack()
        self._card(animate=False)

        tk.Label(parent, text=T(cfg.get("option_label", "convert_to")), font=font(10, True),
                 bg=C["bg"], fg=C["text_var"]).pack(anchor="w", pady=(S(20), S(10)))
        n = cfg["per_row"]
        width = (W_CONTENT - (n - 1) * 8) // n
        self.chips = {}
        opts = cfg.get("options") or [(f, None) for f in cfg["formats"]]
        for start in range(0, len(opts), n):
            row = tk.Frame(parent, bg=C["bg"])
            row.pack(anchor="w", pady=(0, S(8)))
            for i, (f, lbl_key) in enumerate(opts[start:start + n]):
                label = T(lbl_key) if lbl_key else f.upper()
                chip = Chip(row, label, lambda f=f: self.set_target(f), width=width)
                chip.pack(side="left", padx=(0, S(8)) if i < n - 1 else 0)
                self.chips[f] = chip

        self.go = ConvertButton(parent, T("convert"), self.convert)
        self.go.pack(pady=(S(12), 0))
        self.statuslbl = tk.Label(parent, text="", font=font(10), bg=C["bg"], fg=C["text_var"],
                                  wraplength=S(W_CONTENT), justify="left", anchor="nw", height=2)
        self.statuslbl.pack(anchor="w", fill="x", pady=(S(12), 0))
        holder = tk.Frame(parent, bg=C["bg"], height=S(40), width=S(W_CONTENT))
        holder.pack(anchor="w")
        holder.pack_propagate(False)
        self.reveal = Button(holder, T("show_folder"), self.show_folder, kind="text", width=170, height=40)
        self.render(animate=False)

    def _card(self, animate=True):
        files = self.files
        if not files:
            return
        if len(files) == 1:
            self.card.set(os.path.basename(files[0]),
                          self.cfg["describe"](files[0], self.fmt), self.fmt.upper(), animate=animate)
        else:
            kinds = ", ".join(sorted({self.cfg["detect"](p).upper() for p in files}))
            total = sum(_size(p) for p in files)
            self.card.set(i18n.n_files(len(files)), f"{kinds} · {human_size(total)}",
                          str(len(files)) if len(files) < 100 else "99+", animate=animate)

    def render(self, animate=True):
        try:
            fixed = self.cfg.get("fixed_target")
            for f, chip in self.chips.items():
                enabled = True if fixed else (f != self.fmt)
                chip.set_enabled(enabled)
                chip.set_selected(f == self.target and enabled, animate=animate)
            self.go.set_text(T("convert"))
            self.go.set_enabled(bool(self.files) and not self.busy)
            self.go.sync(self.busy, self.prog[1], self.prog[0])
            text, kind = self.status
            color = {"info": C["text_var"], "ok": C["primary"], "error": C["error"]}[kind]
            self.statuslbl.configure(text=text, fg=color)
            self.reveal.pack_forget()
            if self.dst and kind == "ok":
                self.reveal.pack(anchor="w")
        except tk.TclError:
            pass  # окно уже перестроено или закрыто

    def set_target(self, f):
        self.target = f
        self.render()

    # --- действия ---
    def pick(self):
        paths = filedialog.askopenfilenames(
            parent=self.app.root, title=T("dlg_open"),
            filetypes=self.cfg["filetypes"]() + [(T("ft_all"), "*.*")])
        if isinstance(paths, str):
            paths = self.app.root.tk.splitlist(paths)
        if paths and self.cfg is DOCS and not any(DOCS["detect"](p) for p in paths) \
                and any(excelconv.detect(p) for p in paths):
            excel_panel = self.app.panels["excel"]
            if excel_panel.accept(list(paths)):
                self.app.pick_mode("excel")
                return
        if paths and self.accept(list(paths)):
            self._card()
            self.render()
        elif paths:
            self.render()

    def convert(self):
        if not self.files or self.busy:
            return
        files, target, cfg = list(self.files), self.target, self.cfg
        ext = cfg.get("fixed_target") or target
        dst = folder = None
        if len(files) == 1:
            stem = os.path.splitext(os.path.basename(files[0]))[0]
            dst = filedialog.asksaveasfilename(
                parent=self.app.root, title=T("dlg_save"),
                initialdir=os.path.dirname(files[0]), initialfile=f"{stem}.{ext}",
                defaultextension=f".{ext}", filetypes=[(ext.upper(), f"*.{ext}")])
            if not dst:
                return
        else:
            folder = filedialog.askdirectory(parent=self.app.root, title=T("dlg_folder"),
                                             initialdir=os.path.dirname(files[0]))
            if not folder:
                return
        self.busy, self.dst, self.status, self.prog = True, None, ("", "info"), (0, len(files))
        self.render()

        def job(report):
            out = []
            for i, src in enumerate(files):
                try:
                    if not cfg.get("fixed_target") and cfg["detect"](src) == ext:
                        out.append((src, None, "skip"))  # уже в нужном формате
                    else:
                        d = dst or _unique(folder, os.path.splitext(os.path.basename(src))[0], ext)
                        cfg["convert"](src, d, target)
                        out.append((src, d, None))
                except Exception as e:  # noqa: BLE001
                    out.append((src, None, e))
                report(i + 1, len(files))
            return out

        self.app.run(job, self._finished, self._progress)

    def _progress(self, res, err):
        self.prog = res
        try:
            self.go.progress(*res)
        except tk.TclError:
            pass

    def _finished(self, out, err):
        self.busy = False
        if err is not None:
            out = [(None, None, err)]
        oks = [o for o in out if o[2] is None]
        skips = [o for o in out if o[2] == "skip"]
        fails = [o for o in out if o[2] is not None and o[2] != "skip"]
        if not oks:
            if len(out) == 1 or not fails:
                text = _err_text(fails[0][2], 110) if fails else ""
            else:
                text = T("failed_n", n=len(fails)) + "\n" + \
                    f"{os.path.basename(fails[0][0])}: {_err_text(fails[0][2], 60)}"
            self.status = (text, "error")
        else:
            self.dst = oks[0][1]
            line = T("saved_one", name=os.path.basename(self.dst)) if len(out) == 1 \
                else T("saved_many", n=len(oks))
            if skips:
                line += " · " + T("skipped_n", n=len(skips))
            if fails:
                line += "\n" + T("failed_n", n=len(fails)) + ": " + \
                    f"{os.path.basename(fails[0][0])}: {_err_text(fails[0][2], 50)}"
            self.status = (line, "error" if fails else "ok")
        try:
            self.go.finish(bool(oks) and not fails)
        except tk.TclError:
            pass
        self.render()

    def show_folder(self):
        if self.dst:
            self.app.reveal(self.dst)


class CurrencyPanel:
    def __init__(self, app):
        self.app = app
        s = app.settings
        self.frm = s.get("cur_from", "USD")
        self.to = s.get("cur_to", "RUB" if i18n.LANG == "ru" else "EUR")
        self.amount = s.get("cur_amount", "100")
        self.data, self.stale, self.loading, self.error = None, False, False, None

    def build(self, parent):
        self.var = tk.StringVar(value=self.amount)
        InputField(parent, self.var, T("cur_amount")).pack()
        self.var.trace_add("write", lambda *a: self.changed())

        row = tk.Frame(parent, bg=C["bg"])
        row.pack(pady=(S(12), 0))
        self.f_from = CurField(row, T("cur_from"), self.frm, lambda: self.choose("from"))
        self.f_from.pack(side="left")
        IconButton(row, "swap", self.swap).pack(side="left", padx=S(8))
        self.f_to = CurField(row, T("cur_to"), self.to, lambda: self.choose("to"))
        self.f_to.pack(side="left")

        self.result = ResultCard(parent)
        self.result.pack(pady=(S(12), 0))
        self.statuslbl = tk.Label(parent, text="", font=font(10), bg=C["bg"], fg=C["text_var"],
                                  wraplength=S(W_CONTENT), justify="left", anchor="nw", height=2)
        self.statuslbl.pack(anchor="w", fill="x", pady=(S(10), 0))
        Button(parent, T("cur_refresh"), lambda: self.load(True), kind="tonal", height=44).pack(anchor="w")
        link = tk.Label(parent, text="Rates By Exchange Rate API", font=font(9, underline=True),
                        bg=C["bg"], fg=C["text_var"], cursor="hand2")
        link.pack(anchor="w", pady=(S(10), 0))
        link.bind("<Button-1>", lambda e: webbrowser.open("https://www.exchangerate-api.com"))

        self.render()
        if self.data is None and not self.loading:
            self.load()

    def load(self, force=False):
        if self.loading:
            return
        self.loading, self.error = True, None
        self.render()
        self.app.run(lambda _report: currency.get_rates(force), self._loaded)

    def _loaded(self, res, err):
        self.loading = False
        if err is not None:
            self.error = str(err) if isinstance(err, docconv.ConversionError) \
                else T("generic_err", e=err)
        else:
            self.data, self.stale = res
        self.render()

    def changed(self):
        self.amount = self.var.get()
        self.app.settings["cur_amount"] = self.amount
        self.render()

    def render(self):
        try:
            lang = i18n.LANG
            if self.error and self.data is None:
                text, kind = self.error, "error"
            elif self.loading:
                text, kind = T("cur_loading"), "info"
            elif self.data:
                date = time.strftime("%d.%m.%Y", time.localtime(self.data["updated"]))
                text, kind = T("cur_stale" if self.stale else "cur_updated", date=date), "info"
            else:
                text, kind = "", "info"
            self.statuslbl.configure(text=text, fg=C["error"] if kind == "error" else C["text_var"])

            if not self.data:
                self.result.set("", "…", "")
                return
            rates = self.data["rates"]
            if self.frm not in rates or self.to not in rates:
                self.result.set("", "—", "")
                return
            amt = currency.parse_amount(self.var.get())
            rate = rates[self.to] / rates[self.frm]
            line3 = f"1 {self.frm} = {currency.fmt_rate(rate, lang)} {self.to}"
            if amt is None:
                self.result.set("", "—", T("cur_invalid"))
            else:
                out = currency.convert(amt, rates, self.frm, self.to)
                self.result.set(f"{currency.fmt_money(amt, lang)} {self.frm} =",
                                f"{currency.fmt_money(out, lang)} {self.to}", line3)
        except tk.TclError:
            pass

    def choose(self, which):
        codes = currency.sorted_codes(self.data["rates"] if self.data else currency.POPULAR)
        CurrencyPicker(self.app, codes, lambda code: self.picked(which, code))

    def picked(self, which, code):
        if which == "from":
            self.frm = code
        else:
            self.to = code
        self.app.settings.update(cur_from=self.frm, cur_to=self.to)
        store.save(self.app.settings)
        try:
            self.f_from.set(self.frm)
            self.f_to.set(self.to)
        except tk.TclError:
            pass
        self.render()

    def swap(self):
        self.frm, self.to = self.to, self.frm
        self.picked("from", self.frm)


# --------------------------------------------------------------------------
# Приложение
# --------------------------------------------------------------------------

def _default_lang():
    try:
        import ctypes
        return "ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else "en"
    except Exception:  # noqa: BLE001
        return "ru"


class App:
    MODES = ("docs", "excel", "photos", "currency")

    def __init__(self, root):
        self.root = root
        self.settings = store.load()
        i18n.set_lang(self.settings.get("lang") or _default_lang())
        self._apply_palette()
        self.mode, self.view = "docs", "mode"
        self.menu = self.menu_btn = None
        self.q = queue.Queue()
        self.panels = {"docs": FilePanel(self, DOCS), "excel": FilePanel(self, EXCEL),
                       "photos": FilePanel(self, PHOTOS), "currency": CurrencyPanel(self)}

        root.resizable(False, False)
        root.bind_all("<Button-1>", self._global_click, add="+")
        self.build()
        root.update_idletasks()
        w, h = root.winfo_width(), root.winfo_height()
        root.geometry(f"+{(root.winfo_screenwidth() - w) // 2}+{max(0, (root.winfo_screenheight() - h) // 4)}")
        root.after(100, self._poll)

    # --- сборка окна ---
    def build(self):
        self.close_menu()
        for w in self.root.winfo_children():
            w.destroy()
        root = self.root
        root.title(T("app_title"))
        root.configure(bg=C["bg"])
        self.dark_titlebar()

        body = tk.Frame(root, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=S(24), pady=(S(12), S(20)))
        bar = tk.Frame(body, bg=C["bg"])
        bar.pack(fill="x")
        self.menu_btn = IconButton(bar, "menu", self.toggle_menu)
        self.menu_btn.pack(side="left")
        IconButton(bar, "gear", self.toggle_settings).pack(side="left", padx=(S(4), 0))

        if self.view == "settings":
            title, sub = T("settings"), ""
        else:
            title, sub = T("menu_" + self.mode), T("sub_" + self.mode)
        tk.Label(body, text=title, font=font(26), bg=C["bg"], fg=C["text"]).pack(anchor="w", pady=(S(10), 0))
        tk.Label(body, text=sub, font=font(11), bg=C["bg"], fg=C["text_var"]).pack(
            anchor="w", pady=(0, S(16)))

        content = tk.Frame(body, bg=C["bg"])
        content.pack(fill="x")
        if self.view == "settings":
            self.build_settings(content)
        else:
            self.panels[self.mode].build(content)

        root.update_idletasks()
        root.geometry(f"{S(440)}x{body.winfo_reqheight() + S(32)}")

    def build_settings(self, parent):
        def section(text, top, detail=None):
            hdr = tk.Frame(parent, bg=C["bg"])
            hdr.pack(fill="x", pady=(top, S(10)))
            tk.Label(hdr, text=text, font=font(10, True), bg=C["bg"], fg=C["text_var"]).pack(side="left")
            if detail:
                tk.Label(hdr, text=detail, font=font(10), bg=C["bg"], fg=C["primary"]).pack(side="right")

        def chips(options, current, command):
            row = tk.Frame(parent, bg=C["bg"])
            row.pack(anchor="w")
            for i, (key, label) in enumerate(options):
                chip = Chip(row, label, lambda k=key: command(k), width=192, height=44)
                chip.set_selected(key == current, animate=False)
                chip.pack(side="left", padx=(0, S(8)) if i == 0 else 0)

        mode_theme = "dark" if self.settings.get("theme") == "dark" else "light"
        section(T("theme"), 0)
        chips([("light", T("theme_light")), ("dark", T("theme_dark"))], mode_theme, self.set_theme)

        accent = self.settings.get("accent", "violet")
        custom_hex = self.settings.get("custom_color")
        if accent == "custom" and custom_hex:
            active_name = f"{T('color_custom')} ({custom_hex.upper()})"
        else:
            idx = 2 if i18n.LANG == "ru" else 3
            active_name = next((p[idx] for p in theme.PRESETS if p[0] == accent), theme.PRESETS[0][idx])
        section(T("accent_color"), S(24), active_name)

        anim_ring = getattr(self, "_anim_accent", False)
        self._anim_accent = False
        sw_row = tk.Frame(parent, bg=C["bg"])
        sw_row.pack(anchor="w")
        for i, (pid, _, _, _) in enumerate(theme.PRESETS):
            pc, cc = theme.swatch_colors(pid)
            sw = ColorSwatch(sw_row, pc, cc, lambda k=pid: self.set_accent(k),
                             selected=(accent == pid), animate=anim_ring)
            sw.pack(side="left", padx=(0, S(8)))
        cpc, ccc = theme.swatch_colors("custom", custom_hex or "#6750A4")
        ColorSwatch(sw_row, cpc, ccc, self.pick_custom_color,
                    selected=(accent == "custom" and bool(custom_hex)),
                    custom=True, has_custom=bool(custom_hex), animate=anim_ring).pack(side="left")

        section(T("language"), S(24))
        chips([("ru", T("lang_ru")), ("en", T("lang_en"))], i18n.LANG, self.set_language)

        section(T("support_author"), S(24))
        Button(parent, T("support_sbp"), self.show_support, kind="tonal", width=W_CONTENT, height=48).pack(anchor="w")

    def show_support(self):
        webbrowser.open("https://www.sberbank.ru/ru/choise_bank?requisiteNumber=79115657144&bankCode=100000000111")

    # --- навигация ---
    def toggle_menu(self):
        if self.menu:
            self.close_menu()
            return
        items = [(m, T("menu_" + m)) for m in self.MODES]
        self.menu = MenuPanel(self.root, items, self.mode if self.view == "mode" else None, self.pick_mode)
        self.menu.reveal(S(24), S(12) + S(48) + S(4))

    def close_menu(self):
        if self.menu:
            self.menu.destroy()
            self.menu = None

    def _global_click(self, e):
        if self.menu is None or e.widget is self.menu_btn:
            return
        if str(e.widget).startswith(str(self.menu)):
            return
        self.close_menu()

    def pick_mode(self, mode):
        self.mode, self.view = mode, "mode"
        self.build()

    def toggle_settings(self):
        self.view = "mode" if self.view == "settings" else "settings"
        self.build()

    def open_paths(self, paths):
        """Файлы, переданные при запуске (перетаскивание на .exe)."""
        for mode in ("docs", "excel", "photos"):
            panel = self.panels[mode]
            if panel.cfg["detect"](paths[0]):
                panel.accept(paths)
                self.mode, self.view = mode, "mode"
                break
        else:
            self.panels["docs"].accept(paths)  # покажет «формат не поддерживается»
        self.build()

    # --- настройки ---
    def _apply_palette(self):
        gfx.clear_cache()
        C.update(theme.build_palette(
            self.settings.get("theme"),
            self.settings.get("accent", "violet"),
            self.settings.get("custom_color"),
        ))

    def set_theme(self, mode):
        self.settings["theme"] = mode
        self._apply_palette()
        store.save(self.settings)
        self.build()

    def set_accent(self, accent):
        self._anim_accent = True
        self.settings["accent"] = accent
        self._apply_palette()
        store.save(self.settings)
        self.build()

    def pick_custom_color(self):
        initial = self.settings.get("custom_color") or C["primary"]
        _, hx = colorchooser.askcolor(color=initial, parent=self.root, title=T("color_pick_title"))
        if not hx:
            return
        self._anim_accent = True
        self.settings["custom_color"] = hx.upper()
        self.settings["accent"] = "custom"
        self._apply_palette()
        store.save(self.settings)
        self.build()

    def set_language(self, lang):
        i18n.set_lang(lang)
        self.settings["lang"] = lang
        store.save(self.settings)
        self.build()

    def dark_titlebar(self, win=None):
        """Тёмная рамка окна в Windows 10/11 (если доступно)."""
        try:
            import ctypes
            win = win or self.root
            win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            val = ctypes.c_int(1 if self.settings.get("theme") == "dark" else 0)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:  # noqa: BLE001
            pass

    # --- фоновые задачи ---
    def run(self, fn, callback, progress=None):
        """Фоновая задача. fn(report) -> результат; report(i, n) шлёт прогресс в главный поток."""
        def report(i, n):
            if progress:
                self.q.put((progress, (i, n), None))

        def job():
            try:
                self.q.put((callback, fn(report), None))
            except BaseException as e:  # noqa: BLE001
                self.q.put((callback, None, e))

        threading.Thread(target=job, daemon=True).start()

    def _poll(self):
        try:
            while True:
                cb, res, err = self.q.get_nowait()
                try:
                    cb(res, err)
                except Exception:  # noqa: BLE001
                    pass
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def reveal(self, path):
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", path])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
        except Exception:  # noqa: BLE001
            pass


def main():
    global SCALE
    try:  # чёткий текст на экранах с масштабом > 100%
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    SCALE = max(1.0, root.winfo_fpixels("1i") / 96.0)
    app = App(root)
    if sys.platform == "darwin":
        try:
            root.createcommand("::tk::mac::OpenDocument", lambda *paths: app.open_paths(list(paths)))
        except tk.TclError:
            pass
    if len(sys.argv) > 1:
        app.open_paths(sys.argv[1:])
    root.mainloop()
    store.save(app.settings)


if __name__ == "__main__":
    main()
