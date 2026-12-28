# macOS (experimental)

Tested on a Mac with a Dark Mount on firmware 1.32.0: device info, lamp
info, load meter key mapping, display key presses and setting a static
lighting effect. Everything else is untested on real hardware.
Run the steps in this order.

## Setup

    brew install hidapi
    python3 -m venv ~/dm
    ~/dm/bin/pip install -r requirements.txt

Do not run the official web app (IO Center Web) at the same time.

## 1. Read-only checks

    ~/dm/bin/python bqdevice.py              # model, serial, firmware
    ~/dm/bin/python bqlamp.py --info         # lamp count and positions
    ~/dm/bin/python bqmeter.py --show-keys   # load meter layout
    ~/dm/bin/python bqkeyd.py --list-keys    # press the display keys, Ctrl-C ends
    ~/dm/bin/python bqdock.py --settings

If opening fails, allow your terminal under System Settings > Privacy &
Security > Input Monitoring, then restart the terminal.

## 2. Writing

    ~/dm/bin/python bqlight.py --effect static --color '#ff2800'
    ~/dm/bin/python bqmeter.py
    ~/dm/bin/python bqgui.py

Change key or dock images last. The original author verified the protocol on
firmware 1.29.0.

## Permissions and limits

* Virtual keys need permission to control the Mac for the app that runs Python:
  "Accessibility" up to macOS 26, "Device Control and Data Access" on 27.0-27.2,
  "System & App Protection Override" from 27.3 (untested for this tool).
  Commands assigned to display keys do not need it.
* Close IO Center (app and browser tab) before writing. Since firmware 1.31
  only the oldest open session may make changes.
* Only F13-F20 exist on macOS. F14/F15 change display brightness by default.
* "Autostart" installs a LaunchAgent. It runs Python without your terminal, so
  macOS may ask for the permissions again. Log: ~/Library/Logs/iocenter-keyd.log
* GPU load comes from `ioreg`, which is not a documented interface.

## Tipps

* if a Display key assignment does not work, deactivate it in the IO Center app. Shut down IO Center before writing it again via iocenter-macos
