"""Lume Dock always-on-top toggle (native Win32 tray, no GUI dependencies).

The dxva2 proxy DLL next to LumeShell.exe drops z-order changes for Lume's
two Dock windows while this flag file exists:

    %LOCALAPPDATA%\\StudioBrightnessBridge\\dock_top.txt

This program provides the switch: a tray icon whose left click toggles the
mode, right click shows the menu (置顶开关 / 开机自启 / 退出).  While enabled it
also re-asserts TOPMOST every 2 s so the Dock stays above everything after a
Lume restart or Explorer rebuild.

CLI (headless, useful for verification / scripting):
    LumeDockTop.exe --on       enable and apply
    LumeDockTop.exe --off      disable and restore
    LumeDockTop.exe --status   print flag + Dock window states
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
import struct
import sys
import winreg

APP_NAME = "LumeDockTop"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

USER32 = ctypes.WinDLL("user32", use_last_error=True)
SHELL32 = ctypes.WinDLL("shell32", use_last_error=True)
KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)

# --- constants --------------------------------------------------------------
WM_TRAY = 0x0400 + 1
WM_TIMER = 0x0113
WM_COMMAND = 0x0111
WM_LBUTTONUP = 0x0202
WM_RBUTTONUP = 0x0205
WM_DESTROY = 0x0002
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 0x1, 0x2, 0x4
MF_STRING, MF_CHECKED, MF_SEPARATOR = 0x0000, 0x0008, 0x0800
TPM_LEFTALIGN, TPM_RIGHTBUTTON = 0x0000, 0x0002
IDM_TOGGLE, IDM_AUTOSTART, IDM_EXIT = 1001, 1002, 1003
TRAY_RETRY_TIMER, WATCH_TIMER = 2, 3
GW_OWNER = 4
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE, SWP_NOOWNERZORDER = 0x0002, 0x0001, 0x0010, 0x0080
SWP_BASE = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOOWNERZORDER
IMAGE_ICON = 1
LR_LOADFROMFILE, LR_DEFAULTSIZE = 0x0008, 0x0040
ERROR_ALREADY_EXISTS = 183

DOCK_CLASSES = ("LumeNativeDesktopDock", "LumeNativeDesktopDockBar")
GLASS_CLASS = "LumeSharedMaterialSurfaceV1"

if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    _HERE = sys._MEIPASS
else:
    _HERE = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(_HERE, "assets", "dock_top.ico")
if not os.path.exists(ICON_PATH):
    ICON_PATH = os.path.join(_HERE, "dock_top.ico")

DATA_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "StudioBrightnessBridge",
)
FLAG_PATH = os.path.join(DATA_DIR, "dock_top.txt")
LOG_PATH = os.path.join(DATA_DIR, "dock_top.log")

# --- Win32 types ------------------------------------------------------------
LPARAM_T = ctypes.c_ssize_t
WPARAM_T = ctypes.c_size_t
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             WPARAM_T, LPARAM_T)
ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, LPARAM_T)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", ctypes.c_void_p), ("hbrBackground", ctypes.c_void_p),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class MSG(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                ("wParam", WPARAM_T), ("lParam", LPARAM_T),
                ("time", wintypes.DWORD), ("pt", wintypes.POINT)]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT), ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128), ("dwState", wintypes.DWORD),
                ("dwStateMask", wintypes.DWORD), ("szInfo", wintypes.WCHAR * 256),
                ("uTimeoutOrVersion", wintypes.UINT),
                ("szInfoTitle", wintypes.WCHAR * 64), ("dwInfoFlags", wintypes.DWORD),
                ("guidItem", ctypes.c_byte * 16), ("hBalloonIcon", wintypes.HICON)]


USER32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
USER32.RegisterClassW.restype = wintypes.ATOM
USER32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                   wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
USER32.CreateWindowExW.restype = wintypes.HWND
USER32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM_T, LPARAM_T]
USER32.DefWindowProcW.restype = ctypes.c_ssize_t
USER32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
USER32.SetWindowPos.restype = wintypes.BOOL
USER32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
USER32.GetWindowLongW.restype = wintypes.LONG
USER32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
USER32.GetWindow.restype = wintypes.HWND
USER32.EnumWindows.argtypes = [ENUM_PROC, LPARAM_T]
USER32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
USER32.GetClassNameW.restype = ctypes.c_int
USER32.CreateIconFromResourceEx.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                            wintypes.BOOL, wintypes.DWORD,
                                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
USER32.CreateIconFromResourceEx.restype = wintypes.HICON
USER32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
USER32.LoadImageW.restype = wintypes.HANDLE
USER32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
USER32.CreatePopupMenu.restype = wintypes.HMENU
USER32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                               wintypes.LPCWSTR]
USER32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                                  ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                  ctypes.c_void_p]
USER32.SetForegroundWindow.argtypes = [wintypes.HWND]
USER32.PostQuitMessage.argtypes = [ctypes.c_int]
USER32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
USER32.RegisterWindowMessageW.restype = wintypes.UINT
USER32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT,
                            ctypes.c_void_p]
USER32.SetTimer.restype = ctypes.c_size_t
USER32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
SHELL32.Shell_NotifyIconW.argtypes = [wintypes.DWORD,
                                      ctypes.POINTER(NOTIFYICONDATAW)]
SHELL32.Shell_NotifyIconW.restype = wintypes.BOOL
KERNEL32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
KERNEL32.CreateMutexW.restype = wintypes.HANDLE

h_instance = KERNEL32.GetModuleHandleW(None)
nid = None
h_icon = None
hwnd_main = None
WM_TASKBARCREATED = 0


def log(message: str) -> None:
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            import time
            handle.write("%s %s\n" % (time.strftime("%H:%M:%S"), message))
        if os.path.getsize(LOG_PATH) > 128 * 1024:
            with open(LOG_PATH, "w"):
                pass
    except OSError:
        pass


def load_icon():
    """High-res ICO entry -> HICON (Win11 tray renders ICO bitmap handles)."""
    try:
        with open(ICON_PATH, "rb") as handle:
            ico = handle.read()
        count = struct.unpack_from("<H", ico, 4)[0]
        best = None
        for index in range(count):
            width = struct.unpack_from("<B", ico, 6 + index * 16)[0] or 256
            size, offset = struct.unpack_from("<II", ico, 6 + index * 16 + 8)
            if best is None or width > best[0]:
                best = (width, size, offset)
        if best:
            dib = ico[best[2]:best[2] + best[1]]
            handle = USER32.CreateIconFromResourceEx(dib, len(dib), True,
                                                     0x00030000, best[0],
                                                     best[0], 0)
            if handle:
                return handle
    except (OSError, struct.error):
        pass
    return USER32.LoadImageW(None, ICON_PATH, IMAGE_ICON, 32, 32,
                            LR_LOADFROMFILE | LR_DEFAULTSIZE)


def enabled() -> bool:
    return os.path.isfile(FLAG_PATH)


def set_enabled(value: bool) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    if value:
        with open(FLAG_PATH, "w", encoding="ascii") as handle:
            handle.write("1")
    elif os.path.exists(FLAG_PATH):
        os.remove(FLAG_PATH)


def find_dock_windows() -> tuple[list[int], list[int]]:
    """Return (Dock root windows, Dock-owned glass surfaces)."""
    found: dict[int, str] = {}

    @ENUM_PROC
    def callback(hwnd, _lparam):
        buf = ctypes.create_unicode_buffer(64)
        if USER32.GetClassNameW(hwnd, buf, 64):
            cls = buf.value
            if cls in DOCK_CLASSES or cls == GLASS_CLASS:
                found[hwnd] = cls
        return True

    USER32.EnumWindows(callback, 0)
    docks = [hwnd for hwnd, cls in found.items() if cls in DOCK_CLASSES]
    # Glass belongs to the Dock only if its owner chain reaches a Dock window.
    glass = []
    dock_set = set(docks)
    for hwnd, cls in found.items():
        if cls != GLASS_CLASS:
            continue
        owner = USER32.GetWindow(hwnd, GW_OWNER)
        depth = 0
        while owner and depth < 8:
            if owner in dock_set:
                glass.append(hwnd)
                break
            owner = USER32.GetWindow(owner, GW_OWNER)
            depth += 1
    return docks, glass


def apply_z_order(on: bool) -> int:
    """Place Dock roots in the topmost band (or release everything to Lume).

    Only the two Dock roots are promoted: Lume's KeepOwnedGlassBelow(bar)
    follows the bar into the topmost band automatically on the next restack.
    Promoting the glass ourselves would put it ON TOP of the Dock icons.
    """
    docks, glass = find_dock_windows()
    if not docks:
        return 0
    if on:
        for hwnd in docks:
            USER32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_BASE)
        return len(docks)
    for hwnd in glass + docks:
        USER32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_BASE)
    return len(glass + docks)


def enforce(on: bool) -> int:
    """Apply the mode, returning the number of Dock windows touched."""
    set_enabled(on)
    count = apply_z_order(on)
    log("%s (windows=%d)" % ("enable" if on else "disable", count))
    return count


def update_tip() -> None:
    global nid
    if nid:
        nid.uFlags = NIF_TIP
        nid.szTip = "Lume Dock 置顶：%s" % ("开（总在最前）" if enabled() else "关")
        SHELL32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))


def is_autostart() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_NAME)
        return "lumedocktop" in value.lower()
    except OSError:
        return False


def set_autostart(value: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                        winreg.KEY_SET_VALUE) as key:
        if value:
            command = '"%s"' % os.path.abspath(sys.executable)
            winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, APP_NAME)
            except FileNotFoundError:
                pass


def add_tray_icon() -> bool:
    if not nid or not nid.hWnd:
        return False
    return bool(SHELL32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))


@WNDPROC
def main_proc(hwnd, msg, wparam, lparam):
    global WM_TASKBARCREATED
    if WM_TASKBARCREATED and msg == WM_TASKBARCREATED:
        add_tray_icon()
        return 0
    if msg == WM_TIMER:
        if wparam == TRAY_RETRY_TIMER:
            if add_tray_icon():
                USER32.KillTimer(hwnd, TRAY_RETRY_TIMER)
            return 0
        if wparam == WATCH_TIMER:
            if enabled():
                # Re-assert after Lume restarts or when another app restacks.
                docks, _glass = find_dock_windows()
                count = 0
                for window in docks:
                    if not (USER32.GetWindowLongW(window, GWL_EXSTYLE) & WS_EX_TOPMOST):
                        USER32.SetWindowPos(window, HWND_TOPMOST, 0, 0, 0, 0,
                                            SWP_BASE)
                        count += 1
                if count:
                    log("re-asserted topmost on %d window(s)" % count)
            return 0
    if msg == WM_TRAY:
        event = lparam & 0xFFFF
        if event == WM_LBUTTONUP:
            enforce(not enabled())
            update_tip()
        elif event == WM_RBUTTONUP:
            menu = USER32.CreatePopupMenu()
            flags = MF_STRING | (MF_CHECKED if enabled() else 0)
            USER32.AppendMenuW(menu, flags, IDM_TOGGLE, "Dock 总在最前")
            flags_auto = MF_STRING | (MF_CHECKED if is_autostart() else 0)
            USER32.AppendMenuW(menu, flags_auto, IDM_AUTOSTART, "开机自启")
            USER32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            USER32.AppendMenuW(menu, MF_STRING, IDM_EXIT, "退出")
            point = POINT()
            USER32.GetCursorPos(ctypes.byref(point))
            USER32.SetForegroundWindow(hwnd)
            USER32.TrackPopupMenu(menu, TPM_LEFTALIGN | TPM_RIGHTBUTTON,
                                  point.x, point.y, 0, hwnd, None)
            USER32.DestroyMenu(menu)
        return 0
    if msg == WM_COMMAND:
        command = wparam & 0xFFFF
        if command == IDM_TOGGLE:
            enforce(not enabled())
            update_tip()
        elif command == IDM_AUTOSTART:
            set_autostart(not is_autostart())
        elif command == IDM_EXIT:
            USER32.PostQuitMessage(0)
        return 0
    if msg == WM_DESTROY:
        USER32.PostQuitMessage(0)
        return 0
    return USER32.DefWindowProcW(hwnd, msg, wparam, lparam)


def status() -> int:
    print("flag:", "on" if enabled() else "off")
    print("autostart:", "on" if is_autostart() else "off")
    docks, glass = find_dock_windows()
    print("dock roots: %d, glass: %d" % (len(docks), len(glass)))
    for hwnd in docks + glass:
        buf = ctypes.create_unicode_buffer(64)
        USER32.GetClassNameW(hwnd, buf, 64)
        topmost = bool(USER32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOPMOST)
        print("  hwnd=%s class=%s topmost=%s" % (hwnd, buf.value, topmost))
    return 0


def main(argv: list[str]) -> int:
    global nid, h_icon, hwnd_main, WM_TASKBARCREATED

    if "--status" in argv:
        return status()
    if "--on" in argv or "--off" in argv:
        on = "--on" in argv
        print("windows:", enforce(on))
        return 0

    WM_TASKBARCREATED = USER32.RegisterWindowMessageW("TaskbarCreated")
    ctypes.set_last_error(0)
    KERNEL32.CreateMutexW(None, True, "Local\\LumeDockTop_Single")
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return 0
    try:
        shcore = ctypes.WinDLL("shcore")
        shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            USER32.SetProcessDPIAware()
        except Exception:
            pass

    h_icon = load_icon()
    wc = WNDCLASSW()
    wc.lpfnWndProc = main_proc
    wc.hInstance = h_instance
    wc.hIcon = h_icon
    wc.lpszClassName = "LumeDockTopMainClass"
    USER32.RegisterClassW(ctypes.byref(wc))
    hwnd_main = USER32.CreateWindowExW(
        0, "LumeDockTopMainClass", "LumeDockTop", 0,
        -100, -100, 1, 1, None, None, h_instance, None)

    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd_main
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = WM_TRAY
    nid.hIcon = h_icon
    nid.szTip = "Lume Dock 置顶"
    if not add_tray_icon():
        USER32.SetTimer(hwnd_main, TRAY_RETRY_TIMER, 1500, None)
    USER32.SetTimer(hwnd_main, WATCH_TIMER, 2000, None)
    update_tip()
    if enabled():
        apply_z_order(True)  # restore the saved choice at sign-in

    message = MSG()
    while USER32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        USER32.TranslateMessage(ctypes.byref(message))
        USER32.DispatchMessageW(ctypes.byref(message))
    SHELL32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
