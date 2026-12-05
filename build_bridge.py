"""Build the headless StudioBrightnessBridge.exe used by Lume Control Center."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(HERE, "lume_bridge.py")
DIST = os.path.join(HERE, "dist")


def main() -> int:
    os.makedirs(DIST, exist_ok=True)
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--onefile",
        "--noconsole",
        "--name", "StudioBrightnessBridge",
        "--hidden-import", "hid",
        "--clean",
        "--distpath", DIST,
        "--workpath", os.path.join(HERE, "build_bridge"),
        "--specpath", HERE,
        ENTRY,
    ]
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=HERE)
    if result.returncode:
        return result.returncode
    print("built:", os.path.join(DIST, "StudioBrightnessBridge.exe"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
