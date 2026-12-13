"""Load/save ~/.config/touchpadplus/config.toml as a GestureConfig."""
from __future__ import annotations

import os

from . import compat
from .gestures import ACTIONS, BOTTOM, LEFT, RIGHT, EdgeConfig, GestureConfig

DEFAULT_PATH = os.path.expanduser("~/.config/touchpadplus/config.toml")


def load(path=None):
    """Return (GestureConfig, device_or_None). Missing file -> defaults."""
    path = path or DEFAULT_PATH
    cfg, device = GestureConfig(), None
    if not os.path.exists(path):
        return cfg, device
    data = compat.load(path)
    device = data.get("device")
    g = data.get("gestures", {})
    for key in ("engage", "leave_extra", "ignore_top"):
        if key in g:
            setattr(cfg, key, float(g[key]))
    default_margin = g.get("margin")  # legacy global margin
    for edge in (RIGHT, LEFT, BOTTOM):
        old = cfg.edges[edge]
        if default_margin is not None:
            old.margin = float(default_margin)
        e = data.get(edge)
        if e:
            action = e.get("action", old.action)
            cfg.edges[edge] = EdgeConfig(
                action if action in ACTIONS else "none",
                float(e.get("units_per_pad", old.units_per_pad)),
                min(0.3, max(0.01, float(e.get("margin", old.margin)))),
                bool(e.get("lock", old.lock)),
            )
    return cfg, device


def save(cfg, device=None, path=None):
    path = path or DEFAULT_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    lines = []
    if device:
        lines.append(f'device = "{device}"\n')
    lines.append(f"[gestures]\nengage = {cfg.engage:g}\nleave_extra = {cfg.leave_extra:g}\nignore_top = {cfg.ignore_top:g}\n")
    for edge in (RIGHT, LEFT, BOTTOM):
        e = cfg.edges[edge]
        lines.append(f'[{edge}]\naction = "{e.action}"\nunits_per_pad = {e.units_per_pad:g}\nmargin = {e.margin:g}\nlock = {"true" if e.lock else "false"}\n')
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(lines))
    os.replace(tmp, path)  # atomic, so the daemon never reads a half-written file
