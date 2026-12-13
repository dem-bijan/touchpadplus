"""Starts the INSTALLED settings window under a virtual display, drives it a little, and saves a screenshot.

    python3 gui_smoke.py OUT.png
"""
import os
import sys

sys.path.insert(0, os.path.expanduser("~/.local/share/touchpadplus"))

from touchpadplus import compat  # noqa: E402

compat.sanitize_snap_env()

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from touchpadplus import config, glass, gui  # noqa: E402

out = sys.argv[1]
app = gui.App()
app.set_application_id("io.github.touchpadplus.smoke")  # never collide with a real instance
failures = []


def step_functional():
    win = app.props.active_window
    g = win.edge_group
    win.diagram.zones["bottom"].set_active(True)
    g.action.set_selected(gui.ACTIONS.index("volume"))
    g.sens.scale.set_value(55)
    win.trans_row.scale.set_value(70)
    win.blur_strength_row.scale.set_value(30)
    GLib.timeout_add(900, step_verify)
    return False


def step_verify():
    cfg, _ = config.load()
    ok = (cfg.edges["bottom"].action, cfg.edges["bottom"].units_per_pad) == ("volume", 55.0)
    ok = ok and glass.load_settings() == {"transparency": 70, "blur": 30}
    print("GUI-FUNC-OK" if ok else "GUI-FUNC-FAILED", flush=True)
    GLib.timeout_add(100, grab)
    return False


def xwd_to_png(src, dst):
    """Old PyGObject cannot hand a render node to the renderer, so read the virtual X server's framebuffer instead."""
    import struct

    from gi.repository import GdkPixbuf
    with open(src, "rb") as f:
        raw = f.read()
    hdr = struct.unpack(">25I", raw[:100])
    header_size, width, height, bpl, ncolors = hdr[0], hdr[4], hdr[5], hdr[12], hdr[19]
    pixels = bytearray()
    start = header_size + ncolors * 12
    for y in range(height):
        row = raw[start + y * bpl:start + y * bpl + width * 4]
        pixels += bytes(v for i in range(0, len(row), 4) for v in (row[i + 2], row[i + 1], row[i]))  # BGRX -> RGB
    GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(pixels)), GdkPixbuf.Colorspace.RGB, False, 8,
                                    width, height, width * 3).savev(dst, "png", [], [])


def take_screenshot(win):
    try:
        w, h = win.get_width(), win.get_height()
        snap = Gtk.Snapshot()
        Gtk.WidgetPaintable.new(win).snapshot(snap, w, h)
        win.get_native().get_renderer().render_texture(snap.to_node(), None).save_to_png(out)
        return os.path.exists(out)
    except TypeError:  # PyGObject 3.42 (Ubuntu 22.04)
        fb = os.environ.get("XVFB_FBDIR")
        if fb and os.path.exists(os.path.join(fb, "Xvfb_screen0")):
            xwd_to_png(os.path.join(fb, "Xvfb_screen0"), out)
            return os.path.exists(out)
        return False


def grab():
    win = app.props.active_window
    try:
        saved = take_screenshot(win)
        note = "screenshot saved" if saved else "screenshot NOT SAVED"
    except Exception as e:  # the check is about the window starting, so a failed screenshot must not hang the run
        note = f"screenshot failed: {type(e).__name__}: {e}"
    print("GUI-OK", f"GTK {Gtk.get_major_version()}.{Gtk.get_minor_version()}",
          f"libadwaita {Adw.get_major_version()}.{Adw.get_minor_version()}",
          f"{win.get_width()}x{win.get_height()}", note, flush=True)
    app.quit()
    return False


app.connect("activate", lambda a: GLib.timeout_add(1500, step_functional))
sys.exit(app.run([]))
