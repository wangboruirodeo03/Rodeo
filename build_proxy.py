"""Build dxva2.dll, a drop-in proxy for Lume's native brightness calls.

The proxy exports the five dxva2 functions LumeShell.exe imports: two are
implemented through the HID bridge, three are forwarded to the real DLL.
TinyCC (pip install tinycc) is enough; no Visual Studio is required.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = os.path.join(HERE, "dxva2_proxy.c")
TARGET = os.path.join(HERE, "dxva2.dll")


def main() -> int:
    try:
        import tinycc
    except ImportError:
        print("tinycc is required: pip install tinycc")
        return 1
    compiler = tinycc.find_tcc_path()
    cmd = [compiler, "-shared", "-rdynamic", "-o", TARGET, SOURCE,
           "-lkernel32", "-luser32"]
    print(" ".join(cmd))
    result = subprocess.run(cmd, cwd=HERE)
    if result.returncode:
        return result.returncode
    print("built:", TARGET)
    return 0


if __name__ == "__main__":
    sys.exit(main())
