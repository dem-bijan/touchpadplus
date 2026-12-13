"""One background copy at a time, and a way for the settings window to stop it: a named mutex and a named event."""
from __future__ import annotations

from . import native

MUTEX, QUIT = "Local\\TouchPadPlus.Background", "Local\\TouchPadPlus.Quit"
SYNCHRONIZE, EVENT_MODIFY_STATE = 0x00100000, 0x0002


def claim():
    """(mutex handle, quit event handle) if this is the only background copy, otherwise None."""
    k = native.api().kernel32
    mutex = k.CreateMutexW(None, True, MUTEX)
    if not mutex or native.ctypes.get_last_error() == native.ERROR_ALREADY_EXISTS:
        return None
    return mutex, k.CreateEventW(None, True, False, QUIT)


def is_running():
    k = native.api().kernel32
    handle = k.OpenMutexW(SYNCHRONIZE, False, MUTEX)
    if handle:
        k.CloseHandle(handle)
    return bool(handle)


def stop():
    """Ask the background copy to quit. True if there was one."""
    k = native.api().kernel32
    event = k.OpenEventW(EVENT_MODIFY_STATE, False, QUIT)
    if not event:
        return False
    k.SetEvent(event)
    k.CloseHandle(event)
    return True
