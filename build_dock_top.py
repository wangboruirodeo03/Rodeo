"""Build LumeDockTop.exe: the tray toggle for Lume's Dock always-on-top mode."""
from __future__ import annotations

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "LumeDockTop"


def main() -> int:
    icon = os.path.join(HERE, "assets", "dock_top.ico")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--noconsole",
        "--name", NAME,
        "--icon", icon,
        "--add-data", icon + os.pathsep + "assets",
        "--clean",
        "--noconfirm",
        os.path.join(HERE, "LumeDockTop.py"),
    ]
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=HERE)
    if result.returncode != 0:
        return result.returncode
    out = os.path.join(HERE, "dist", NAME + ".exe")
    if not os.path.isfile(out):
        return 1
    print("built:", out, "(%d bytes)" % os.path.getsize(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
