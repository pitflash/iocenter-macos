#!/usr/bin/env python3
"""macOS-Gegenstücke zu uinput, sysfs, systemd und .desktop-Dateien."""

import ctypes
import glob
import os
import plistlib
import re
import shlex
import subprocess

import bqmeta

APPSERVICES = ("/System/Library/Frameworks/ApplicationServices.framework/"
               "ApplicationServices")
COREFOUNDATION = ("/System/Library/Frameworks/CoreFoundation.framework/"
                  "CoreFoundation")

# Linux-Keycode F13..F20 (183..190) -> macOS Virtual Keycode.
# Für F21..F24 kennt macOS keine Keycodes.
MAC_KEYCODES = dict(zip(range(183, 191),
                        (105, 107, 113, 106, 64, 79, 80, 90)))

LAUNCH_LABEL = bqmeta.APP_ID + ".keyd"
GPU_PATTERN = re.compile(r'"Device Utilization %"\s*=\s*(\d+)')


def _appservices():
    lib = ctypes.CDLL(APPSERVICES)
    lib.AXIsProcessTrusted.restype = ctypes.c_bool
    lib.CGEventCreateKeyboardEvent.argtypes = [
        ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
    lib.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
    lib.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    lib.CGEventPost.restype = None
    return lib


def accessibility_trusted():
    try:
        return bool(_appservices().AXIsProcessTrusted())
    except OSError:
        return False


class VirtualKeyboard:
    """F13..F20 über CGEvent; benötigt die Berechtigung 'Bedienungshilfen'."""

    def __init__(self, keycodes):
        self.lib = _appservices()
        if not self.lib.AXIsProcessTrusted():
            raise PermissionError(
                "Berechtigung 'Bedienungshilfen' fehlt "
                "(Systemeinstellungen > Datenschutz & Sicherheit)")
        self.cf = ctypes.CDLL(COREFOUNDATION)
        self.cf.CFRelease.argtypes = [ctypes.c_void_p]
        self.cf.CFRelease.restype = None

    def tap(self, keycode):
        code = MAC_KEYCODES[keycode]
        for down in (True, False):
            event = self.lib.CGEventCreateKeyboardEvent(None, code, down)
            if not event:
                raise OSError("Tastaturereignis konnte nicht erzeugt werden")
            self.lib.CGEventPost(0, event)          # kCGHIDEventTap
            self.cf.CFRelease(event)

    def close(self):
        pass


def parse_gpu(text):
    values = [float(value) for value in GPU_PATTERN.findall(text)]
    return max(values) if values else None


def gpu_load():
    result = subprocess.run(
        ["/usr/sbin/ioreg", "-r", "-d", "1", "-w", "0", "-c", "IOAccelerator"],
        capture_output=True, text=True, timeout=3, check=True)
    return parse_gpu(result.stdout)


def cpu_times():
    """(gesamt, untätig) wie bqmeter.read_cpu_times."""
    import psutil
    times = psutil.cpu_times()
    return sum(times), times.idle


# ---- LaunchAgent ------------------------------------------------------------

def agent_path():
    return os.path.expanduser("~/Library/LaunchAgents/%s.plist" % LAUNCH_LABEL)


def agent_plist(python, daemon, config):
    log = os.path.expanduser("~/Library/Logs/iocenter-keyd.log")
    return plistlib.dumps({
        "Label": LAUNCH_LABEL,
        "ProgramArguments": [python, daemon, "-c", config],
        "WorkingDirectory": os.path.dirname(daemon),
        "RunAtLoad": True,
        "KeepAlive": True,
        "StandardOutPath": log,
        "StandardErrorPath": log,
        "EnvironmentVariables": {
            "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:"
                    "/usr/sbin:/sbin",
        },
    })


def _launchctl(*args):
    return subprocess.run(["/bin/launchctl"] + list(args),
                          capture_output=True, text=True, timeout=8)


def _domain():
    return "gui/%d" % os.getuid()


def _service():
    return "%s/%s" % (_domain(), LAUNCH_LABEL)


def agent_active():
    try:
        result = _launchctl("print", _service())
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0 and "state = running" in result.stdout


def install_agent(python, daemon, config):
    path = agent_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(agent_plist(python, daemon, config))
    _launchctl("bootout", _service())       # alte Fassung; Fehler ist normal
    result = _launchctl("bootstrap", _domain(), path)
    if result.returncode:
        raise OSError(result.stderr.strip() or "launchctl bootstrap")


def remove_agent():
    result = _launchctl("bootout", _service())
    if result.returncode and agent_active():
        raise OSError(result.stderr.strip() or "launchctl bootout")
    try:
        os.unlink(agent_path())
    except FileNotFoundError:
        pass


def restart_agent():
    _launchctl("kickstart", "-k", _service())


# ---- Anwendungsliste ---------------------------------------------------------

def load_apps(roots=None):
    """Installierte .app-Bundles im Format von bqgui.load_desktop_apps()."""
    if roots is None:
        roots = ("/Applications", "/System/Applications",
                 os.path.expanduser("~/Applications"))
    apps, seen = [], set()
    for root in roots:
        bundles = (glob.glob(os.path.join(root, "*.app")) +
                   glob.glob(os.path.join(root, "*", "*.app")))
        for bundle in bundles:
            name = os.path.splitext(os.path.basename(bundle))[0]
            if name in seen:
                continue
            seen.add(name)
            icon = ""
            try:
                with open(os.path.join(bundle, "Contents", "Info.plist"),
                          "rb") as handle:
                    icon = plistlib.load(handle).get("CFBundleIconFile", "")
            except Exception:       # beschädigte plist: ohne Icon anzeigen
                pass
            if icon:
                if not os.path.splitext(icon)[1]:
                    icon += ".icns"
                icon = os.path.join(bundle, "Contents", "Resources", icon)
            apps.append({"name": name,
                         "command": "open -a %s" % shlex.quote(bundle),
                         "icon": icon, "comment": ""})
    apps.sort(key=lambda a: a["name"].lower())
    return apps
