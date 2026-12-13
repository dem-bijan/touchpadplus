"""The settings window on Windows: Tk with the Windows 11 look (Sun Valley theme, light or dark like the system).

Changes are saved as you make them; the background copy notices within a second. Everything that touches Windows goes
through a backend object, so the window itself can be tested anywhere.
"""
from __future__ import annotations

import sys
import tkinter as tk
from tkinter import ttk

from .. import __version__, config
from ..gestures import ACTIONS, BOTTOM, LEFT, RIGHT

LABELS = {"none": "Off", "volume": "Volume", "brightness": "Brightness", "seek": "Media seek"}
EDGE_TITLE = {RIGHT: "Right edge", LEFT: "Left edge", BOTTOM: "Bottom edge"}
EDGE_HINT = {RIGHT: "Slide up or down", LEFT: "Slide up or down", BOTTOM: "Slide left or right"}
# action -> (what one full slide does, unit, min, max, step)
SENS = {"volume": ("Volume per full slide", "%", 10, 300, 5),
        "brightness": ("Brightness per full slide", "%", 10, 300, 5),
        "seek": ("Seek per full slide", "s", 20, 900, 10),
        "none": ("Sensitivity", "", 10, 300, 5)}
FONT = ("Segoe UI Variable Text", "Segoe UI")


def system_is_dark():
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


class Slider(ttk.Frame):
    """A label, a slider and its value, snapping to a step."""

    def __init__(self, parent, on_change):
        super().__init__(parent)
        self.on_change, self.step, self.unit, self.quiet = on_change, 1, "", False
        self.title = ttk.Label(self)
        self.title.grid(row=0, column=0, sticky="w")
        self.value = ttk.Label(self, width=7, anchor="e")
        self.value.grid(row=0, column=1, sticky="e")
        self.var = tk.DoubleVar()
        self.scale = ttk.Scale(self, variable=self.var, command=self._moved)
        self.scale.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.columnconfigure(0, weight=1)

    def configure_range(self, title, lo, hi, step, value, unit):
        self.quiet, self.step, self.unit = True, step, unit
        self.title.configure(text=title)
        self.scale.configure(from_=lo, to=hi)
        self.var.set(value)
        self.value.configure(text=f"{round(value)}{unit}")
        self.quiet = False

    def get(self):
        return self.var.get()

    def _moved(self, raw):
        v = round(float(raw) / self.step) * self.step
        self.var.set(v)
        self.value.configure(text=f"{round(v)}{self.unit}")
        if not self.quiet:
            self.on_change(v)

    def enable(self, on):
        self.scale.state(["!disabled"] if on else ["disabled"])


class EdgeTab(ttk.Frame):
    def __init__(self, parent, edge, cfg, on_change):
        super().__init__(parent, padding=(20, 16))
        self.edge, self.cfg, self.on_change, self.loading = edge, cfg, on_change, True
        ttk.Label(self, text=EDGE_HINT[edge], style="Hint.TLabel").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(self, text="Action").grid(row=1, column=0, sticky="w", pady=(16, 0))
        self.action = ttk.Combobox(self, state="readonly", width=16, values=[LABELS[a] for a in ACTIONS])
        self.action.grid(row=1, column=1, sticky="e", pady=(16, 0))
        self.action.bind("<<ComboboxSelected>>", self._set_action)
        self.sens = Slider(self, self._set_sens)
        self.sens.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(20, 0))
        self.zone = Slider(self, self._set_zone)
        self.zone.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(20, 0))
        self.lock_var = tk.BooleanVar()
        self.lock = ttk.Checkbutton(self, text="Freeze the pointer while sliding", variable=self.lock_var,
                                    command=self._set_lock)
        self.lock.grid(row=4, column=0, columnspan=2, sticky="w", pady=(20, 0))
        self.columnconfigure(0, weight=1)
        self.load()

    def load(self):
        self.loading = True
        ec = self.cfg.edges[self.edge]
        self.action.current(ACTIONS.index(ec.action))
        self._configure_sens()
        self.zone.configure_range("Edge width", 2, 30, 1, round(ec.margin * 100), "%")
        self.lock_var.set(ec.lock)
        self._enable(ec.action != "none")
        self.loading = False

    def _configure_sens(self):
        ec = self.cfg.edges[self.edge]
        title, unit, lo, hi, step = SENS[ec.action]
        self.sens.configure_range(title, lo, hi, step, min(hi, max(lo, ec.units_per_pad)), unit)

    def _enable(self, on):
        self.sens.enable(on)
        self.zone.enable(on)
        self.lock.state(["!disabled"] if on else ["disabled"])

    def _set_action(self, _event):
        ec = self.cfg.edges[self.edge]
        ec.action = ACTIONS[self.action.current()]
        self._configure_sens()
        ec.units_per_pad = self.sens.get()
        self._enable(ec.action != "none")
        self.on_change()

    def _set_sens(self, v):
        self.cfg.edges[self.edge].units_per_pad = v
        self.on_change()

    def _set_zone(self, v):
        self.cfg.edges[self.edge].margin = v / 100
        self.on_change()

    def _set_lock(self):
        self.cfg.edges[self.edge].lock = self.lock_var.get()
        self.on_change()


class SettingsApp:
    def __init__(self, root, backend, path=None):
        self.root, self.backend, self.path = root, backend, path or config.DEFAULT_PATH
        self.cfg, self.device = config.load(self.path)
        root.title("TouchPad+")
        root.minsize(500, 0)
        self._style()
        box = ttk.Frame(root, padding=(24, 22, 24, 20))
        box.pack(fill="both", expand=True)

        ttk.Label(box, text="TouchPad+", style="Title.TLabel").pack(anchor="w")
        self.status = ttk.Label(box, style="Hint.TLabel")
        self.status.pack(anchor="w", pady=(2, 16))

        tabs = ttk.Notebook(box)
        tabs.pack(fill="x")
        self.tabs = {}
        for edge in (RIGHT, LEFT, BOTTOM):
            self.tabs[edge] = EdgeTab(tabs, edge, self.cfg, self.save)
            tabs.add(self.tabs[edge], text=EDGE_TITLE[edge])

        foot = ttk.Frame(box)
        foot.pack(fill="x", pady=(18, 0))
        self.bg_var = tk.BooleanVar(value=self.backend.running())
        self.bg = ttk.Checkbutton(foot, text="Run in the background", style="Switch.TCheckbutton",
                                  variable=self.bg_var, command=self._toggle_background)
        self.bg.pack(anchor="w")
        ttk.Label(foot, text="Starts when you sign in to Windows.",
                  style="Hint.TLabel").pack(anchor="w", pady=(4, 0))
        ttk.Label(foot, text=f"Version {__version__}", style="Hint.TLabel").pack(anchor="w", pady=(14, 0))
        self.refresh()

    def _style(self):
        dark = system_is_dark()
        try:
            import sv_ttk
            sv_ttk.set_theme("dark" if dark else "light")
        except ImportError:
            pass   # the plain Tk theme still works
        from tkinter import font
        family = next((f for f in FONT if f in font.families()), font.nametofont("TkDefaultFont").actual("family"))
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            font.nametofont(name).configure(family=family, size=10)
        style = ttk.Style()
        style.configure("Title.TLabel", font=(family, 20, "bold"))
        style.configure("Hint.TLabel", foreground="#9a9a9a" if dark else "#5f5f5f")
        self.dark = dark

    def save(self):
        try:
            config.save(self.cfg, self.device, self.path)
        except OSError as e:
            self.status.configure(text=f"Could not save the settings: {e}")

    def _toggle_background(self):
        on = self.bg_var.get()
        self.backend.set_background(on)
        self.root.after(900, self.refresh)

    def refresh(self):
        running = self.backend.running()
        pad = self.backend.touchpad_name()
        self.bg_var.set(running)
        where = f"  ·  {pad}" if pad else "  ·  no Precision Touchpad found"
        self.status.configure(text=("Running" if running else "Not running") + where)
        self.root.after(2000, self.refresh)


def main():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)   # sharp text on high-resolution screens
        except (AttributeError, OSError):
            pass
    from .backend import WindowsBackend
    root = tk.Tk()
    app = SettingsApp(root, WindowsBackend())
    if sys.platform == "win32":
        _dark_title_bar(root, app.dark)
    root.mainloop()
    return 0


def _dark_title_bar(root, dark):
    import ctypes
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass
