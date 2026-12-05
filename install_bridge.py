"""Install the Lume brightness bridge as a per-user background service.

Copies the built exe to %LOCALAPPDATA%, registers a HKCU Run entry and starts
it.  No administrator rights are required.  Run with ``--remove`` to undo.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

APP_NAME = "StudioBrightnessBridge"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "dist", APP_NAME + ".exe")
INSTALL_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_NAME
)
TARGET = os.path.join(INSTALL_DIR, APP_NAME + ".exe")


def open_run_key(write: bool = False):
    import winreg

    if write:
        return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_WRITE)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ)


def start() -> None:
    # DETACHED_PROCESS keeps the service alive after this shell exits.
    subprocess.Popen(
        [TARGET],
        creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def install() -> int:
    import winreg

    if not os.path.isfile(SOURCE):
        print("missing:", SOURCE)
        print("run build_bridge.py first")
        return 1
    os.makedirs(INSTALL_DIR, exist_ok=True)
    shutil.copy2(SOURCE, TARGET)
    with open_run_key(True) as key:
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, '"%s"' % TARGET)
    start()
    print("installed:", TARGET)
    print("autostart: HKCU\\%s\\%s" % (RUN_KEY, APP_NAME))
    return 0


def remove() -> int:
    import winreg

    try:
        with open_run_key(True) as key:
            winreg.DeleteValue(key, APP_NAME)
        print("autostart removed")
    except FileNotFoundError:
        print("autostart entry was not present")
    print("files kept at:", INSTALL_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(remove() if "--remove" in sys.argv else install())
