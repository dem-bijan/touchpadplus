"""Small helpers that keep TouchPad+ working on older Pythons and in odd environments."""
from __future__ import annotations

import os
import sys
import re

try:  # Python 3.11+
    import tomllib
    TOMLDecodeError = tomllib.TOMLDecodeError
except ModuleNotFoundError:  # older Python: a small parser for the flat files we write ourselves
    tomllib = None

    class TOMLDecodeError(ValueError):
        pass


_KEY = r'[A-Za-z0-9_-]+|"[^"]*"|\'[^\']*\''
_TABLE = re.compile(rf"^\[\s*((?:{_KEY})(?:\s*\.\s*(?:{_KEY}))*)\s*\]$")
_PAIR = re.compile(rf"^({_KEY})\s*=\s*(.+)$")
_ESCAPES = {'"': '"', "\\": "\\", "n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f"}


def _unquote_key(key):
    return key[1:-1] if key[:1] in "\"'" else key


def _strip_comment(line):
    quote = None
    for i, ch in enumerate(line):
        if quote:
            if ch == "\\" and quote == '"':
                continue
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "#":
            return line[:i]
    return line


def _split_items(text):
    items, depth, quote, start = [], 0, None, 0
    for i, ch in enumerate(text):
        if quote:
            if ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
        elif ch == "," and depth == 0:
            items.append(text[start:i])
            start = i + 1
    items.append(text[start:])
    return [s.strip() for s in items if s.strip()]


def _value(text, where):
    text = text.strip()
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        out, i, body = [], 0, text[1:-1]
        while i < len(body):
            if body[i] == "\\" and i + 1 < len(body) and body[i + 1] in _ESCAPES:
                out.append(_ESCAPES[body[i + 1]])
                i += 2
            else:
                out.append(body[i])
                i += 1
        return "".join(out)
    if text.startswith("'") and text.endswith("'") and len(text) >= 2:
        return text[1:-1]
    if text in ("true", "false"):
        return text == "true"
    if text.startswith("[") and text.endswith("]"):
        return [_value(item, where) for item in _split_items(text[1:-1])]
    try:
        return int(text.replace("_", ""))
    except ValueError:
        pass
    try:
        return float(text.replace("_", ""))
    except ValueError:
        raise TOMLDecodeError(f"{where}: cannot read value {text!r}") from None


def _parse_flat(text):
    """Tables, `key = value` with strings, numbers, booleans and simple arrays. Enough for our own files."""
    root = table = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = _strip_comment(raw).strip()
        if not line:
            continue
        where = f"line {n}"
        m = _TABLE.match(line)
        if m:
            table = root
            for part in re.findall(_KEY, m.group(1)):
                table = table.setdefault(_unquote_key(part), {})
            continue
        m = _PAIR.match(line)
        if not m:
            raise TOMLDecodeError(f"{where}: cannot read {line!r}")
        table[_unquote_key(m.group(1))] = _value(m.group(2), where)
    return root


def loads(text):
    if tomllib:
        return tomllib.loads(text)
    return _parse_flat(text)


def load(path):
    """Read a TOML file. Raises OSError if unreadable, TOMLDecodeError if malformed."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        return loads(raw.decode("utf-8"))
    except UnicodeDecodeError as e:
        raise TOMLDecodeError(str(e)) from None


def config_dir():
    """Where settings live: ~/.config/touchpadplus on Linux, %APPDATA%\\TouchPad+ on Windows."""
    if sys.platform == "win32":
        return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "TouchPad+")
    return os.path.expanduser("~/.config/touchpadplus")


# The oldest GTK and libadwaita the settings window has been run on: Ubuntu 22.04 and Linux Mint 21.
# Newer widgets are used when present and replaced by older equivalents when not (see gui.py).
MIN_GTK = (4, 6)
MIN_ADW = (1, 1)


def sanitize_snap_env(env=None):
    """Remove the settings a snap (VS Code, for one) leaks into child processes.

    Its GSETTINGS_SCHEMA_DIR points at an older schema set, and GTK aborts on startup when it finds it.
    Edits `env` (default: the real environment) in place and returns it.
    """
    env = os.environ if env is None else env
    if "/snap/" in env.get("GSETTINGS_SCHEMA_DIR", ""):
        del env["GSETTINGS_SCHEMA_DIR"]
        dirs = [d for d in env.get("XDG_DATA_DIRS", "").split(":") if d and "/snap/" not in d]
        env["XDG_DATA_DIRS"] = ":".join(dirs) if dirs else "/usr/local/share:/usr/share"
    return env
