"""Палитры Material You (Material 3): пресеты и генерация из произвольного цвета (OKLCH)."""
import math

BASELINE_VIOLET = {
    "light": dict(
        bg="#FEF7FF", surface="#F3EDF7",
        primary="#6750A4", on_primary="#FFFFFF",
        container="#EADDFF", on_container="#21005D",
        chip_sel="#E8DEF8", on_chip_sel="#1D192B",
        text="#1D1B20", text_var="#49454F", outline="#79747E",
        error="#B3261E", dis_bg="#E6E0E9", dis_fg="#A8A4AC"),
    "dark": dict(
        bg="#141218", surface="#211F26",
        primary="#D0BCFF", on_primary="#381E72",
        container="#4F378B", on_container="#EADDFF",
        chip_sel="#4A4458", on_chip_sel="#E8DEF8",
        text="#E6E0E9", text_var="#CAC4D0", outline="#938F99",
        error="#F2B8B5", dis_bg="#2B2930", dis_fg="#6F6A74"),
}

# (id, seed_hex, name_ru, name_en)
PRESETS = [
    ("violet", "#6750A4", "Фиалка", "Violet"),
    ("blue",   "#1A68B8", "Океан",  "Ocean"),
    ("teal",   "#006A6A", "Бирюза", "Teal"),
    ("green",  "#386A20", "Шалфей", "Sage"),
    ("amber",  "#8D5800", "Янтарь", "Amber"),
    ("coral",  "#B03242", "Коралл", "Coral"),
    ("pink",   "#924178", "Слива",  "Berry"),
]
PRESET_MAP = {pid: seed for pid, seed, _, _ in PRESETS}


# --------------------------------------------------------------------------
# Конвертация sRGB <-> OKLCH и расчёт контраста WCAG
# --------------------------------------------------------------------------

def _srgb_to_lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(c):
    c = max(0.0, min(1.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055


def _hex_to_rgb(hx):
    hx = hx.lstrip("#")
    return tuple(int(hx[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#%02X%02X%02X" % tuple(max(0, min(255, round(v * 255))) for v in rgb)


def _hex_to_oklch(hx):
    r, g, b = (_srgb_to_lin(v) for v in _hex_to_rgb(hx))
    l = 0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b
    m = 0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b
    s = 0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b
    l_, m_, s_ = math.cbrt(l), math.cbrt(m), math.cbrt(s)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    bv = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    C = math.hypot(a, bv)
    h = math.atan2(bv, a)
    return L, C, h


def _oklch_to_lin_srgb(L, C, h):
    a, b = C * math.cos(h), C * math.sin(h)
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    return (
        +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s,
    )


def _tone(L, C, h):
    """Переводит (L, C, h) в ближайший допустимый sRGB hex с сохранением тона и светлоты."""
    lo, hi = 0.0, max(0.0, C)
    rgb = _oklch_to_lin_srgb(L, hi, h)
    if not all(-1e-4 <= v <= 1.0001 for v in rgb):
        for _ in range(14):
            mid = (lo + hi) * 0.5
            r, g, b = _oklch_to_lin_srgb(L, mid, h)
            if 0.0 <= r <= 1.0 and 0.0 <= g <= 1.0 and 0.0 <= b <= 1.0:
                lo = mid
            else:
                hi = mid
        rgb = _oklch_to_lin_srgb(L, lo, h)
    return _rgb_to_hex(tuple(_lin_to_srgb(v) for v in rgb))


def _rel_lum(hx):
    r, g, b = (_srgb_to_lin(v) for v in _hex_to_rgb(hx))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    la, lb = _rel_lum(a), _rel_lum(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def _pick_on(bg_hex, c_pref, h, light_L, dark_L):
    cand_light = _tone(light_L, c_pref, h)
    cand_dark = _tone(dark_L, c_pref, h)
    if _contrast("#FFFFFF", bg_hex) >= 4.5 and dark_L > 0.5:
        return "#FFFFFF"
    cl = _contrast(cand_light, bg_hex)
    cd = _contrast(cand_dark, bg_hex)
    if cl >= 4.5 and cd >= 4.5:
        return cand_dark if light_L > 0.5 else cand_light
    return cand_light if cl >= cd else cand_dark


# --------------------------------------------------------------------------
# Генерация палитры Material 3
# --------------------------------------------------------------------------

def build_palette(theme, accent="violet", custom_hex=None):
    """Возвращает словарь цветов Material You для темы ('light'/'dark') и акцента."""
    theme = "dark" if theme == "dark" else "light"
    if accent == "violet":
        return dict(BASELINE_VIOLET[theme])

    seed = custom_hex if accent == "custom" and custom_hex else PRESET_MAP.get(accent, "#6750A4")
    try:
        L_s, C_s, h = _hex_to_oklch(seed)
    except Exception:  # noqa: BLE001
        return dict(BASELINE_VIOLET[theme])

    mono = C_s < 0.025
    c_prim = 0.0 if mono else max(min(C_s, 0.16), 0.095)
    c_cont = 0.0 if mono else min(C_s * 0.45, 0.068)
    c_sec = 0.0 if mono else min(C_s * 0.28, 0.040)
    c_neut = 0.0 if mono else min(C_s, 0.011)
    c_nvar = 0.0 if mono else min(C_s, 0.017)

    if theme == "light":
        # Если seed уже в хорошем диапазоне для светлой темы, стараемся сохранить его яркость
        prim_L = max(0.42, min(0.54, L_s)) if not mono else 0.38
        primary = _tone(prim_L, c_prim, h)
        # Гарантируем контраст белого текста на primary >= 4.5 (или переключаемся на тёмный)
        if _contrast("#FFFFFF", primary) >= 4.5:
            on_primary = "#FFFFFF"
        else:
            # Пробуем чуть затемнить primary, чтобы сохранить белый текст в стиле M3
            darker = _tone(0.44, c_prim, h)
            if _contrast("#FFFFFF", darker) >= 4.5:
                primary, on_primary = darker, "#FFFFFF"
            else:
                on_primary = _pick_on(primary, c_prim * 0.6, h, 0.99, 0.18)

        container = _tone(0.915, c_cont, h)
        on_container = _tone(0.23, min(c_prim, 0.11), h)
        if _contrast(on_container, container) < 4.5:
            on_container = _tone(0.16, min(c_prim, 0.08), h)

        chip_sel = _tone(0.905, c_sec, h)
        on_chip_sel = _tone(0.24, c_sec, h)

        return dict(
            bg=_tone(0.985, c_neut, h),
            surface=_tone(0.946, min(C_s, 0.018) if not mono else 0.0, h),
            primary=primary,
            on_primary=on_primary,
            container=container,
            on_container=on_container,
            chip_sel=chip_sel,
            on_chip_sel=on_chip_sel,
            text=_tone(0.22, c_neut, h),
            text_var=_tone(0.39, c_nvar, h),
            outline=_tone(0.56, c_nvar, h),
            error="#B3261E",
            dis_bg=_tone(0.905, c_neut, h),
            dis_fg=_tone(0.72, c_neut, h),
        )

    # dark
    primary = _tone(0.82, min(c_prim * 0.78, 0.115), h)
    on_primary = _tone(0.29, min(c_prim * 0.80, 0.11), h)
    if _contrast(on_primary, primary) < 4.5:
        on_primary = _tone(0.20, min(c_prim * 0.6, 0.08), h)

    container = _tone(0.38, min(c_prim * 0.72, 0.11), h)
    on_container = _tone(0.91, c_cont, h)
    if _contrast(on_container, container) < 4.5:
        on_container = _tone(0.95, c_cont * 0.7, h)

    chip_sel = _tone(0.39, c_sec, h)
    on_chip_sel = _tone(0.91, c_sec, h)

    return dict(
        bg=_tone(0.185, c_neut, h),
        surface=_tone(0.242, min(C_s, 0.014) if not mono else 0.0, h),
        primary=primary,
        on_primary=on_primary,
        container=container,
        on_container=on_container,
        chip_sel=chip_sel,
        on_chip_sel=on_chip_sel,
        text=_tone(0.91, c_neut, h),
        text_var=_tone(0.82, c_nvar, h),
        outline=_tone(0.65, c_nvar, h),
        error="#F2B8B5",
        dis_bg=_tone(0.28, c_neut, h),
        dis_fg=_tone(0.52, c_neut, h),
    )


def swatch_colors(accent, custom_hex=None):
    """Пара (primary_swatch, container_swatch) для отображения цветной кнопки-кружка."""
    if accent == "violet":
        return "#6750A4", "#EADDFF"
    seed = custom_hex if accent == "custom" and custom_hex else PRESET_MAP.get(accent, "#6750A4")
    pal = build_palette("light", accent, custom_hex)
    return seed if accent == "custom" and custom_hex else pal["primary"], pal["container"]
