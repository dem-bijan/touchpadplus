# How TouchPad+ works

This is a tour of the code for anyone who wants to understand it, fix it or port it. The Linux version is about 2,000
lines of Python with no third-party dependencies for the daemon (the settings window needs PyGObject, GTK 4 and
libadwaita); [the Windows version](#the-windows-version-touchpadpluswin) reuses its core.

## The big picture

```
 touchpad ──► /dev/input/eventN ──► device.py ──► daemon.py ──► gestures.py ──► actions.py ──► volume / brightness / media
 (kernel evdev)                     touch slots    event loop    "is this an      worker thread   wpctl, pactl, GNOME power
                                                       │         edge slide?"                    service, logind, MPRIS
                                                       ▼
                                                 passthrough.py ──► virtual touchpad ──► the desktop
                                                 (pointer lock: everything that is not an edge slide)
```

1. The kernel exposes the touchpad as an evdev device. `device.py` reads it directly (no libraries, only `struct` and
   `fcntl`), keeps track of the fingers currently down ("slots") and flags palms the kernel reports.
2. `daemon.py` is the event loop. For each report from the touchpad it asks the gesture engine what to do.
3. `gestures.py` is a pure state machine: positions in, decisions out. It has no I/O, which is why it has the most
   thorough tests.
4. `actions.py` turns a decision ("volume, +3 units") into the real thing, on a worker thread so a slow command never
   delays the next touch.
5. `passthrough.py` implements the pointer lock.

## Why read the touchpad directly

On Wayland a program cannot watch the pointer or the touchpad of the desktop session; that is by design. The kernel's
evdev interface sits below the desktop, so a program that is allowed to open the device can see the raw touches whatever
display server runs above it. The price is that the program needs permission to open `/dev/input/eventN`, which the
installer arranges with a udev rule (see [packaging/README.md](../packaging/README.md)).

## Recognising an edge slide (`gestures.py`)

Coordinates are normalised to 0 to 1 using the device's reported range, so the same settings work on any touchpad.

- A touch that begins within an edge's margin (6% of the pad by default) is a candidate for that edge. In a corner both
  edges are candidates, and the slide goes to the one whose direction the finger then follows.
- After the finger has travelled `engage` (1.5% of the pad) along the edge, the slide locks to that edge.
- Once locked, travel along the edge accumulates into units: sliding the whole length of the pad changes the value by
  `units_per_pad`. Fractions are carried between frames so slow slides are not lost to rounding.
  Up and right are positive: sliding up on the right edge raises the volume.
- Drifting further than `leave_extra` past the margin, or putting down a second finger, cancels the slide, and that touch
  is not retried until the finger lifts. A touch that starts anywhere else on the pad is left alone: normal pointer use.
- Palms never reach the engine: the kernel flags them (`MT_TOOL_PALM`) and `device.py` drops them.

All of these numbers are in `config.toml` ([`config.example.toml`](../config.example.toml)).

## Pointer lock (`passthrough.py`)

Without it, sliding along the edge would also move the cursor and click things, because the desktop sees the same touches.
With it:

1. The daemon takes exclusive access to the real touchpad (`EVIOCGRAB`), so the desktop no longer receives its events.
2. It creates a virtual touchpad through `/dev/uinput` that copies the real one: same axes, buttons, properties and
   bus/vendor/product ID, so the desktop treats it as the same device.
3. Every report is forwarded to the virtual touchpad unchanged, except touches that belong to an edge slide, which are
   held back. The tool and touch-count buttons (`BTN_TOUCH`, `BTN_TOOL_*`) are recomputed from the fingers that are
   forwarded, so held-back fingers do not confuse tap and scroll detection.
4. A touch on a locked edge that ends in under a quarter of a second without becoming a slide is replayed as a normal tap,
   so tapping near an edge still works. A physical click releases the touch back to the pointer.

If the daemon dies for any reason, the kernel releases the grab and removes the virtual device: the real touchpad is never
left dead. If `/dev/uinput` is not accessible the daemon logs a warning and runs without the lock (gestures still work,
the cursor also moves).

## Actions (`actions.py`)

Each action is a chain of methods tried in order; the first that works is used, so the same code works across desktops.

| Action | Tried in order |
| --- | --- |
| Volume | `wpctl` (PipeWire/WirePlumber), then `pactl` (PulseAudio and PipeWire's pulse layer) |
| Brightness | GNOME's power service over D-Bus, then systemd-logind's `SetBrightness` on the backlight (any systemd desktop, no root), then `brightnessctl` |
| Seek | MPRIS over D-Bus |

Seek asks the session bus for every `org.mpris.MediaPlayer2.*` name and seeks only the players whose `PlaybackStatus` is
`Playing`; with nothing playing the slide does nothing. Browsers publish MPRIS per media tab, which is why a video in a
browser can be seeked from the touchpad.

Bursts are coalesced per action: if five +1 steps arrive while the worker is busy, it runs one +5.

## Configuration (`config.py`)

`~/.config/touchpadplus/config.toml`, written atomically by the settings window. The daemon checks the file's modification
time once a second while running and reloads it when it changes; opening or closing the pointer lock to match happens
only while no finger is down. Python 3.11 has a TOML reader in the standard library; for older Pythons `compat.py` carries
a small parser for the subset of TOML this project uses, so no dependency is needed.

## Settings window (`gui.py`)

GTK 4 and libadwaita through PyGObject, following the system theme and accent colour. It must run from GTK 4.6 and
libadwaita 1.1 (Ubuntu 22.04), but newer widgets are nicer, so `gui.py` uses them when they exist (`Adw.SwitchRow`,
`Adw.ToolbarView`, newer CSS loading) and small stand-ins when they do not. The minimum versions are defined once, in
`compat.py`, and used by the window, `touchpadplus doctor` and the installer.

## The glass window and the GNOME Shell extension (`glass.py`, `gnome-extension/`)

The window is transparent, but a transparent window only looks good when what shows through it is blurred, and no desktop
lets an ordinary app blur what is behind it. GNOME's compositor can: `gnome-extension/touchpadplus-glass@touchpadplus`
adds a `Shell.BlurEffect` behind the TouchPad+ window and nothing else. The settings window talks to it through
`~/.config/touchpadplus/gui.toml` (transparency and blur strength) and asks the Shell itself whether it is loaded.
Without the extension the window is solid. Nothing else in the project depends on it.

## The Windows version (`touchpadplus/win/`)

The gesture engine, the settings file and the action dispatcher are shared. Everything that talks to the operating system
is separate, and `touchpadplus/win/` has a counterpart for each Linux piece:

| Linux | Windows |
| --- | --- |
| `device.py`: evdev | `touchpad.py` and `native.py`: Raw Input, registered for HID usage page 0x0D, usage 0x05 (touchpads) |
| `daemon.py` event loop | `background.py`: a hidden message-only window and its message loop |
| `passthrough.py`: grab and re-emit through uinput | `pointer.py`: confine the cursor to one pixel while a slide is held |
| `actions.py` backends | `actions.py`: volume keys, display WMI, the media session service |
| systemd user service | a value in the user's Run key, one background copy enforced by a named mutex |
| `gui.py`: GTK 4, libadwaita | `gui.py`: Tk with the Sun Valley (Windows 11) theme |
| `install.sh` | PyInstaller and an Inno Setup installer, `packaging/windows/` |

**Reading the touchpad.** A Windows Precision Touchpad is an HID device that sends one report per scan. Raw Input delivers
a copy of each report to the hidden window even while another program has focus, and `hid.dll` decodes it against the
device's own report layout (`native.PtpReader`). `ptp.Decoder` then turns reports into frames of normalised touches. It
handles the "hybrid" mode in which a scan is split over several reports, and it drops contacts the touchpad flags as a
palm. It is pure logic, so the tests drive it with simulated reports; only `PtpReader` needs Windows.

**Freezing the pointer.** Windows has no equivalent of grabbing a device and re-emitting its events, so the cursor is
confined to its current pixel with `ClipCursor` for as long as a slide is held. The hold ends when the finger lifts, when
the touchpad has been quiet for a second, after 20 seconds at most, when the program exits, and at the next start in case
a previous copy was force-quit.

**Actions.** Volume presses the volume keys (so Windows shows its own pop-up). Brightness reads and sets the display
through WMI, in PowerShell. Seek asks the system media transport controls, the service behind the lock-screen media
controls, to move every session that is playing, also in PowerShell. Running these as a separate PowerShell process keeps
a slow or failing call away from the input loop; bursts are coalesced just as on Linux.

**One copy, and a way to stop it.** The background copy holds a named mutex, so a second one exits at once, and waits on a
named event, which is how the settings window's switch and the uninstaller ask it to quit.

**Packaging.** `touchpadplus.spec` builds two programs in one folder: `TouchPad+.exe` without a console (settings window and
background copy) and `touchpadplus.exe` with one (`doctor`, `--stop`). `touchpadplus.iss` wraps the folder in a per-user
installer with no administrator rights. `packaging/windows/build.ps1` runs both; `dev/win/build-wine.sh` runs the same
steps on Linux with Wine.

## Installation on Linux (`install.sh`, `make-dist.sh`, `packaging/`)

`install.sh` is a plain Bash script that works on apt, dnf, pacman and zypper systems: it detects the distribution,
installs what is missing, copies the app, sets up the touchpad access and the background service, and finishes by running
`touchpadplus doctor`. Re-running it is safe. `make-dist.sh` builds the single installer file: a short Bash stub followed
by the whole app as base64 text, checked against a SHA-256 on every run, so it can be sent in a chat message or piped from
`curl`.

## Tests

`python3 -m unittest discover -s tests -t .` runs every test with no hardware (on Windows, run `python -m unittest tests.test_win`): the gesture engine with synthetic touches,
the daemon and pointer lock with fake devices, the actions with fake commands, the installer's generated files. The
`dev/` folder has the heavier checks that use Docker (see [CONTRIBUTING.md](../CONTRIBUTING.md)).
