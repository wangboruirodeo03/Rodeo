"""Package the Lume brightness integration into one portable installer exe.

Produces dist/StudioBrightnessLumeSetup.exe, a self-contained console program
that installs (or removes) the brightness bridge and the dxva2 proxy.  The
bridge exe and proxy DLL are embedded, so a single file is enough to install
the whole integration on another machine.
"""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(HERE, "dist")
NAME = "StudioBrightnessLumeSetup"


def main() -> int:
    bridge = os.path.join(DIST, "StudioBrightnessBridge.exe")
    dock_tray = os.path.join(DIST, "LumeDockTop.exe")
    proxy = os.path.join(HERE, "dxva2.dll")
    for path in (bridge, proxy):
        if not os.path.isfile(path):
            print("missing:", path)
            return 1

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--console",
        "--name", NAME,
        "--clean",
        "--noconfirm",
        "--add-binary", proxy + os.pathsep + ".",
        "--add-data", bridge + os.pathsep + ".",
        os.path.join(HERE, "portable_setup.py"),
    ]
    if os.path.isfile(dock_tray):
        cmd.insert(-1, "--add-data")
        cmd.insert(-1, dock_tray + os.pathsep + ".")
        print("embedding dock tray:", dock_tray)
    else:
        print("note: %s not built yet; the setup exe will skip the dock tray." % dock_tray)
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=HERE)
    if result.returncode != 0:
        return result.returncode
    out = os.path.join(DIST, NAME + ".exe")
    print("built:", out, "(%d bytes)" % os.path.getsize(out) if os.path.isfile(out) else "")
    return 0 if os.path.isfile(out) else 1


if __name__ == "__main__":
    sys.exit(main())
