"""The systemd user service that runs the gesture daemon in the background."""
from __future__ import annotations

import os
import subprocess
import sys

UNIT_NAME = "touchpadplus.service"
PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def unit_dir():
    return os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "systemd", "user")


def unit_path():
    return os.path.join(unit_dir(), UNIT_NAME)


def _quote(text):
    """One systemd command-line word: quoted, with % and $ escaped so systemd leaves them alone."""
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return f'"{escaped}"'


def unit_text(python=None, project=None):
    python, project = python or sys.executable, project or PROJECT
    # It can start at login before the session has granted access to the touchpad, so it retries for a
    # while; on a machine with no touchpad at all it gives up instead of looping forever.
    return (
        "[Unit]\n"
        "Description=TouchPad+ edge gestures\n"
        "After=graphical-session.target\n"
        "StartLimitIntervalSec=180\n"
        "StartLimitBurst=30\n"
        "\n"
        "[Service]\n"
        f"ExecStart={_quote(python)} -m touchpadplus\n"
        f"WorkingDirectory={project.replace('%', '%%')}\n"
        f"Environment=PYTHONPATH={_quote(project)}\n"
        "Environment=PYTHONUNBUFFERED=1\n"
        "Restart=on-failure\n"
        "RestartSec=4\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def systemctl(*args):
    try:
        return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None


def available():
    """Is there a systemd user manager we can talk to (not a container, not a bare ssh login)?"""
    r = systemctl("show-environment")
    return bool(r and r.returncode == 0)


def is_active():
    r = systemctl("is-active", UNIT_NAME)
    return bool(r and r.stdout.strip() == "active")


def is_enabled():
    r = systemctl("is-enabled", UNIT_NAME)
    return bool(r and r.stdout.strip() == "enabled")


def write_unit(python=None, project=None):
    os.makedirs(unit_dir(), exist_ok=True)
    with open(unit_path(), "w") as f:
        f.write(unit_text(python, project))
    return unit_path()


def _error(r):
    if r is None:
        return "systemctl not found"
    return (r.stderr or r.stdout).strip() or f"exit status {r.returncode}"


def enable(python=None, project=None):
    """Write the unit if there is none (the installer writes it), then start now and at every login.

    Returns an error message, or None on success.
    """
    if not os.path.exists(unit_path()):
        write_unit(python, project)
    systemctl("daemon-reload")
    r = systemctl("enable", "--now", UNIT_NAME)
    return None if r and r.returncode == 0 else _error(r)


def restart():
    return systemctl("restart", UNIT_NAME)


def disable():
    """Stop now and at every login. Returns an error message, or None on success."""
    r = systemctl("disable", "--now", UNIT_NAME)
    return None if r and r.returncode == 0 else _error(r)


def remove():
    """Stop, disable and delete our unit. Does nothing if we never installed one."""
    if not os.path.exists(unit_path()):
        return
    if available():
        systemctl("disable", "--now", UNIT_NAME)
    os.remove(unit_path())
    if available():
        systemctl("daemon-reload")
