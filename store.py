"""Настройки и кэш на диске (рядом с профилем пользователя)."""
import json
import os
import sys


def app_dir():
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, "Converter")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        pass
    return path


def read_json(name, default=None):
    try:
        with open(os.path.join(app_dir(), name), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, type(default)) or default is None else default
    except (OSError, ValueError):
        return default


def write_json(name, data):
    path = os.path.join(app_dir(), name)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError:
        pass


def load():
    return read_json("settings.json", {})


def save(settings):
    write_json("settings.json", settings)
