"""Receives Precision Touchpad input on Windows: a hidden window registered for raw input from touchpads.

Raw input is a read-only copy of what the touchpad sends, delivered even while another program has focus, which is what
lets a background program see edge slides. It does not stop Windows moving the pointer; see pointer.py for that.
"""
from __future__ import annotations

import ctypes
import struct
import sys
from ctypes import wintypes as wt

from . import native, ptp


class RawTouchpad:
    def __init__(self, on_frame, on_tick=None, tick_ms=250, quit_handle=None, log=None):
        """on_frame(list of (x, y)) per touchpad scan; on_tick() every tick_ms; quit_handle: an event that ends run()."""
        self.on_frame, self.on_tick, self.tick_ms, self.quit_handle = on_frame, on_tick, tick_ms, quit_handle
        self.log = log or (lambda m: print(f"touchpadplus: {m}", file=sys.stderr, flush=True))
        self._decoders = {}   # device handle -> (PtpReader, Decoder), or None for a device that is not a touchpad
        self._hwnd = None
        self._proc_ref = None

    def _decoder(self, handle):
        key = handle or 0
        if key not in self._decoders:
            try:
                reader = native.PtpReader(native.device_preparsed(handle))
                self._decoders[key] = (reader, ptp.Decoder(reader))
                self.log(f"touchpad found: {reader.slots} contact slots, {reader.x_range[1]}x{reader.y_range[1]} units")
            except (ValueError, OSError) as e:
                self.log(f"ignoring an input device that is not a usable touchpad ({e})")
                self._decoders[key] = None
        return self._decoders[key]

    def _on_input(self, lparam):
        api = native.api()
        size, header = wt.UINT(0), ctypes.sizeof(native.RAWINPUTHEADER)
        api.user32.GetRawInputData(lparam, native.RID_INPUT, None, ctypes.byref(size), header)
        buf = ctypes.create_string_buffer(size.value)
        if api.user32.GetRawInputData(lparam, native.RID_INPUT, buf, ctypes.byref(size), header) == 0xFFFFFFFF:
            return
        head = native.RAWINPUTHEADER.from_buffer(buf)
        if head.dwType != native.RIM_TYPEHID:
            return
        pair = self._decoder(head.hDevice)
        if pair is None:
            return
        reader, decoder = pair
        each, count = struct.unpack_from("<II", buf, header)
        data = buf.raw[header + 8: header + 8 + each * count]
        for i in range(count):
            report = data[i * each:(i + 1) * each]
            if reader.accepts(report):
                frame = decoder.feed(report)
                if frame is not None:
                    self.on_frame(frame)

    def run(self):
        api = native.api()
        user32, kernel32 = api.user32, api.kernel32

        def proc(hwnd, msg, wparam, lparam):
            try:
                if msg == native.WM_INPUT:
                    self._on_input(lparam)
                elif msg == native.WM_TIMER and self.on_tick:
                    self.on_tick()
            except Exception as e:  # one bad report must not stop the loop
                self.log(f"input error: {e!r}")
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        self._proc_ref = api.WNDPROC(proc)   # must stay referenced while the window exists
        instance = kernel32.GetModuleHandleW(None)
        cls = api.WNDCLASSW()
        cls.lpfnWndProc, cls.hInstance, cls.lpszClassName = self._proc_ref, instance, "TouchPadPlusInputSink"
        user32.RegisterClassW(ctypes.byref(cls))
        self._hwnd = user32.CreateWindowExW(0, cls.lpszClassName, "TouchPad+", 0, 0, 0, 0, 0,
                                            native.HWND_MESSAGE, None, instance, None)
        if not self._hwnd:
            raise OSError(f"cannot create the input window (error {ctypes.get_last_error()})")
        rid = native.RAWINPUTDEVICE(native.PAGE_DIGITIZER, native.USAGE_TOUCHPAD, native.RIDEV_INPUTSINK, self._hwnd)
        if not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid)):
            raise OSError(f"cannot listen to the touchpad (error {ctypes.get_last_error()})")
        user32.SetTimer(self._hwnd, 1, self.tick_ms, None)

        handles = (wt.HANDLE * 1)(self.quit_handle) if self.quit_handle else None
        msg = wt.MSG()
        try:
            while True:
                woke = user32.MsgWaitForMultipleObjects(1 if handles else 0, handles, False, native.INFINITE,
                                                        native.QS_ALLINPUT)
                if handles and woke == 0:
                    return
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, native.PM_REMOVE):
                    if msg.message == native.WM_QUIT:
                        return
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            user32.KillTimer(self._hwnd, 1)
            user32.DestroyWindow(self._hwnd)
