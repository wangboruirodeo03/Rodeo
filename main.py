#!/usr/bin/env python3
"""Studio Brightness Tray - cross-platform brightness control for Apple Studio Display.

Usage:
    python main.py            launch the tray for the current OS
    python main.py get        print current brightness (CLI)
    python main.py set 60     set brightness to 60% (CLI)
    python main.py up / down [step]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _cli(args):
    from brightness_core import get_brightness, set_brightness, close_device
    cmd = args[0].lower()
    try:
        if cmd == "get":
            pct, raw = get_brightness()
            print(f"{pct} (raw={raw})")
        elif cmd == "set":
            pct, raw = set_brightness(int(args[1]))
            print(f"set to {pct} (raw={raw})")
        elif cmd in ("up", "down"):
            cur, _ = get_brightness()
            step = int(args[1]) if len(args) > 1 else 10
            pct = max(0, min(100, cur + (step if cmd == "up" else -step)))
            set_brightness(pct)
            print(f"{cur} -> {pct}")
        else:
            print(f"unknown command: {cmd}", file=sys.stderr)
            return 1
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        close_device()
    return 0


def main():
    if len(sys.argv) > 1:
        return _cli(sys.argv[1:])

    platform = sys.platform
    if platform == "win32":
        from tray_win import main as tray_main
    elif platform == "darwin":
        from tray_mac import main as tray_main
    elif platform.startswith("linux"):
        from tray_linux import main as tray_main
    else:
        print(f"Unsupported platform: {platform}", file=sys.stderr)
        return 1
    tray_main()
    return 0


if __name__ == "__main__":
    sys.exit(main())
