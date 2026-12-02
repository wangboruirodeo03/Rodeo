#!/usr/bin/env python3
"""Build a single-file Windows exe with PyInstaller.

Usage:
    pip install pyinstaller
    python build_exe.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ICON = os.path.join(HERE, "assets", "brightness.ico")
ENTRY = os.path.join(HERE, "main.py")


def main():
    if sys.platform != "win32":
        print("This build script targets Windows only.", file=sys.stderr)
        return 1

    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--noconsole",
        "--name", "StudioBrightnessTray",
        "--icon", ICON,
        "--add-data", f"{os.path.join(HERE, 'assets')}{os.pathsep}assets",
        "--hidden-import", "hid",
        "--clean",
        ENTRY,
    ]
    print("Running:", " ".join(cmd))
    result = subprocess.run(cmd, cwd=HERE)
    if result.returncode == 0:
        exe = os.path.join(HERE, "dist", "StudioBrightnessTray.exe")
        print(f"\nBuild succeeded: {exe}")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
