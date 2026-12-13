"""The Windows calls TouchPad+ uses, through ctypes. Importable anywhere (so the structure sizes can be tested);
api() only works on Windows."""
from __future__ import annotations

import ctypes
import functools
import struct
import types
from ctypes import wintypes as wt

# Windows' DWORD, ULONG and LONG are 32 bits everywhere; ctypes.wintypes follows the host's C types, so use fixed sizes.
U32, I32 = ctypes.c_uint32, ctypes.c_int32

WM_INPUT, WM_TIMER, WM_QUIT = 0x00FF, 0x0113, 0x0012
HWND_MESSAGE = -3
RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_PREPARSEDDATA, RIDI_DEVICENAME, RIDI_DEVICEINFO = 0x20000005, 0x20000007, 0x2000000B
RIM_TYPEHID = 2
HIDP_INPUT = 0
HIDP_STATUS_SUCCESS = 0x00110000
PM_REMOVE, QS_ALLINPUT, INFINITE = 0x0001, 0x04FF, 0xFFFFFFFF
ERROR_ALREADY_EXISTS = 183

PAGE_GENERIC, USAGE_X, USAGE_Y = 0x01, 0x30, 0x31
PAGE_DIGITIZER, USAGE_TOUCHPAD = 0x0D, 0x05
USAGE_TIP, USAGE_CONFIDENCE, USAGE_CONTACT_ID, USAGE_CONTACT_COUNT = 0x42, 0x47, 0x51, 0x54


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", U32), ("hwndTarget", wt.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", U32), ("dwSize", U32), ("hDevice", wt.HANDLE), ("wParam", wt.WPARAM)]


class RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wt.HANDLE), ("dwType", U32)]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT), ("InputReportByteLength", wt.USHORT),
                ("OutputReportByteLength", wt.USHORT), ("FeatureReportByteLength", wt.USHORT),
                ("Reserved", wt.USHORT * 17), ("NumberLinkCollectionNodes", wt.USHORT),
                ("NumberInputButtonCaps", wt.USHORT), ("NumberInputValueCaps", wt.USHORT),
                ("NumberInputDataIndices", wt.USHORT), ("NumberOutputButtonCaps", wt.USHORT),
                ("NumberOutputValueCaps", wt.USHORT), ("NumberOutputDataIndices", wt.USHORT),
                ("NumberFeatureButtonCaps", wt.USHORT), ("NumberFeatureValueCaps", wt.USHORT),
                ("NumberFeatureDataIndices", wt.USHORT)]


class _Range(ctypes.Structure):
    _fields_ = [(n, wt.USHORT) for n in ("UsageMin", "UsageMax", "StringMin", "StringMax", "DesignatorMin",
                                         "DesignatorMax", "DataIndexMin", "DataIndexMax")]


class _NotRange(ctypes.Structure):
    _fields_ = [(n, wt.USHORT) for n in ("Usage", "Reserved1", "StringIndex", "Reserved2", "DesignatorIndex",
                                         "Reserved3", "DataIndex", "Reserved4")]


class _CapsUnion(ctypes.Union):
    _fields_ = [("Range", _Range), ("NotRange", _NotRange)]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("UsagePage", wt.USHORT), ("ReportID", wt.BYTE), ("IsAlias", wt.BYTE), ("BitField", wt.USHORT),
                ("LinkCollection", wt.USHORT), ("LinkUsage", wt.USHORT), ("LinkUsagePage", wt.USHORT),
                ("IsRange", wt.BYTE), ("IsStringRange", wt.BYTE), ("IsDesignatorRange", wt.BYTE),
                ("IsAbsolute", wt.BYTE), ("HasNull", wt.BYTE), ("Reserved", wt.BYTE), ("BitSize", wt.USHORT),
                ("ReportCount", wt.USHORT), ("Reserved2", wt.USHORT * 5), ("UnitsExp", U32),
                ("Units", U32), ("LogicalMin", I32), ("LogicalMax", I32), ("PhysicalMin", I32),
                ("PhysicalMax", I32), ("u", _CapsUnion)]


# The sizes Microsoft documents for these (the hid.dll functions write into arrays of them); a mismatch would
# corrupt memory, so tests check them.
EXPECTED_SIZES = {"HIDP_CAPS": 64, "HIDP_VALUE_CAPS": 72, "RAWINPUTDEVICELIST": 2 * ctypes.sizeof(ctypes.c_void_p)}


def _ok(status):
    return (status & 0xFFFFFFFF) == HIDP_STATUS_SUCCESS


@functools.lru_cache(maxsize=None)
def api():
    """The Windows functions, with their argument types set (without them 64-bit handles get cut to 32 bits)."""
    u, k, h = (ctypes.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "hid"))
    p, v = ctypes.POINTER, ctypes.c_void_p
    wndproc = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wt.UINT), ("lpfnWndProc", wndproc), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HANDLE),
                    ("hCursor", wt.HANDLE), ("hbrBackground", wt.HANDLE), ("lpszMenuName", wt.LPCWSTR),
                    ("lpszClassName", wt.LPCWSTR)]

    def sig(fn, res, *args):
        fn.restype, fn.argtypes = res, list(args)

    sig(u.RegisterClassW, wt.ATOM, p(WNDCLASSW))
    sig(u.CreateWindowExW, wt.HWND, U32, wt.LPCWSTR, wt.LPCWSTR, U32, ctypes.c_int, ctypes.c_int,
        ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, v)
    sig(u.DefWindowProcW, ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
    sig(u.DestroyWindow, wt.BOOL, wt.HWND)
    sig(u.PeekMessageW, wt.BOOL, p(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT)
    sig(u.TranslateMessage, wt.BOOL, p(wt.MSG))
    sig(u.DispatchMessageW, ctypes.c_ssize_t, p(wt.MSG))
    sig(u.MsgWaitForMultipleObjects, U32, U32, p(wt.HANDLE), wt.BOOL, U32, U32)
    sig(u.SetTimer, ctypes.c_size_t, wt.HWND, ctypes.c_size_t, wt.UINT, v)
    sig(u.KillTimer, wt.BOOL, wt.HWND, ctypes.c_size_t)
    sig(u.RegisterRawInputDevices, wt.BOOL, p(RAWINPUTDEVICE), wt.UINT, wt.UINT)
    sig(u.GetRawInputData, wt.UINT, wt.HANDLE, wt.UINT, v, p(wt.UINT), wt.UINT)
    sig(u.GetRawInputDeviceInfoW, wt.UINT, wt.HANDLE, wt.UINT, v, p(wt.UINT))
    sig(u.GetRawInputDeviceList, wt.UINT, p(RAWINPUTDEVICELIST), p(wt.UINT), wt.UINT)
    sig(u.ClipCursor, wt.BOOL, p(wt.RECT))
    sig(u.GetCursorPos, wt.BOOL, p(wt.POINT))
    sig(u.keybd_event, None, wt.BYTE, wt.BYTE, U32, ctypes.c_size_t)
    sig(k.GetModuleHandleW, wt.HMODULE, wt.LPCWSTR)
    sig(k.CreateMutexW, wt.HANDLE, v, wt.BOOL, wt.LPCWSTR)
    sig(k.OpenMutexW, wt.HANDLE, U32, wt.BOOL, wt.LPCWSTR)
    sig(k.CreateEventW, wt.HANDLE, v, wt.BOOL, wt.BOOL, wt.LPCWSTR)
    sig(k.OpenEventW, wt.HANDLE, U32, wt.BOOL, wt.LPCWSTR)
    sig(k.SetEvent, wt.BOOL, wt.HANDLE)
    sig(k.CloseHandle, wt.BOOL, wt.HANDLE)
    sig(h.HidP_GetCaps, I32, v, p(HIDP_CAPS))
    sig(h.HidP_GetValueCaps, I32, ctypes.c_int, p(HIDP_VALUE_CAPS), p(wt.USHORT), v)
    sig(h.HidP_GetUsageValue, I32, ctypes.c_int, wt.USHORT, wt.USHORT, wt.USHORT, p(U32), v, v, U32)
    sig(h.HidP_GetUsages, I32, ctypes.c_int, wt.USHORT, wt.USHORT, p(wt.USHORT), p(U32), v, v, U32)
    return types.SimpleNamespace(user32=u, kernel32=k, hid=h, WNDCLASSW=WNDCLASSW, WNDPROC=wndproc)


class PtpReader:
    """Reads the fields of one Precision Touchpad's input reports (the interface ptp.Decoder expects)."""

    def __init__(self, preparsed):
        self._buf = preparsed  # keeps the device layout alive
        self._pp = ctypes.cast(preparsed, ctypes.c_void_p)
        hid = api().hid
        caps = HIDP_CAPS()
        if not _ok(hid.HidP_GetCaps(self._pp, ctypes.byref(caps))):
            raise ValueError("cannot read the device layout")
        n = caps.NumberInputValueCaps
        arr = (HIDP_VALUE_CAPS * max(1, n))()
        length = wt.USHORT(n)
        if not n or not _ok(hid.HidP_GetValueCaps(HIDP_INPUT, arr, ctypes.byref(length), self._pp)):
            raise ValueError("no input values")
        caps_list = [arr[i] for i in range(length.value) if not arr[i].IsRange]

        def find(page, usage):
            return [c for c in caps_list if c.UsagePage == page and c.NotRange.Usage == usage]

        xs, ys, counts = find(PAGE_GENERIC, USAGE_X), find(PAGE_GENERIC, USAGE_Y), find(PAGE_DIGITIZER, USAGE_CONTACT_COUNT)
        if not xs or not ys or not find(PAGE_DIGITIZER, USAGE_CONTACT_ID):
            raise ValueError("not a Precision Touchpad")
        self.report_id = xs[0].ReportID
        self.links = sorted({c.LinkCollection for c in xs if c.ReportID == self.report_id})
        self.slots = len(self.links)
        self.x_range = (xs[0].LogicalMin, xs[0].LogicalMax)
        self.y_range = (ys[0].LogicalMin, ys[0].LogicalMax)
        self._count_link = counts[0].LinkCollection if counts else 0
        self.report_length = caps.InputReportByteLength

    def accepts(self, report):
        return len(report) >= 1 and report[0] == self.report_id

    def _value(self, report, page, link, usage):
        out = U32(0)
        if not _ok(api().hid.HidP_GetUsageValue(HIDP_INPUT, page, link, usage, ctypes.byref(out), self._pp,
                                                report, len(report))):
            return 0
        return out.value

    def _pressed(self, report, link):
        usages, n = (wt.USHORT * 16)(), U32(16)
        if not _ok(api().hid.HidP_GetUsages(HIDP_INPUT, PAGE_DIGITIZER, link, usages, ctypes.byref(n), self._pp,
                                            report, len(report))):
            return ()
        return tuple(usages[: n.value])

    def contact_count(self, data):
        return self._value(ctypes.create_string_buffer(bytes(data), len(data)), PAGE_DIGITIZER, self._count_link,
                           USAGE_CONTACT_COUNT)

    def read_slot(self, data, i):
        report, link = ctypes.create_string_buffer(bytes(data), len(data)), self.links[i]
        pressed = self._pressed(report, link)
        return (self._value(report, PAGE_DIGITIZER, link, USAGE_CONTACT_ID),
                self._value(report, PAGE_GENERIC, link, USAGE_X), self._value(report, PAGE_GENERIC, link, USAGE_Y),
                USAGE_TIP in pressed, USAGE_CONFIDENCE in pressed)


def device_preparsed(handle):
    """The device layout for a raw-input device handle, as a buffer."""
    user32, size = api().user32, wt.UINT(0)
    user32.GetRawInputDeviceInfoW(handle, RIDI_PREPARSEDDATA, None, ctypes.byref(size))
    buf = ctypes.create_string_buffer(size.value)
    if user32.GetRawInputDeviceInfoW(handle, RIDI_PREPARSEDDATA, buf, ctypes.byref(size)) in (0, 0xFFFFFFFF):
        raise ValueError("no layout for this device")
    return buf


def list_touchpads():
    """[(name, vendor_id, product_id, handle)] of the Precision Touchpads Windows reports."""
    user32, count = api().user32, wt.UINT(0)
    size = ctypes.sizeof(RAWINPUTDEVICELIST)
    user32.GetRawInputDeviceList(None, ctypes.byref(count), size)
    devices = (RAWINPUTDEVICELIST * max(1, count.value))()
    n = user32.GetRawInputDeviceList(devices, ctypes.byref(count), size)
    found = []
    for i in range(0 if n == 0xFFFFFFFF else n):
        if devices[i].dwType != RIM_TYPEHID:
            continue
        info, length = ctypes.create_string_buffer(32), wt.UINT(32)
        struct.pack_into("<I", info, 0, 32)
        if user32.GetRawInputDeviceInfoW(devices[i].hDevice, RIDI_DEVICEINFO, info, ctypes.byref(length)) == 0xFFFFFFFF:
            continue
        vendor, product, _version, page, usage = struct.unpack_from("<IIIHH", info, 8)
        if (page, usage) != (PAGE_DIGITIZER, USAGE_TOUCHPAD):
            continue
        nlen = wt.UINT(0)
        user32.GetRawInputDeviceInfoW(devices[i].hDevice, RIDI_DEVICENAME, None, ctypes.byref(nlen))
        name = ctypes.create_unicode_buffer(max(1, nlen.value))
        user32.GetRawInputDeviceInfoW(devices[i].hDevice, RIDI_DEVICENAME, name, ctypes.byref(nlen))
        found.append((name.value, vendor, product, devices[i].hDevice))
    return found
