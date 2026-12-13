"""`touchpadplus setup ...`: the install steps the installer script delegates to Python.

    touchpadplus setup service [--remove]     the background service
    touchpadplus setup extension [--remove]   the GNOME Shell blur extension
"""
from __future__ import annotations

import argparse
import sys

from . import glass, service


def _service(remove):
    if remove:
        service.remove()
        print("background service removed")
        return 0
    path = service.write_unit()
    if not service.available():
        print(f"no systemd user session here; wrote {path}, it starts at your next login")
        return 0
    service.systemctl("daemon-reload")
    was_running = service.is_active()
    err = service.enable()
    if err:
        print(f"could not start the service: {err}")
        return 1
    if was_running:  # upgrading: run the new code
        service.restart()
    print("background service " + ("restarted" if was_running else "started"))
    return 0


def _extension(remove):
    if remove:
        err = glass.remove_extension()
        print("blur extension removed" if not err else f"could not remove the blur extension: {err}")
        return 1 if err else 0
    major = glass.shell_major()
    if major is None:
        print("not GNOME: the glass blur is GNOME-only, skipped")
        return 0
    if major not in glass.supported_shells():
        print(f"GNOME Shell {major} is not supported by the blur extension (it supports "
              f"{', '.join(map(str, glass.supported_shells()))}); skipped, the window stays solid")
        return 0
    err = glass.install_extension()
    if err:
        print(f"could not install the blur extension: {err}")
        return 1
    print("blur extension installed; log out and back in once to turn it on")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="touchpadplus setup")
    ap.add_argument("what", choices=("service", "extension"))
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args(argv)
    return (_service if args.what == "service" else _extension)(args.remove)


if __name__ == "__main__":
    sys.exit(main())
