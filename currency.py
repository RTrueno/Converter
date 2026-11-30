"""Курсы валют: open.er-api.com (без ключа), кэш на диске, расчёт и форматирование."""
import json
import math
import time
import urllib.request

import store
from docconv import ConversionError
from i18n import T

URL = "https://open.er-api.com/v6/latest/USD"
TTL = 6 * 3600  # курсы обновляются раз в сутки, чаще ходить незачем
CACHE = "rates.json"

POPULAR = ["USD", "EUR", "RUB", "GBP", "CNY", "JPY", "CHF", "KZT", "BYN", "UAH", "TRY", "AED",
           "INR", "KRW", "CAD", "AUD", "PLN", "CZK", "GEL", "AMD", "AZN", "UZS", "THB"]

# код: (по-русски, по-английски)
NAMES = {
    "USD": ("Доллар США", "US Dollar"), "EUR": ("Евро", "Euro"),
    "RUB": ("Российский рубль", "Russian Ruble"), "GBP": ("Фунт стерлингов", "British Pound"),
    "CNY": ("Китайский юань", "Chinese Yuan"), "JPY": ("Японская иена", "Japanese Yen"),
    "CHF": ("Швейцарский франк", "Swiss Franc"), "KZT": ("Казахстанский тенге", "Kazakhstani Tenge"),
    "BYN": ("Белорусский рубль", "Belarusian Ruble"), "UAH": ("Украинская гривна", "Ukrainian Hryvnia"),
    "TRY": ("Турецкая лира", "Turkish Lira"), "AED": ("Дирхам ОАЭ", "UAE Dirham"),
    "INR": ("Индийская рупия", "Indian Rupee"), "KRW": ("Южнокорейская вона", "South Korean Won"),
    "CAD": ("Канадский доллар", "Canadian Dollar"), "AUD": ("Австралийский доллар", "Australian Dollar"),
    "NZD": ("Новозеландский доллар", "New Zealand Dollar"), "PLN": ("Польский злотый", "Polish Zloty"),
    "CZK": ("Чешская крона", "Czech Koruna"), "SEK": ("Шведская крона", "Swedish Krona"),
    "NOK": ("Норвежская крона", "Norwegian Krone"), "DKK": ("Датская крона", "Danish Krone"),
    "HUF": ("Венгерский форинт", "Hungarian Forint"), "RON": ("Румынский лей", "Romanian Leu"),
    "BGN": ("Болгарский лев", "Bulgarian Lev"), "GEL": ("Грузинский лари", "Georgian Lari"),
    "AMD": ("Армянский драм", "Armenian Dram"), "AZN": ("Азербайджанский манат", "Azerbaijani Manat"),
    "UZS": ("Узбекский сум", "Uzbekistani Som"), "KGS": ("Киргизский сом", "Kyrgyzstani Som"),
    "TJS": ("Таджикский сомони", "Tajikistani Somoni"), "MDL": ("Молдавский лей", "Moldovan Leu"),
    "ILS": ("Израильский шекель", "Israeli Shekel"), "SAR": ("Саудовский риял", "Saudi Riyal"),
    "EGP": ("Египетский фунт", "Egyptian Pound"), "THB": ("Тайский бат", "Thai Baht"),
    "VND": ("Вьетнамский донг", "Vietnamese Dong"), "IDR": ("Индонезийская рупия", "Indonesian Rupiah"),
    "MYR": ("Малайзийский ринггит", "Malaysian Ringgit"), "SGD": ("Сингапурский доллар", "Singapore Dollar"),
    "HKD": ("Гонконгский доллар", "Hong Kong Dollar"), "MXN": ("Мексиканский песо", "Mexican Peso"),
    "BRL": ("Бразильский реал", "Brazilian Real"), "ZAR": ("Южноафриканский рэнд", "South African Rand"),
}


def name(code, lang):
    n = NAMES.get(code)
    return n[0 if lang == "ru" else 1] if n else ""


def sorted_codes(codes):
    codes = set(codes)
    top = [c for c in POPULAR if c in codes]
    return top + sorted(codes - set(top))


# --- загрузка ---------------------------------------------------------------

def _valid(d):
    r = d.get("rates") if isinstance(d, dict) else None
    return (isinstance(r, dict) and isinstance(r.get("USD"), (int, float))
            and all(isinstance(v, (int, float)) and v > 0 for v in r.values()))


def _fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "Converter/1.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    if raw.get("result") != "success" or not _valid(raw):
        raise ValueError("bad response")
    return {"fetched": time.time(), "updated": raw.get("time_last_update_unix") or time.time(),
            "rates": raw["rates"]}


def get_rates(force=False):
    """-> (данные, устарели_ли). Данные: {"rates": {...}, "updated": unix}."""
    cache = store.read_json(CACHE, {})
    if not _valid(cache):
        cache = None
    if cache and not force and time.time() - cache.get("fetched", 0) < TTL:
        return cache, False
    try:
        data = _fetch()
    except Exception:  # noqa: BLE001
        if cache:
            return cache, True
        raise ConversionError(T("err_net")) from None
    store.write_json(CACHE, data)
    return data, False


# --- расчёт и вывод ---------------------------------------------------------

def parse_amount(text):
    t = text.strip().replace(" ", "").replace(" ", "").replace(" ", "")
    if not t:
        return None
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    else:
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if math.isfinite(v) and v >= 0 else None


def convert(amount, rates, frm, to):
    return amount / rates[frm] * rates[to]


def _locale(s, lang):
    return s.replace(",", " ").replace(".", ",") if lang == "ru" else s


def fmt_money(v, lang):
    return _locale(f"{v:,.{2 if v >= 0.01 or v == 0 else 6}f}", lang)


def fmt_rate(r, lang):
    s = f"{r:,.{2 if r >= 100 else 4 if r >= 0.01 else 8}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return _locale(s, lang)
