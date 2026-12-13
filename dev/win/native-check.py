"""Runs the Windows-only code paths for real, under Wine (or on a Windows PC): everything except actual touchpad data.

    wine python dev/win/native-check.py
"""
import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes as wt

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
    if not ok:
        failures.append(name)


from touchpadplus.win import autostart, instance, native, pointer, touchpad  # noqa: E402

api = native.api()
check("win32 api loads (user32, kernel32, hid)", all((api.user32, api.kernel32, api.hid)))

# one background copy at a time, and a way to stop it
claimed = instance.claim()
check("the first copy claims the instance", claimed is not None)
check("a second claim is refused", instance.claim() is None)
check("is_running sees the running copy", instance.is_running())
check("stop() signals the quit event", instance.stop())
api.kernel32.WaitForSingleObject.argtypes, api.kernel32.WaitForSingleObject.restype = [wt.HANDLE, ctypes.c_uint32], ctypes.c_uint32
check("the quit event is now set", api.kernel32.WaitForSingleObject(claimed[1], 0) == 0)

# the autostart entry in the registry
autostart.set_enabled(False)
check("autostart starts off", not autostart.is_enabled())
autostart.set_enabled(True)
check("autostart turns on", autostart.is_enabled())
import winreg  # noqa: E402
with winreg.OpenKey(winreg.HKEY_CURRENT_USER, autostart.RUN_KEY) as k:
    value = winreg.QueryValueEx(k, autostart.VALUE)[0]
check("the Run entry runs the background copy", value.endswith("--background"), value)
autostart.set_enabled(False)
check("autostart turns off again", not autostart.is_enabled())

# pinning the pointer
user32 = api.user32
user32.GetClipCursor.argtypes, user32.GetClipCursor.restype = [ctypes.POINTER(wt.RECT)], wt.BOOL
user32.SetCursorPos.argtypes, user32.SetCursorPos.restype = [ctypes.c_int, ctypes.c_int], wt.BOOL
user32.SetCursorPos(300, 200)
freeze = pointer.PointerFreeze()
freeze.hold()
box = wt.RECT()
user32.GetClipCursor(ctypes.byref(box))
check("hold() confines the cursor to one pixel", (box.right - box.left, box.bottom - box.top) == (1, 1),
      f"{box.left},{box.top},{box.right},{box.bottom}")
freeze.release()
user32.GetClipCursor(ctypes.byref(box))
check("release() frees it again", (box.right - box.left) > 1, f"{box.right - box.left} wide")

# the input window: it opens, registers for touchpad input, ticks, and ends when asked
ticks, result = [], {}
ev = api.kernel32.CreateEventW(None, True, False, "Local\\TouchPadPlusTest.Quit")


def loop():
    try:
        touchpad.RawTouchpad(lambda frame: None, lambda: ticks.append(1), tick_ms=100, quit_handle=ev).run()
        result["ended"] = True
    except Exception as e:
        result["error"] = repr(e)


t = threading.Thread(target=loop, daemon=True)
t.start()
time.sleep(1.5)
check("the input window ticks while it waits", len(ticks) >= 5, f"{len(ticks)} ticks in 1.5 s")
api.kernel32.SetEvent(ev)
t.join(5)
check("the input window ends when the quit event is set", result.get("ended") is True and not t.is_alive(),
      result.get("error", ""))

# listing touchpads must not crash even with none present
try:
    pads = native.list_touchpads()
    check("listing touchpads works (none expected here)", isinstance(pads, list), f"{len(pads)} found")
except Exception as e:
    check("listing touchpads works", False, repr(e))

from touchpadplus.win import doctor  # noqa: E402
results = doctor.run_checks()
check("every doctor check runs without crashing", not any("crashed" in r.detail for r in results),
      "; ".join(r.label + ": " + r.detail for r in results if "crashed" in r.detail))
print(doctor.render(results))

print()
print("ALL PASSED" if not failures else f"FAILED: {failures}")
sys.exit(1 if failures else 0)
