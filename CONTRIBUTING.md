# Contributing to TouchPad+

Thanks for looking. Bug reports, fixes, and notes about how it behaves on your distribution or touchpad are all welcome.
You do not need to ask first; for anything bigger than a fix, opening an issue to talk it over saves everyone time.

## Reporting a problem

Run `touchpadplus doctor` and paste its output into the issue, together with your distribution, desktop (and whether it is
Wayland or X11) and the touchpad's name. That output answers most of the questions up front.

## Getting the code running

```
git clone https://github.com/dem-bijan/touchpadplus
cd touchpadplus
python3 -m unittest discover -s tests -t .      # the tests: no hardware, no root, no dependencies
bash install.sh --link                          # install from this folder, so your edits apply right away
```

`--link` makes the installed commands run the code in your checkout. `touchpadplus --debug` runs the daemon in the
foreground and prints what it decides instead of acting; `touchpadplus --seek-test 10` tries media seeking.
[docs/how-it-works.md](docs/how-it-works.md) explains how the code fits together.

## Ground rules

- **Python 3.9 must keep working.** No `match`, no `X | Y` types at runtime (use `from __future__ import annotations`), no
  new dependencies. The daemon uses only the standard library; keep it that way.
- **The settings window must keep working down to GTK 4.6 and libadwaita 1.1.** Use newer widgets only behind a check, as
  `gui.py` does. The minimum versions live in `compat.py` and nowhere else.
- **Shell scripts must pass `shellcheck -x`.** `install.sh` has to run on any common distribution, so no bashisms beyond
  what bash 4 has, and nothing that assumes `sudo` exists.
- **Add a test with a fix.** `gestures.py` is pure logic and easy to test with synthetic touches; most bugs belong there.
- **No fakes in the interface.** The settings window uses real system features (real transparency, a real compositor blur)
  rather than imitations.

## Trying a change on other systems

Docker is used as a test lab, not for shipping (the app needs the real touchpad and your desktop session).

```
bash dev/distro-test.sh                 # builds the installer, then installs it on fresh containers of 11 distributions
bash dev/distro-test.sh debian:12       # or just one
NO_SUDO=1 bash dev/distro-test.sh debian:12   # a system that has su but no sudo
bash dev/shell-test.sh                  # the GNOME Shell extension, in a headless Shell of each GNOME version 46 to 51
```

Each run installs with the real installer, runs the unit tests, starts the settings window on a virtual display and saves
a screenshot. Results go to `/tmp/touchpadplus-distro-results`. A container has no touchpad, audio or backlight, so those
still need a real machine.

## Working on the Windows version

The code is in `touchpadplus/win/`, and most of it can be tested on any system: `python -m unittest tests.test_win`.

```
bash dev/win/wine-test.sh          # on Linux, with Docker: builds the installer and checks it all under Wine
```

That runs the unit tests on a Windows Python, the Windows-only code (`dev/win/native-check.py`), the settings window
(`dev/win/gui-shot.py`, with screenshots) and the real `setup.exe`: install, run, stop, uninstall. On Windows,
`powershell -ExecutionPolicy Bypass -File packaging\windows\build.ps1` builds the installer (it needs Python and Inno
Setup), and the two scripts in `dev/win/` run directly with `python`.

Wine has no touchpad, so reading real touch data (`native.PtpReader`) can only be tested on a real Windows PC. If you have
one, `touchpadplus.exe doctor` reports whether your touchpad's layout is understood, and running the background copy while
sliding an edge, then reading `%LocalAppData%\TouchPad+\touchpadplus.log`, shows what it saw.

## Releasing (maintainers)

1. Update `__version__` in `touchpadplus/__init__.py` and add the changes to `CHANGELOG.md`.
2. Commit, then tag: `git tag v0.2.0 && git push --tags`.
3. The release workflow checks that the tag matches `__version__`, runs the tests, builds `touchpadplus-installer.sh` with
   `make-dist.sh` and attaches it to a new GitHub release; a second job builds the Windows installer and attaches
   `TouchPadPlus-<version>-setup.exe`, `TouchPadPlus-setup.exe` and a checksum file. The links in the README always fetch
   the latest ones.
