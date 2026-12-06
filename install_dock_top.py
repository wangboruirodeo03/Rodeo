"""Deploy the Dock always-on-top feature into the running Lume installation.

Steps (all reversible, no admin rights, no Lume file modified except adding
our own dxva2.dll which was already there from the brightness integration):

  1. Stop LumeShell.exe so the currently loaded dxva2.dll is unlocked.
  2. Replace D:\\lume\\dxva2.dll with the new build that also contains the
     SetWindowPos IAT hook (old file kept as dxva2.dll.prev).
  3. Install dist/LumeDockTop.exe into %LOCALAPPDATA%\\StudioBrightnessBridge
     and register a HKCU Run entry.
  4. Restart Lume (loads the hooked DLL) and launch the tray toggle.

Run with --remove to uninstall the tray (does not touch the DLL).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LUME = os.environ.get("LUME_DIR", r"D:\lume")
INSTALL_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "StudioBrightnessBridge",
)
APP_NAME = "LumeDockTop"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

SOURCE_DLL = os.path.join(HERE, "dxva2.dll")
TARGET_DLL = os.path.join(LUME, "dxva2.dll")
SOURCE_EXE = os.path.join(HERE, "dist", APP_NAME + ".exe")
TARGET_EXE = os.path.join(INSTALL_DIR, APP_NAME + ".exe")

DETACHED = 0x00000008 | 0x00000200


def log(msg: str) -> None:
    print(msg, flush=True)


def kill_lume() -> None:
    # taskkill prints localized text on zh-CN Windows; discard its output
    # instead of decoding it (avoids UnicodeDecodeError on the reader thread).
    subprocess.run(["taskkill", "/IM", "LumeShell.exe", "/F"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=0x08000000)
    time.sleep(1.5)


def start(path: str) -> None:
    subprocess.Popen([path], creationflags=DETACHED, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def register_autostart() -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                        winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, '"%s"' % TARGET_EXE)


def install(no_start: bool = False) -> int:
    for path in (SOURCE_DLL, SOURCE_EXE):
        if not os.path.isfile(path):
            log("missing: %s" % path)
            log("run build_proxy.py and build_dock_top.py first")
            return 1
    if not os.path.isdir(LUME) or not os.path.isfile(os.path.join(LUME, "LumeShell.exe")):
        log("Lume not found at %s (set LUME_DIR)" % LUME)
        return 1

    os.makedirs(INSTALL_DIR, exist_ok=True)

    # 1. stop Lume so the DLL is not locked
    log("stopping LumeShell.exe ...")
    kill_lume()

    # 2. replace the proxy DLL (keep a copy of the previous one)
    prev = TARGET_DLL + ".prev"
    if os.path.exists(TARGET_DLL) and not os.path.exists(prev):
        shutil.copy2(TARGET_DLL, prev)
        log("previous DLL saved: %s" % prev)
    # Remove first in case a stale handle still holds it; tolerate failure.
    try:
        if os.path.exists(TARGET_DLL):
            os.remove(TARGET_DLL)
    except OSError as exc:
        log("warning: could not remove old DLL (%s); trying overwrite" % exc)
    shutil.copy2(SOURCE_DLL, TARGET_DLL)
    log("proxy DLL installed: %s (%d bytes)" % (TARGET_DLL, os.path.getsize(TARGET_DLL)))

    # 3. install the tray toggle
    shutil.copy2(SOURCE_EXE, TARGET_EXE)
    register_autostart()
    log("tray installed: %s" % TARGET_EXE)
    log("autostart: HKCU\\%s\\%s" % (RUN_KEY, APP_NAME))

    if no_start:
        log("")
        log("--no-start: start LumeShell.exe and %s manually." % (APP_NAME + ".exe"))
        return 0

    # 4. bring everything back up
    start(os.path.join(LUME, "LumeShell.exe"))
    log("Lume restarted; waiting for windows ...")
    time.sleep(5)
    start(TARGET_EXE)
    log("tray started")
    log("")
    log("To enable always-on-top: click the tray icon (or run '%s --on')." % APP_NAME)
    log("It is OFF by default; right-click the tray for more options.")
    return 0


def remove() -> int:
    subprocess.run(["taskkill", "/IM", APP_NAME + ".exe", "/F"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=0x08000000)
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
        log("autostart removed")
    except FileNotFoundError:
        pass
    except OSError as exc:
        log("autostart removal: %s" % exc)
    if os.path.isfile(TARGET_EXE):
        try:
            os.remove(TARGET_EXE)
            log("removed: %s" % TARGET_EXE)
        except OSError as exc:
            log("could not remove exe (is it running?): %s" % exc)
    # Turning the feature off restores normal Dock layering.
    flag = os.path.join(INSTALL_DIR, "dock_top.txt")
    if os.path.exists(flag):
        os.remove(flag)
        log("feature switched off")
    log("The proxy DLL is kept (it also serves the brightness integration).")
    return 0


if __name__ == "__main__":
    if "--remove" in sys.argv:
        sys.exit(remove())
    sys.exit(install(no_start="--no-start" in sys.argv))
