"""TouchPad+ settings: native GTK4 / libadwaita, follows the system theme and accent."""
from __future__ import annotations

import os
import shlex
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from . import config, glass, service  # noqa: E402
from .compat import MIN_ADW, MIN_GTK  # noqa: E402


class Unsupported(ImportError):
    """The installed GTK / libadwaita is too old for this window."""


for _name, _have, _need in (("GTK", (Gtk.get_major_version(), Gtk.get_minor_version()), MIN_GTK),
                            ("libadwaita", (Adw.get_major_version(), Adw.get_minor_version()), MIN_ADW)):
    if _have < _need:
        raise Unsupported(f"{_name} {_have[0]}.{_have[1]} is too old, {_need[0]}.{_need[1]} or newer is needed")
from .gestures import ACTIONS, BOTTOM, LEFT, RIGHT  # noqa: E402


# ---- widgets that newer libadwaita / GTK have and older ones lack ------------------------------------
def load_css(provider, text):
    """GTK 4.12 added load_from_string(); before that the CSS is passed as bytes."""
    if hasattr(provider, "load_from_string"):
        provider.load_from_string(text)
    else:
        provider.load_from_data(text.encode())


class LegacySwitchRow(Adw.ActionRow):
    """A row with a switch: what Adw.SwitchRow is, for libadwaita before 1.4."""

    active = GObject.Property(type=bool, default=False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.switch = switch
        self.add_suffix(switch)
        self.set_activatable_widget(switch)
        switch.bind_property("active", self, "active",
                             GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE)

    def get_active(self):
        return self.active

    def set_active(self, value):
        self.active = bool(value)


SwitchRow = Adw.SwitchRow if hasattr(Adw, "SwitchRow") else LegacySwitchRow  # Adw.SwitchRow: libadwaita 1.4


def toolbar_view(content, header):
    """The window's layout: a flat header bar over content that extends under it.

    Adw.ToolbarView is libadwaita 1.4; before that the header bar is simply overlaid on the content.
    """
    if hasattr(Adw, "ToolbarView"):
        view = Adw.ToolbarView(content=content, hexpand=True, vexpand=True)
        view.set_extend_content_to_top_edge(True)
        view.add_top_bar(header)
        return view
    overlay = Gtk.Overlay(child=content, hexpand=True, vexpand=True)
    header.set_valign(Gtk.Align.START)
    overlay.add_overlay(header)
    return overlay


LABELS = {"none": "Off", "volume": "Volume", "brightness": "Brightness", "seek": "Media seek"}
ICONS = {"none": "action-unavailable-symbolic", "volume": "audio-volume-high-symbolic",
         "brightness": "display-brightness-symbolic", "seek": "media-seek-forward-symbolic"}
EDGE_TITLE = {RIGHT: "Right edge", LEFT: "Left edge", BOTTOM: "Bottom edge"}
EDGE_HINT = {RIGHT: "Slide up or down", LEFT: "Slide up or down", BOTTOM: "Slide left or right"}
# action -> (what one full slide does, unit, min, max, step)
SENS = {"volume": ("Volume per full slide", "%", 10, 300, 5),
        "brightness": ("Brightness per full slide", "%", 10, 300, 5),
        "seek": ("Seek per full slide", "s", 20, 900, 10),
        "none": ("", "", 10, 300, 5)}
PROJECT = service.PROJECT
SETUP_CMD = f"sudo bash {shlex.quote(os.path.join(PROJECT, 'packaging', 'setup-system.sh'))}"

# Colors come from libadwaita's named palette, so light, dark and the system accent all work.
CSS = """
/* ---- type: one family, two weights; figures in the matching mono ---- */
window { font-family: "Ubuntu Sans", "Noto Sans", sans-serif; font-size: 14px; }
windowtitle .title { font-weight: 600; letter-spacing: 0.02em; }
preferencesgroup > box > box > label.heading, .heading { font-weight: 600; letter-spacing: 0.01em; }
row .title { font-weight: 500; }
row .subtitle { font-size: 12px; }
.numeric, button.zone .polarity { font-family: "Ubuntu Sans Mono", monospace; font-feature-settings: "tnum"; }

/* ---- the window itself is see-through; .glass-body is the tint that makes it glass ---- */
window.glass, window.glass.background { background-color: transparent; }
window.glass.csd { border-radius: 10px; }
window.glass.csd.maximized, window.glass.csd.fullscreen, window.glass.csd.tiled { border-radius: 0; }
.glass-body { background-image: linear-gradient(135deg, alpha(white, 0.10) 0%, alpha(white, 0) 45%);
              box-shadow: inset 0 0 0 1px alpha(@window_fg_color, 0.10), inset 0 1px 0 alpha(white, 0.20); }
headerbar.flat { background: transparent; box-shadow: none; border-color: transparent; }

/* ---- glass: translucent surface, hairline border, faint top highlight ---- */
list.boxed-list, .pad {
  border: 1px solid alpha(@window_fg_color, 0.12);
  box-shadow: inset 0 1px 0 alpha(white, 0.10), 0 10px 28px alpha(black, 0.12);
}
list.boxed-list > row { background-color: transparent; }
.pad { border-radius: 16px; }


button.zone { background: alpha(@window_fg_color, 0.06); border: 0 solid alpha(@window_fg_color, 0.16);
              border-radius: 0; box-shadow: none; padding: 0; min-height: 0; min-width: 0;
              color: alpha(@window_fg_color, 0.72);
              transition: background-color 150ms cubic-bezier(0.22, 1, 0.36, 1), color 150ms cubic-bezier(0.22, 1, 0.36, 1); }
button.zone:hover { background: alpha(@window_fg_color, 0.12); }
button.zone:checked { background: @accent_bg_color; color: @accent_fg_color; }
button.zone-right  { border-left-width: 1px; }
button.zone-left   { border-right-width: 1px; }
button.zone-bottom { border-top-width: 1px; }
button.zone-off { color: alpha(@window_fg_color, 0.40); }
button.zone-off:checked { background: alpha(@window_fg_color, 0.16); color: @window_fg_color; }

button.zone .polarity { font-family: monospace; font-size: 11px; font-weight: 500; opacity: 0; }
button.zone:checked .polarity { opacity: 0.9; }
button.zone-off:checked .polarity { opacity: 0; }

"""


def lock_ready():
    return os.access("/dev/uinput", os.W_OK)


class Diagram(Gtk.Overlay):
    """The touchpad, to scale. Each edge strip is a radio button; the selected one carries the accent.

    +/- mark which slide direction raises the value.
    """

    W, H = 312, 178  # 1343 : 767, the real pad's proportions

    def __init__(self, cfg, on_pick):
        super().__init__(css_classes=["pad"], halign=Gtk.Align.START)
        self.cfg, self.on_pick, self._quiet = cfg, on_pick, False
        self.set_overflow(Gtk.Overflow.HIDDEN)  # clips the strips to the rounded corners
        self.set_size_request(self.W, self.H)
        self.set_child(Gtk.Box())
        self.zones, self.icons = {}, {}
        first = None
        for edge, ha, va, vertical in ((LEFT, Gtk.Align.START, Gtk.Align.FILL, True),
                                       (RIGHT, Gtk.Align.END, Gtk.Align.FILL, True),
                                       (BOTTOM, Gtk.Align.FILL, Gtk.Align.END, False)):
            btn = Gtk.ToggleButton(halign=ha, valign=va, css_classes=["zone", f"zone-{edge}"],
                                   tooltip_text=EDGE_TITLE[edge])
            btn.update_property([Gtk.AccessibleProperty.LABEL], [EDGE_TITLE[edge]])
            icon = Gtk.Image(pixel_size=16)
            plus = Gtk.Label(label="+", css_classes=["polarity"])
            minus = Gtk.Label(label="−", css_classes=["polarity"])
            bar = Gtk.CenterBox(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL)
            bar.set_start_widget(plus if vertical else minus)  # up = more, right = forward
            bar.set_center_widget(icon)
            bar.set_end_widget(minus if vertical else plus)
            btn.set_child(bar)
            if first is None:
                first = btn
            else:
                btn.set_group(first)
            btn.connect("toggled", self._toggled, edge)
            self.add_overlay(btn)
            self.zones[edge], self.icons[edge] = btn, icon
        self.update()

    def _toggled(self, btn, edge):
        if btn.get_active() and not self._quiet:
            self.on_pick(edge)

    def select(self, edge):
        self._quiet = True
        self.zones[edge].set_active(True)
        self._quiet = False

    def update(self):
        for edge, z in self.zones.items():
            ec = self.cfg.edges[edge]
            size = max(28, round((self.H if edge == BOTTOM else self.W) * ec.margin))
            z.set_size_request(-1 if edge == BOTTOM else size, size if edge == BOTTOM else -1)
            if ec.action == "none":
                z.add_css_class("zone-off")
            else:
                z.remove_css_class("zone-off")
            self.icons[edge].set_from_icon_name(ICONS[ec.action])


class SliderRow(Adw.ActionRow):
    def __init__(self, title, on_change):
        super().__init__(title=title)
        self._quiet, self._on_change, self.unit = False, on_change, ""
        self.scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        self.scale.set_size_request(150, -1)
        self.scale.set_valign(Gtk.Align.CENTER)
        self.scale.set_draw_value(False)
        self.scale.connect("value-changed", self._changed)
        self.value = Gtk.Label(width_chars=5, xalign=1.0, css_classes=["numeric", "dim-label"])
        self.add_suffix(self.scale)
        self.add_suffix(self.value)

    def configure(self, subtitle, lo, hi, step, value, unit):
        self._quiet, self.unit = True, unit
        self.set_subtitle(subtitle)
        self.scale.set_range(lo, hi)
        self.scale.set_increments(step, step * 2)
        self.scale.set_value(value)
        self.value.set_label(f"{value:.0f} {unit}".strip())
        self._quiet = False

    def _changed(self, scale):
        v = scale.get_value()
        self.value.set_label(f"{v:.0f} {self.unit}".strip())
        if not self._quiet:
            self._on_change(v)


class EdgeGroup(Adw.PreferencesGroup):
    def __init__(self, cfg, on_change):
        super().__init__()
        self.cfg, self.on_change, self.edge, self._loading = cfg, on_change, RIGHT, False
        self.action = Adw.ComboRow(title="Action", model=Gtk.StringList.new([LABELS[a] for a in ACTIONS]))
        self.action.connect("notify::selected", self._set_action)
        self.sens = SliderRow("Sensitivity", self._set_sens)
        self.zone = SliderRow("Edge width", self._set_zone)
        self.lock = SwitchRow(title="Freeze pointer", subtitle="Keep the cursor still while sliding on this edge")
        self.lock.connect("notify::active", self._set_lock)
        for row in (self.action, self.sens, self.zone, self.lock):
            self.add(row)
        self.load(RIGHT)

    def load(self, edge):
        self._loading, self.edge = True, edge
        ec = self.cfg.edges[edge]
        self.set_title(EDGE_TITLE[edge])
        self.set_description(EDGE_HINT[edge])
        self.action.set_selected(ACTIONS.index(ec.action))
        self._configure_sens()
        self.zone.configure("Where a slide can start", 2, 30, 1, round(ec.margin * 100), "%")
        self.lock.set_active(ec.lock)
        self._enable(ec.action != "none")
        self._loading = False

    def _configure_sens(self):
        ec = self.cfg.edges[self.edge]
        subtitle, unit, lo, hi, step = SENS[ec.action]
        self.sens.configure(subtitle, lo, hi, step, min(hi, max(lo, ec.units_per_pad)), unit)

    def _enable(self, on):
        for row in (self.sens, self.zone, self.lock):
            row.set_sensitive(on)

    def _set_action(self, row, _p):
        if self._loading:
            return
        ec = self.cfg.edges[self.edge]
        ec.action = ACTIONS[row.get_selected()]
        self._configure_sens()
        ec.units_per_pad = self.sens.scale.get_value()
        self._enable(ec.action != "none")
        self.on_change()

    def _set_sens(self, v):
        if not self._loading:
            self.cfg.edges[self.edge].units_per_pad = v
            self.on_change()

    def _set_zone(self, v):
        if not self._loading:
            self.cfg.edges[self.edge].margin = v / 100
            self.on_change()

    def _set_lock(self, row, _p):
        if not self._loading:
            self.cfg.edges[self.edge].lock = row.get_active()
            self.on_change()


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="TouchPad+", default_width=880, default_height=600)
        self.cfg, self.device = config.load()
        self.gui = glass.load_settings()
        self._save_id = self._gui_save_id = 0
        self._glass_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self._glass_provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)

        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, valign=Gtk.Align.START)
        self.diagram = Diagram(self.cfg, self.pick)
        left.append(self.diagram)
        left.append(self._general_group())

        self.edge_group = EdgeGroup(self.cfg, self.changed)
        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24, hexpand=True, valign=Gtk.Align.START)
        right.append(self.edge_group)
        right.append(self._appearance_group())

        body = Gtk.Box(spacing=32, margin_top=56, margin_bottom=24, margin_start=24, margin_end=24)
        body.append(left)
        body.append(right)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      child=Adw.Clamp(maximum_size=900, child=body))

        self.toasts = Adw.ToastOverlay(child=scroller)
        view = toolbar_view(self.toasts, Adw.HeaderBar(css_classes=["flat"]))
        tint = Gtk.Box(css_classes=["glass-body"])
        tint.append(view)
        self.add_css_class("glass")  # makes the window itself see-through
        self.set_content(tint)
        self.set_size_request(780, 440)  # the two-column layout needs this much
        self.connect("close-request", self._on_close)
        self.diagram.select(RIGHT)
        self.refresh()
        self._watch_extension()

    def _general_group(self):
        group = Adw.PreferencesGroup(title="General")
        self.service = SwitchRow(title="Run in the background")
        self.service.set_active(self._service_active())
        self._service_handler = self.service.connect("notify::active", self.on_service_toggle)
        self.lock_row = Adw.ActionRow(title="Pointer lock")
        self.copy_btn = Gtk.Button(label="Copy command", valign=Gtk.Align.CENTER, css_classes=["flat"])
        self.copy_btn.connect("clicked", self.on_copy)
        self.lock_row.add_suffix(self.copy_btn)
        group.add(self.service)
        group.add(self.lock_row)
        return group

    def _appearance_group(self):
        group = Adw.PreferencesGroup(title="Appearance")
        self.trans_row = SliderRow("Transparency", self._set_transparency)
        self.blur_strength_row = SliderRow("Blur", self._set_blur)
        self.blur_row = Adw.ActionRow(title="Backdrop blur")
        self.blur_btn = Gtk.Button(label="Install", valign=Gtk.Align.CENTER, css_classes=["suggested-action"])
        self.blur_btn.connect("clicked", self.on_install_blur)
        self.blur_row.add_suffix(self.blur_btn)
        t, b = self.gui["transparency"], self.gui["blur"]
        self._transparency = glass.DEFAULT_TRANSPARENCY if t is None else t
        self._blur = glass.DEFAULT_BLUR if b is None else b
        self.trans_row.configure("How much of the desktop shows through", 0, 100, 1, self._transparency, "%")
        self.blur_strength_row.configure("How frosted the glass is", 0, glass.MAX_BLUR, 1, self._blur, "px")
        for row in (self.trans_row, self.blur_strength_row, self.blur_row):
            group.add(row)
        return group

    # -- state ---------------------------------------------------------------
    def pick(self, edge):
        self.edge_group.load(edge)

    def changed(self):
        self.diagram.update()
        self._schedule_save()

    def refresh(self):
        self.service.set_subtitle("Running" if self._service_active() else "Stopped")
        ready = lock_ready()
        self.lock_row.set_subtitle("Ready" if ready else "Needs a one-time setup")
        self.copy_btn.set_visible(not ready)
        self.blur = glass.blur_state()
        active = self.blur == "active"
        for row in (self.trans_row, self.blur_strength_row):
            row.set_sensitive(active)
        self._apply_glass()
        self.blur_row.set_subtitle({
            "active": "On. The desktop behind this window is blurred",
            "off": "Installed but turned off in Extensions",
            "error": "Failed to load. See the Extensions app",
            "outdated": "Not made for this version of GNOME yet",
            "pending": "Installed. Log out and back in to turn it on",
            "missing": "Needs a small GNOME Shell extension, GNOME can't blur behind apps by itself",
            "unsupported": "Only on GNOME, and only on versions the extension was made for",
        }[self.blur])
        self.blur_btn.set_visible(self.blur == "missing")

    def _watch_extension(self):
        """Refresh when the Shell enables or disables the blur extension, so the window never turns unreadable."""
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            # The Shell emits this itself; the Extensions service that GetExtensionInfo goes through only
            # re-emits it while its on-demand process happens to be running.
            self._sub = (bus, bus.signal_subscribe(
                "org.gnome.Shell", "org.gnome.Shell.Extensions", "ExtensionStateChanged",
                "/org/gnome/Shell", None, Gio.DBusSignalFlags.NONE, self._on_extension_state))
        except GLib.Error:
            self._sub = None

    def _on_extension_state(self, _bus, _sender, _path, _iface, _signal, params):
        if params.unpack()[0] == glass.EXT_UUID:
            GLib.idle_add(self.refresh)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=text))

    def _service_active(self):
        return service.is_active()

    def _apply_glass(self):
        # Without the blur extension a see-through window is unreadable, so it stays solid.
        eff = glass.effective_transparency(self._transparency, getattr(self, "blur", "missing") == "active")
        load_css(self._glass_provider, glass.glass_css(eff))

    def _set_transparency(self, v):
        self._transparency = int(v)
        self._apply_glass()
        self._schedule_gui_save()

    def _set_blur(self, v):
        self._blur = int(v)  # the Shell extension watches the file and updates the blur live
        self._schedule_gui_save()

    def _schedule_gui_save(self):
        if self._gui_save_id:
            GLib.source_remove(self._gui_save_id)
        self._gui_save_id = GLib.timeout_add(250, self._save_gui)

    def _save_gui(self):
        self._gui_save_id = 0
        self.gui.update(transparency=self._transparency, blur=self._blur)
        try:
            glass.save_settings(self.gui)
        except OSError as e:
            self.toast(f"Could not save: {e}")
        return False

    # Changes apply as you make them: save shortly after the last edit; the service reloads live.
    def _schedule_save(self):
        if self._save_id:
            GLib.source_remove(self._save_id)
        self._save_id = GLib.timeout_add(400, self._save)

    def _save(self):
        self._save_id = 0
        try:
            config.save(self.cfg, self.device)
        except OSError as e:
            self.toast(f"Could not save settings: {e}")
        return False

    def _on_close(self, *_):
        if self._save_id:
            GLib.source_remove(self._save_id)
            self._save()
        if self._gui_save_id:
            GLib.source_remove(self._gui_save_id)
            self._save_gui()
        return False

    def on_install_blur(self, _btn):
        err = glass.install_extension()
        self.toast(f"Could not install: {err}" if err else "Installed. Log out and back in to turn it on.")
        self.refresh()

    def on_copy(self, _btn):
        Gdk.Display.get_default().get_clipboard().set(SETUP_CMD)
        self.toast("Copied. Paste it in a terminal.")

    def on_service_toggle(self, row, _p):
        err = service.enable(sys.executable, PROJECT) if row.get_active() else service.disable()
        if err:
            self.toast(f"Could not change the service: {err}")
            row.handler_block(self._service_handler)
            row.set_active(self._service_active())
            row.handler_unblock(self._service_handler)
        self.refresh()


class App(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.touchpadplus")

    def do_startup(self):
        Adw.Application.do_startup(self)
        prov = Gtk.CssProvider()
        load_css(prov, CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), prov,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        (self.props.active_window or Window(self)).present()


def main():
    return App().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
