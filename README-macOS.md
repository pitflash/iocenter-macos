# macOS (experimental)

Tested on a Mac with a Dark Mount on firmware 1.32.0: device info, lamp
info, load meter key mapping, display key presses and setting a static
lighting effect. Everything else is untested on real hardware.
Run the steps in this order.

## Setup

You need [Homebrew](https://brew.sh) and Git (`xcode-select --install`).

    brew install python hidapi
    git clone https://github.com/pitflash/iocenter-macos.git
    cd iocenter-macos
    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt

`.venv` is a private Python environment inside the project folder. It keeps the
required packages apart from the rest of your system.

**Run all following commands inside the `iocenter-macos` folder.**

To update later:

    git pull
    .venv/bin/pip install -r requirements.txt

Do not run the official IO Center (app or web app) at the same time.

## 1. Read-only checks

    .venv/bin/python bqdevice.py              # model, serial, firmware
    .venv/bin/python bqlamp.py --info         # lamp count and positions
    .venv/bin/python bqmeter.py --show-keys   # load meter layout
    .venv/bin/python bqkeyd.py --list-keys    # press the display keys, Ctrl-C ends
    .venv/bin/python bqdock.py --settings

If opening fails, allow your terminal under System Settings > Privacy &
Security > Input Monitoring, then restart the terminal.

## 2. Writing

    .venv/bin/python bqlight.py --effect static --color '#ff2800'
    .venv/bin/python bqmeter.py
    .venv/bin/python bqgui.py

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
* Autostart remembers this folder and its `.venv`. If you move or rename the
  folder, delete `.venv`, create it again and re-enable autostart.
* GPU load comes from `ioreg`, which is not a documented interface.
* Button "Web app" uses default browser of your system, which is typically Safari but IOCenter **does not work** under Safari


## Tipps

* if a Display key assignment does not work, deactivate it in the IO Center app. Shut down IO Center before writing it again via iocenter-macos
