import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk
stops = ["#ff3b57", "#ffc531", "#27d6a0", "#2f6bff", "#b25cff"]
bands = ", ".join(f"{c} {i*48}px, {c} {(i+1)*48}px" for i, c in enumerate(stops))
CSS = f""".stripes {{ background-image: linear-gradient(100deg, {bands}, {stops[0]} 240px); }}
.big {{ font-size: 56px; font-weight: 800; color: white; }}
.mono {{ font-family: monospace; font-size: 20px; color: #000; background: #fff; padding: 4px 8px; }}""".encode()
def on_activate(app):
    prov = Gtk.CssProvider(); prov.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov, 800)
    win = Gtk.ApplicationWindow(application=app, title="Backdrop", default_width=1280, default_height=800)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, homogeneous=True)
    for i in range(8):
        row = Gtk.Box(spacing=24, css_classes=["stripes"], homogeneous=False)
        row.append(Gtk.Label(label="SHARP BACKDROP %d" % i, css_classes=["big"]))
        row.append(Gtk.Label(label="the quick brown fox jumps over the lazy dog 0123456789", css_classes=["mono"], valign=Gtk.Align.CENTER))
        box.append(row)
    win.set_child(box); win.maximize(); win.present()
app = Gtk.Application(application_id="test.backdrop"); app.connect("activate", on_activate); app.run([])
