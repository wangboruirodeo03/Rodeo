"""Install the dxva2 proxy into the Lume application directory.

No Lume file is modified: one new DLL is placed next to LumeShell.exe.
Remove it (and restart Lume) to undo the integration completely.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LUME = os.environ.get("LUME_DIR", r"D:\lume")
FILES = ("dxva2.dll",)


def main() -> int:
    if not os.path.isdir(LUME):
        print("Lume directory not found:", LUME)
        return 1
    for name in FILES:
        source = os.path.join(HERE, name)
        if not os.path.isfile(source):
            print("missing:", source)
            print("run build_proxy.py first")
            return 1
        target = os.path.join(LUME, name)
        if os.path.exists(target):
            shutil.copy2(target, target + ".backup")
            print("backed up existing:", target)
        shutil.copy2(source, target)
        print("installed:", target)
    print("Restart Lume to activate the Studio Display brightness bridge.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
