#!/usr/bin/env python3
"""HID-Zugriff für Linux (hidraw) und macOS (libhidapi über ctypes).

Unter macOS wird libhidapi direkt geladen (``brew install hidapi``), weil nur
so das standardmäßig exklusive Öffnen abgeschaltet werden kann. GUI, Dienst
und CLI-Werkzeuge öffnen dieselben Interfaces gleichzeitig.
"""

import ctypes
import ctypes.util
import glob
import os
import select
import sys
import threading

IS_MACOS = sys.platform == "darwin"

VENDOR_ID = 0x373F
PRODUCT_ID = 0x0001
USAGE_PAGE_VENDOR = 0xFF00
USAGE_PAGE_LAMPARRAY = 0x59

LIBRARY_PATHS = (
    "/opt/homebrew/lib/libhidapi.dylib",     # Apple Silicon
    "/usr/local/lib/libhidapi.dylib",        # Intel
)


class _DeviceInfo(ctypes.Structure):
    pass


_DeviceInfo._fields_ = [
    ("path", ctypes.c_char_p),
    ("vendor_id", ctypes.c_ushort),
    ("product_id", ctypes.c_ushort),
    ("serial_number", ctypes.c_wchar_p),
    ("release_number", ctypes.c_ushort),
    ("manufacturer_string", ctypes.c_wchar_p),
    ("product_string", ctypes.c_wchar_p),
    ("usage_page", ctypes.c_ushort),
    ("usage", ctypes.c_ushort),
    ("interface_number", ctypes.c_int),
    ("next", ctypes.POINTER(_DeviceInfo)),
]

_library = None
# hid_init/enumerate/open/close sind nicht threadsicher.
_lock = threading.RLock()


def _load_library():
    candidates = [os.environ.get("IOCENTER_HIDAPI")]
    candidates += list(LIBRARY_PATHS)
    candidates.append(ctypes.util.find_library("hidapi"))
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ctypes.CDLL(candidate)
        except OSError:
            continue
    raise OSError("libhidapi nicht gefunden. Installation: brew install hidapi")


def _hidapi():
    global _library
    with _lock:
        if _library is not None:
            return _library
        lib = _load_library()
        lib.hid_init.restype = ctypes.c_int
        lib.hid_enumerate.argtypes = [ctypes.c_ushort, ctypes.c_ushort]
        lib.hid_enumerate.restype = ctypes.POINTER(_DeviceInfo)
        lib.hid_free_enumeration.argtypes = [ctypes.POINTER(_DeviceInfo)]
        lib.hid_free_enumeration.restype = None
        lib.hid_open_path.argtypes = [ctypes.c_char_p]
        lib.hid_open_path.restype = ctypes.c_void_p
        lib.hid_close.argtypes = [ctypes.c_void_p]
        lib.hid_close.restype = None
        lib.hid_error.argtypes = [ctypes.c_void_p]
        lib.hid_error.restype = ctypes.c_wchar_p
        lib.hid_read_timeout.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_int]
        for name in ("hid_write", "hid_send_feature_report",
                     "hid_get_feature_report"):
            getattr(lib, name).argtypes = [
                ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t]
        if lib.hid_init() != 0:
            raise OSError("hid_init fehlgeschlagen")
        # Muss NACH hid_init stehen: hid_init setzt "exklusiv" als Vorgabe.
        lib.hid_darwin_set_open_exclusive.argtypes = [ctypes.c_int]
        lib.hid_darwin_set_open_exclusive.restype = None
        lib.hid_darwin_set_open_exclusive(0)
        _library = lib
        return lib


def find(usage_page):
    """macOS: Pfade aller Dark-Mount-Interfaces mit dieser Usage Page."""
    with _lock:
        lib = _hidapi()
        head = lib.hid_enumerate(VENDOR_ID, PRODUCT_ID)
        found = []
        node = head
        while node:
            info = node.contents
            if info.usage_page == usage_page:
                path = info.path.decode()
                if path not in found:
                    found.append(path)
            node = info.next
        if head:
            lib.hid_free_enumeration(head)
        return found


def find_linux(prefix, vendor=None):
    """Linux: hidraw-Knoten, deren Report-Deskriptor mit prefix beginnt."""
    found = []
    for syspath in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            if vendor:
                with open(os.path.join(syspath, "device/uevent")) as fh:
                    if vendor not in fh.read().upper():
                        continue
            with open(os.path.join(syspath, "device/report_descriptor"),
                      "rb") as fh:
                descriptor = fh.read()
        except OSError:
            continue
        if descriptor.startswith(prefix):
            found.append(os.path.basename(syspath))
    return found


def device_path(node):
    return node if IS_MACOS else "/dev/" + node


def open_device(path, flags):
    """Liefert ein Handle: Dateideskriptor (Linux) oder hid_device* (macOS).

    flags sind die os.O_*-Werte für Linux. macOS kennt kein "nur lesend";
    lesende Aufrufer rufen dort lediglich nie write() auf.
    """
    if not IS_MACOS:
        return os.open(path, flags)
    with _lock:
        lib = _hidapi()
        handle = lib.hid_open_path(path.encode())
        if not handle:
            raise OSError("%s (Berechtigung 'Eingabeüberwachung' prüfen)"
                          % (lib.hid_error(None) or "Öffnen fehlgeschlagen"))
        return handle


def close(handle):
    if not IS_MACOS:
        os.close(handle)
        return
    with _lock:
        _hidapi().hid_close(handle)


def read(handle, size, timeout):
    """Ein Report oder None bei Zeitablauf; OSError bei Verbindungsverlust."""
    if not IS_MACOS:
        ready, _, _ = select.select([handle], [], [], timeout)
        if not ready:
            return None
        try:
            return os.read(handle, size)
        except BlockingIOError:
            return None
    buffer = ctypes.create_string_buffer(size)
    count = _hidapi().hid_read_timeout(handle, buffer, size,
                                       int(timeout * 1000))
    if count < 0:
        raise OSError("HID-Lesefehler (Gerät getrennt?)")
    return buffer.raw[:count] if count else None


def _check(count, handle, what):
    if count < 0:
        raise OSError("%s: %s" % (what, _hidapi().hid_error(handle)))
    return count


def write(handle, data):
    """data beginnt mit der Report-ID (0, wenn das Gerät keine nutzt)."""
    if not IS_MACOS:
        return os.write(handle, data)
    return _check(_hidapi().hid_write(handle, bytes(data), len(data)),
                  handle, "HID-Schreibfehler")


def send_feature(handle, data):
    _check(_hidapi().hid_send_feature_report(handle, bytes(data), len(data)),
           handle, "Feature-Report senden")


def get_feature(handle, report_id, size):
    """Liefert size Nutzbytes ohne das Report-ID-Byte."""
    buffer = ctypes.create_string_buffer(size + 1)
    buffer[0] = report_id
    count = _check(
        _hidapi().hid_get_feature_report(handle, buffer, size + 1),
        handle, "Feature-Report lesen")
    if count < size + 1:
        raise OSError("Feature-Report %d zu kurz: %d Byte" % (report_id, count))
    return buffer.raw[1:size + 1]
