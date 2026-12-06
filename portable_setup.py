"""Portable installer for the Studio Display brightness integration for Lume.

Usage (after packaging with build_portable.py, or directly from the repo):

    StudioBrightnessLumeSetup.exe            # install everything
    StudioBrightnessLumeSetup.exe status     # show what is installed
    StudioBrightnessLumeSetup.exe uninstall  # remove everything

What "install" does (per-user, no admin rights):
  1. Copies StudioBrightnessBridge.exe to %LOCALAPPDATA%\\StudioBrightnessBridge
     and registers a HKCU Run entry so it starts at sign-in, then starts it.
     The bridge reads/writes the Apple Studio Display over USB HID and serves
     http://127.0.0.1:37821 plus a small file channel for the DLL proxy.
  2. Copies LumeDockTop.exe (the "Dock always on top" tray toggle) to the same
     directory and registers its own HKCU Run entry.  Optional: skipped when
     the exe is not bundled.
  3. Drops dxva2.dll (our proxy) next to LumeShell.exe.  Lume loads it on the
     next start; its brightness slider then drives the Studio Display, and the
     DLL also keeps the Lume Dock above all windows while the tray toggle's
     flag file exists.
     Any existing dxva2.dll there is backed up first.

Nothing inside Lume is modified - delete the DLL (and restart Lume) to undo
step 2; run "uninstall" to undo both steps.
"""
from __future__ import annotations

import os
import shutil
import string
import subprocess
import sys
import time

APP_NAME = "StudioBrightnessBridge"
DOCK_TRAY_NAME = "LumeDockTop"
SETUP_NAME = "StudioBrightnessLumeSetup"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

# Resource location: PyInstaller onefile extracts to sys._MEIPASS, the plain
# script layout keeps everything next to this file.
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    HERE = sys._MEIPASS
else:
    HERE = os.path.dirname(os.path.abspath(__file__))

BRIDGE_SOURCE = os.path.join(HERE, APP_NAME + ".exe")
DOCK_TRAY_SOURCE = os.path.join(HERE, DOCK_TRAY_NAME + ".exe")
PROXY_SOURCE = os.path.join(HERE, "dxva2.dll")

# Env overrides exist so the installer can be exercised in a sandbox.
HOME_OVERRIDE = os.environ.get("STUDIO_BRIGHTNESS_HOME")
INSTALL_DIR = HOME_OVERRIDE or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_NAME
)
BRIDGE_TARGET = os.path.join(INSTALL_DIR, APP_NAME + ".exe")
DOCK_TRAY_TARGET = os.path.join(INSTALL_DIR, DOCK_TRAY_NAME + ".exe")

LUME_CANDIDATES = (
    r"D:\lume",
    r"C:\Program Files\Lume",
    r"C:\Program Files (x86)\Lume",
    os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs", "Lume"),
    os.path.join(os.environ.get("LOCALAPPDATA") or "", "Lume"),
)


def log(message: str) -> None:
    print(message, flush=True)


def parse_args(argv: list[str]) -> tuple[str, str | None, bool]:
    action = "install"
    lume_dir: str | None = os.environ.get("LUME_DIR")
    no_start = False
    positional: list[str] = []
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--lume-dir":
            index += 1
            if index < len(argv):
                lume_dir = argv[index]
        elif arg.startswith("--lume-dir="):
            lume_dir = arg.split("=", 1)[1]
        elif arg == "--no-start":
            no_start = True
        elif arg in ("install", "uninstall", "status"):
            action = arg
        elif arg in ("--uninstall", "--remove"):
            action = "uninstall"
        else:
            positional.append(arg)
        index += 1
    if positional and action == "install":
        # Unknown extra words are tolerated, but surface them once.
        log("note: ignoring extra arguments: %s" % " ".join(positional))
    return action, lume_dir, no_start


def open_run_key(write: bool = False):
    import winreg

    mode = winreg.KEY_WRITE if write else winreg.KEY_READ
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, mode)


def find_lume_dir(explicit: str | None) -> str | None:
    if explicit:
        if os.path.isfile(os.path.join(explicit, "LumeShell.exe")):
            return explicit
        log("error: no LumeShell.exe found in %s" % explicit)
        return None
    for candidate in LUME_CANDIDATES:
        if candidate and os.path.isfile(os.path.join(candidate, "LumeShell.exe")):
            return candidate
    # Last resort: scan fixed drives a few levels deep for LumeShell.exe.
    for drive in string.ascii_uppercase:
        root = "%s:\\" % drive
        if not os.path.isdir(root):
            continue
        for sub in ("Lume", "lume", "Apps\\Lume", "Program Files\\Lume"):
            probe = os.path.join(root, sub)
            if os.path.isfile(os.path.join(probe, "LumeShell.exe")):
                return probe
    return None


def stop_bridge() -> bool:
    stopped = False
    try:
        output = subprocess.run(
            ["taskkill", "/IM", APP_NAME + ".exe", "/F"],
            capture_output=True,
            text=True,
            creationflags=0x08000000,  # CREATE_NO_WINDOW
        )
        stopped = "SUCCESS" in (output.stdout or "").upper() or output.returncode == 0
    except Exception:
        pass
    return stopped


def start_bridge() -> None:
    subprocess.Popen(
        [BRIDGE_TARGET],
        creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS | NEW_PROCESS_GROUP
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def bridge_health(timeout: float = 6.0) -> dict | None:
    import json
    import urllib.request

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(
                "http://127.0.0.1:37821/brightness", timeout=2
            ) as response:
                return json.loads(response.read().decode("utf-8"))
        except Exception:
            time.sleep(0.4)
    return None


def install_bridge(no_start: bool) -> bool:
    if not os.path.isfile(BRIDGE_SOURCE):
        log("error: missing bundled %s" % BRIDGE_SOURCE)
        return False
    os.makedirs(INSTALL_DIR, exist_ok=True)
    stop_bridge()
    shutil.copy2(BRIDGE_SOURCE, BRIDGE_TARGET)
    with open_run_key(True) as key:
        import winreg

        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, '"%s"' % BRIDGE_TARGET)
    log("bridge installed: %s" % BRIDGE_TARGET)
    log("bridge autostart: HKCU\\%s\\%s" % (RUN_KEY, APP_NAME))
    if no_start:
        log("bridge start skipped (--no-start)")
        return True
    start_bridge()
    health = bridge_health()
    if health is None:
        log("warning: bridge did not answer on 127.0.0.1:37821 yet")
        log("        (it will retry every sign-in; check bridge.log)")
        return True
    if health.get("available"):
        log("bridge verified: Studio Display brightness = %s%%" % health.get("level"))
    else:
        log("bridge running, but no Studio Display was detected:")
        log("  %s" % health.get("error", "unknown error"))
    return True


def install_dock_tray() -> bool:
    """Install the 'Dock always on top' tray toggle (optional component)."""
    if not os.path.isfile(DOCK_TRAY_SOURCE):
        log("dock tray not bundled - skipping (brightness still works)")
        return True
    os.makedirs(INSTALL_DIR, exist_ok=True)
    stop_dock_tray()
    shutil.copy2(DOCK_TRAY_SOURCE, DOCK_TRAY_TARGET)
    with open_run_key(True) as key:
        import winreg

        winreg.SetValueEx(key, DOCK_TRAY_NAME, 0, winreg.REG_SZ,
                          '"%s"' % DOCK_TRAY_TARGET)
    log("dock tray installed: %s" % DOCK_TRAY_TARGET)
    log("dock tray autostart: HKCU\\%s\\%s" % (RUN_KEY, DOCK_TRAY_NAME))
    subprocess.Popen(
        [DOCK_TRAY_TARGET],
        creationflags=0x00000008 | 0x00000200,  # DETACHED_PROCESS | NEW_PROCESS_GROUP
        close_fds=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return True


def stop_dock_tray() -> None:
    try:
        subprocess.run(
            ["taskkill", "/IM", DOCK_TRAY_NAME + ".exe", "/F"],
            capture_output=True,
            text=True,
            creationflags=0x08000000,
        )
    except Exception:
        pass


def install_proxy(lume_dir: str | None) -> bool:
    if not lume_dir:
        log("error: Lume directory not found (use --lume-dir)")
        return False
    if not os.path.isfile(PROXY_SOURCE):
        log("error: missing bundled %s" % PROXY_SOURCE)
        return False
    target = os.path.join(lume_dir, "dxva2.dll")
    if os.path.exists(target):
        backup = target + ".backup"
        if not os.path.exists(backup):
            shutil.copy2(target, backup)
            log("proxy backup: %s" % backup)
        else:
            log("proxy backup exists: %s" % backup)
    shutil.copy2(PROXY_SOURCE, target)
    log("proxy installed: %s" % target)
    log("restart Lume so it loads the proxy DLL.")
    return True


def uninstall_lume_dir() -> str | None:
    for candidate in LUME_CANDIDATES:
        if candidate:
            target = os.path.join(candidate, "dxva2.dll")
            backup = target + ".backup"
            if os.path.exists(target) or os.path.exists(backup):
                return candidate
    for drive in string.ascii_uppercase:
        root = "%s:\\" % drive
        if not os.path.isdir(root):
            continue
        for sub in ("Lume", "lume", "Apps\\Lume", "Program Files\\Lume"):
            candidate = os.path.join(root, sub)
            target = os.path.join(candidate, "dxva2.dll")
            backup = target + ".backup"
            if os.path.exists(target) or os.path.exists(backup):
                return candidate
    return None


def do_install(lume_dir: str | None, no_start: bool) -> int:
    log("== Studio Display brightness for Lume ==")
    ok = install_bridge(no_start)
    resolved = find_lume_dir(lume_dir)
    if resolved is None:
        log("warning: Lume not found - only the bridge was installed.")
        log("         re-run with --lume-dir <path> once Lume is installed.")
        return 0 if ok else 1
    log("Lume directory: %s" % resolved)
    ok = install_proxy(resolved) and ok
    ok = install_dock_tray() and ok
    log("done.")
    return 0 if ok else 1


def remove_proxy(lume: str) -> bool:
    """Remove the proxy DLL (restoring any backup); tolerate a locked file."""
    target = os.path.join(lume, "dxva2.dll")
    backup = target + ".backup"
    try:
        if os.path.exists(backup):
            if os.path.exists(target):
                os.remove(target)
            shutil.move(backup, target)
            log("proxy restored from backup: %s" % target)
        elif os.path.exists(target):
            os.remove(target)
            log("proxy removed: %s" % target)
        else:
            log("proxy was not present in %s" % lume)
        return True
    except PermissionError:
        log("the proxy DLL in %s is still loaded by Lume." % lume)
        log("close/quit Lume, then run uninstall again to finish cleanup.")
        return False


def do_uninstall(lume_dir: str | None) -> int:
    log("== removing Studio Display brightness integration ==")
    stop_dock_tray()
    stop_bridge()
    try:
        with open_run_key(True) as key:
            import winreg

            try:
                winreg.DeleteValue(key, DOCK_TRAY_NAME)
                log("dock tray autostart removed")
            except FileNotFoundError:
                pass
            winreg.DeleteValue(key, APP_NAME)
        log("autostart removed")
    except FileNotFoundError:
        log("autostart entry was not present")
    except Exception as exc:
        log("autostart removal failed: %s" % exc)
    if os.path.isdir(INSTALL_DIR):
        shutil.rmtree(INSTALL_DIR, ignore_errors=True)
        log("removed: %s" % INSTALL_DIR)
    lume = find_lume_dir(lume_dir) or uninstall_lume_dir()
    if lume:
        remove_proxy(lume)
        log("restart Lume to finish.")
    else:
        log("no Lume installation found - nothing to remove there.")
    log("done.")
    return 0


def do_status(lume_dir: str | None) -> int:
    log("== status ==")
    installed = os.path.isfile(BRIDGE_TARGET)
    run_value = None
    try:
        with open_run_key() as key:
            import winreg

            run_value = winreg.QueryValueEx(key, APP_NAME)[0]
    except FileNotFoundError:
        pass
    log("bridge exe : %s" % ("installed" if installed else "not installed"))
    log("autostart  : %s" % ("registered" if run_value else "not registered"))
    dock_installed = os.path.isfile(DOCK_TRAY_TARGET)
    dock_run = None
    try:
        with open_run_key() as key:
            import winreg

            dock_run = winreg.QueryValueEx(key, DOCK_TRAY_NAME)[0]
    except FileNotFoundError:
        pass
    flag = os.path.join(INSTALL_DIR, "dock_top.txt")
    log("dock tray  : %s%s" % (
        "installed" if dock_installed else "not installed",
        ", autostart registered" if dock_run else "",
    ))
    log("dock top   : %s" % ("ON (always above all windows)" if os.path.exists(flag)
                            else "off"))
    health = bridge_health(timeout=2.5) if installed else None
    if health is None:
        log("service    : not responding")
    elif health.get("available"):
        log("service    : running, brightness %s%%" % health.get("level"))
    else:
        log("service    : running, no Studio Display detected")
    lume = find_lume_dir(lume_dir) or uninstall_lume_dir()
    if lume:
        proxy = os.path.join(lume, "dxva2.dll")
        backup = proxy + ".backup"
        if os.path.isfile(proxy):
            marker = " (proxy; backup present)" if os.path.exists(backup) else " (proxy)"
        else:
            marker = " (backup only)" if os.path.exists(backup) else ""
        log("Lume dir   : %s%s" % (lume, marker))
    else:
        log("Lume dir   : not found")
    return 0


def main(argv: list[str]) -> int:
    action, lume_dir, no_start = parse_args(argv)
    if action == "install":
        return do_install(lume_dir, no_start)
    if action == "uninstall":
        return do_uninstall(lume_dir)
    if action == "status":
        return do_status(lume_dir)
    log(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
