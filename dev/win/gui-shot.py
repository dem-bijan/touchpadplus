"""Opens the Windows settings window with a fake backend, changes things like a user would, checks what was saved and
takes screenshots. Run under Wine or on Windows:  wine python dev/win/gui-shot.py OUTDIR [dark]"""
import os
import sys
import tempfile
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from PIL import ImageGrab  # noqa: E402

from touchpadplus import config  # noqa: E402
from touchpadplus.win import gui  # noqa: E402

out = sys.argv[1]
dark = "dark" in sys.argv[2:]
gui.system_is_dark = lambda: dark


class Fake:
    def __init__(self):
        self.on, self.calls = True, []

    def running(self):
        return self.on

    def set_background(self, on):
        self.on = on
        self.calls.append(on)

    def touchpad_name(self):
        return "touchpad 06CB:CE26"


def settle(root, n=15):
    for _ in range(n):
        root.update()
        root.update_idletasks()


def shot(root, name):
    settle(root)
    x, y, w, h = root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()
    ImageGrab.grab(bbox=(x - 8, y - 40, x + w + 8, y + h + 8)).save(os.path.join(out, name))


path = os.path.join(tempfile.mkdtemp(), "config.toml")
root = tk.Tk()
backend = Fake()
app = gui.SettingsApp(root, backend, path)
root.geometry("+120+80")
settle(root)
problems = []


def expect(name, ok):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok:
        problems.append(name)


tab = app.tabs["right"]
shot(root, f"win-right-{'dark' if dark else 'light'}.png")

tab.action.current(3)                                    # media seek on the right edge
tab.action.event_generate("<<ComboboxSelected>>")
settle(root)
saved = config.load(path)[0].edges["right"]
expect("choosing an action is saved at once", saved.action == "seek")
expect("the sensitivity range follows the action (seconds for seek)", tab.sens.unit == "s" and saved.units_per_pad >= 20)

tab.zone.scale.set(12)
settle(root)
expect("the edge width slider is saved as a fraction", abs(config.load(path)[0].edges["right"].margin - 0.12) < 1e-9)

tab.lock.invoke()
settle(root)
expect("the freeze checkbox is saved", config.load(path)[0].edges["right"].lock is False)

tab.action.current(0)                                    # off
tab.action.event_generate("<<ComboboxSelected>>")
settle(root)
expect("an edge set to Off disables its sliders", "disabled" in tab.sens.scale.state())

app.bg.invoke()
settle(root)
expect("the background switch asks the backend to stop it", backend.calls == [False])

app.tabs["right"].action.current(1)
app.tabs["right"].action.event_generate("<<ComboboxSelected>>")
notebook = app.tabs["bottom"].master
notebook.select(app.tabs["bottom"])
settle(root)
shot(root, f"win-bottom-{'dark' if dark else 'light'}.png")
root.destroy()
print("ALL PASSED" if not problems else f"FAILED: {problems}")
sys.exit(1 if problems else 0)
