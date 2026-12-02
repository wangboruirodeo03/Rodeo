"""Taskbar tray brightness control for Apple Studio Display (Win32 native, no GUI deps)."""
import ctypes
from ctypes import wintypes
import math
import os
import struct
import sys
import threading
import winreg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from brightness_core import get_brightness, set_brightness

USER32 = ctypes.WinDLL('user32', use_last_error=True)
SHELL32 = ctypes.WinDLL('shell32', use_last_error=True)
GDI32 = ctypes.WinDLL('gdi32', use_last_error=True)
KERNEL32 = ctypes.WinDLL('kernel32', use_last_error=True)
GDIPLUS = ctypes.WinDLL('gdiplus', use_last_error=True)


class GdiplusStartupInput(ctypes.Structure):
    _fields_ = [('GdiplusVersion', wintypes.UINT),
                ('DebugEventCallback', ctypes.c_void_p),
                ('SuppressBackgroundThread', wintypes.BOOL),
                ('SuppressExternalCodecs', wintypes.BOOL)]


GDIPLUS.GdiplusStartup.argtypes = [ctypes.POINTER(ctypes.c_size_t),
                                   ctypes.POINTER(GdiplusStartupInput), ctypes.c_void_p]
GDIPLUS.GdiplusStartup.restype = ctypes.c_int
GDIPLUS.GdipCreateFromHDC.argtypes = [wintypes.HDC, ctypes.POINTER(ctypes.c_void_p)]
GDIPLUS.GdipCreateFromHDC.restype = ctypes.c_int
GDIPLUS.GdipSetSmoothingMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
GDIPLUS.GdipSetSmoothingMode.restype = ctypes.c_int
GDIPLUS.GdipCreateSolidFill.argtypes = [wintypes.UINT, ctypes.POINTER(ctypes.c_void_p)]
GDIPLUS.GdipCreateSolidFill.restype = ctypes.c_int
GDIPLUS.GdipFillEllipse.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                    ctypes.c_float, ctypes.c_float,
                                    ctypes.c_float, ctypes.c_float]
GDIPLUS.GdipFillEllipse.restype = ctypes.c_int
GDIPLUS.GdipDeleteBrush.argtypes = [ctypes.c_void_p]
GDIPLUS.GdipDeleteBrush.restype = ctypes.c_int
GDIPLUS.GdipDeleteGraphics.argtypes = [ctypes.c_void_p]
GDIPLUS.GdipDeleteGraphics.restype = ctypes.c_int
GDIPLUS.GdipFillRectangle.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                      ctypes.c_float, ctypes.c_float,
                                      ctypes.c_float, ctypes.c_float]
GDIPLUS.GdipFillRectangle.restype = ctypes.c_int
GDIPLUS.GdipCreatePen1.argtypes = [wintypes.UINT, ctypes.c_float, ctypes.c_int,
                                   ctypes.POINTER(ctypes.c_void_p)]
GDIPLUS.GdipCreatePen1.restype = ctypes.c_int
GDIPLUS.GdipSetPenStartCap.argtypes = [ctypes.c_void_p, ctypes.c_int]
GDIPLUS.GdipSetPenStartCap.restype = ctypes.c_int
GDIPLUS.GdipSetPenEndCap.argtypes = [ctypes.c_void_p, ctypes.c_int]
GDIPLUS.GdipSetPenEndCap.restype = ctypes.c_int
GDIPLUS.GdipDrawLine.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                 ctypes.c_float, ctypes.c_float,
                                 ctypes.c_float, ctypes.c_float]
GDIPLUS.GdipDrawLine.restype = ctypes.c_int
GDIPLUS.GdipDeletePen.argtypes = [ctypes.c_void_p]
GDIPLUS.GdipDeletePen.restype = ctypes.c_int

_gdiplus_token = ctypes.c_size_t(0)
try:
    _gdi_in = GdiplusStartupInput()
    _gdi_in.GdiplusVersion = 1
    GDIPLUS.GdiplusStartup(ctypes.byref(_gdiplus_token), ctypes.byref(_gdi_in), None)
except Exception:
    pass

# PyInstaller onefile unpacks bundled data into sys._MEIPASS.
if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
    _HERE = sys._MEIPASS
else:
    _HERE = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(_HERE, 'assets', 'brightness.ico')
if not os.path.exists(ICON_PATH):
    ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'brightness.ico')
APP_NAME = 'StudioBrightnessTray'
WM_TRAY = 0x0400 + 1
WM_APP_SHOW = 0x0400 + 2
WM_APP_EXIT = 0x0400 + 3
ERROR_ALREADY_EXISTS = 183
TRAY_RETRY_TIMER = 2
WM_TASKBARCREATED = 0  # runtime: RegisterWindowMessageW('TaskbarCreated')
IDM_OPEN = 1001
IDM_UP = 1002
IDM_DOWN = 1003
IDM_AUTOSTART = 1004
IDM_EXIT = 1005
WM_PAINT = 0x000F
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_TIMER = 0x0113
WM_COMMAND = 0x0111
WM_ACTIVATE = 0x0006
WM_ERASEBKGND = 0x0014
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_MOUSEMOVE = 0x0200
WM_RBUTTONUP = 0x0205
WM_MOUSEWHEEL = 0x020A
WM_SETCURSOR = 0x0020
WS_POPUP = 0x80000000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_TOPMOST = 0x00000008
CS_DROPSHADOW = 0x00020000
TRANSPARENT = 1
COLOR_HIGHLIGHT = 13
WS_EX_LAYERED = 0x00080000
LWA_ALPHA = 0x00000002
UI_ALPHA = 195
TPM_LEFTALIGN = 0x0000
TPM_RIGHTBUTTON = 0x0002
MF_STRING = 0x0000
MF_CHECKED = 0x0008
MF_SEPARATOR = 0x0800
IMAGE_ICON = 1
IDC_ARROW = 32512
LR_LOADFROMFILE = 0x0008
LR_DEFAULTSIZE = 0x0040
HWND_TOPMOST = -1
SWP_SHOWWINDOW = 0x0040
SPI_GETWORKAREA = 0x0030

POPUP_W, POPUP_H = 244, 86
ROUND_R = 24
TRACK_X, TRACK_W, TRACK_H = 30, POPUP_W - 60, 5
TRACK_Y = 62

LPARAM_T = ctypes.c_ssize_t
WPARAM_T = ctypes.c_size_t
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             WPARAM_T, LPARAM_T)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [('style', wintypes.UINT), ('lpfnWndProc', WNDPROC),
                ('cbClsExtra', ctypes.c_int), ('cbWndExtra', ctypes.c_int),
                ('hInstance', wintypes.HINSTANCE), ('hIcon', wintypes.HICON),
                ('hCursor', ctypes.c_void_p), ('hbrBackground', ctypes.c_void_p),
                ('lpszMenuName', wintypes.LPCWSTR), ('lpszClassName', wintypes.LPCWSTR)]


class MSG(ctypes.Structure):
    _fields_ = [('hwnd', wintypes.HWND), ('message', wintypes.UINT),
                ('wParam', WPARAM_T), ('lParam', LPARAM_T),
                ('time', wintypes.DWORD), ('pt', wintypes.POINT)]


class POINT(ctypes.Structure):
    _fields_ = [('x', ctypes.c_long), ('y', ctypes.c_long)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [('hdc', wintypes.HDC), ('fErase', wintypes.BOOL),
                ('rcPaint', wintypes.RECT), ('fRestore', wintypes.BOOL),
                ('fIncUpdate', wintypes.BOOL), ('rgbReserved', ctypes.c_byte * 32)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.DWORD), ('hWnd', wintypes.HWND),
                ('uID', wintypes.UINT), ('uFlags', wintypes.UINT),
                ('uCallbackMessage', wintypes.UINT), ('hIcon', wintypes.HICON),
                ('szTip', wintypes.WCHAR * 128), ('dwState', wintypes.DWORD),
                ('dwStateMask', wintypes.DWORD), ('szInfo', wintypes.WCHAR * 256),
                ('uTimeoutOrVersion', wintypes.UINT),
                ('szInfoTitle', wintypes.WCHAR * 64), ('dwInfoFlags', wintypes.DWORD),
                ('guidItem', ctypes.c_byte * 16), ('hBalloonIcon', wintypes.HICON)]


NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x1
NIF_ICON = 0x2
NIF_TIP = 0x4

USER32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                              ctypes.c_int, ctypes.c_int, wintypes.UINT]
USER32.LoadImageW.restype = wintypes.HANDLE
KERNEL32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
KERNEL32.CreateMutexW.restype = wintypes.HANDLE
USER32.LoadCursorW.argtypes = [wintypes.HINSTANCE, ctypes.c_void_p]
USER32.LoadCursorW.restype = ctypes.c_void_p
USER32.SetCursor.argtypes = [ctypes.c_void_p]
USER32.SetCursor.restype = ctypes.c_void_p
USER32.GetDpiForWindow.argtypes = [wintypes.HWND]
USER32.GetDpiForWindow.restype = wintypes.UINT
USER32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
USER32.RegisterClassW.restype = wintypes.ATOM
USER32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                   wintypes.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                   wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
USER32.CreateWindowExW.restype = wintypes.HWND
USER32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM_T, LPARAM_T]
USER32.DefWindowProcW.restype = ctypes.c_ssize_t
USER32.BeginPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
USER32.BeginPaint.restype = wintypes.HDC
USER32.EndPaint.argtypes = [wintypes.HWND, ctypes.POINTER(PAINTSTRUCT)]
USER32.EndPaint.restype = wintypes.BOOL
USER32.InvalidateRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT), wintypes.BOOL]
USER32.InvalidateRect.restype = wintypes.BOOL
USER32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
USER32.GetClientRect.restype = wintypes.BOOL
USER32.SetCapture.argtypes = [wintypes.HWND]
USER32.SetCapture.restype = wintypes.HWND
USER32.ReleaseCapture.restype = wintypes.BOOL
USER32.GetSysColor.argtypes = [ctypes.c_int]
USER32.GetSysColor.restype = wintypes.DWORD
SHELL32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
SHELL32.Shell_NotifyIconW.restype = wintypes.BOOL
SHELL32.ExtractIconExW.argtypes = [wintypes.LPCWSTR, ctypes.c_int,
                                   ctypes.POINTER(wintypes.HICON),
                                   ctypes.POINTER(wintypes.HICON), wintypes.UINT]
SHELL32.ExtractIconExW.restype = wintypes.UINT
USER32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
USER32.GetCursorPos.restype = wintypes.BOOL
USER32.CreatePopupMenu.restype = wintypes.HMENU
USER32.AppendMenuW.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR]
USER32.AppendMenuW.restype = wintypes.BOOL
USER32.TrackPopupMenu.argtypes = [wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wintypes.HWND, ctypes.c_void_p]
USER32.TrackPopupMenu.restype = wintypes.BOOL
USER32.DestroyMenu.argtypes = [wintypes.HMENU]
USER32.SetForegroundWindow.argtypes = [wintypes.HWND]
USER32.SetForegroundWindow.restype = wintypes.BOOL
USER32.PostQuitMessage.argtypes = [ctypes.c_int]
USER32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM_T, LPARAM_T]
USER32.SendMessageW.restype = ctypes.c_ssize_t
USER32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
USER32.ShowWindow.restype = wintypes.BOOL
USER32.SetTimer.argtypes = [wintypes.HWND, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p]
USER32.SetTimer.restype = ctypes.c_size_t
USER32.KillTimer.argtypes = [wintypes.HWND, ctypes.c_size_t]
USER32.KillTimer.restype = wintypes.BOOL
USER32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
USER32.RegisterWindowMessageW.restype = wintypes.UINT
USER32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
USER32.GetWindowRect.restype = wintypes.BOOL
USER32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
USER32.SetWindowPos.restype = wintypes.BOOL
USER32.SetWindowRgn.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
USER32.SetWindowRgn.restype = ctypes.c_int
USER32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.DWORD, wintypes.BYTE, wintypes.DWORD]
USER32.SetLayeredWindowAttributes.restype = wintypes.BOOL
USER32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
USER32.SystemParametersInfoW.restype = wintypes.BOOL

GDI32.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_int]
GDI32.CreateRoundRectRgn.restype = ctypes.c_void_p
GDI32.GetStockObject.argtypes = [ctypes.c_int]
GDI32.GetStockObject.restype = ctypes.c_void_p
GDI32.CreateSolidBrush.argtypes = [wintypes.DWORD]
GDI32.CreateSolidBrush.restype = ctypes.c_void_p
GDI32.CreatePen.argtypes = [ctypes.c_int, ctypes.c_int, wintypes.DWORD]
GDI32.CreatePen.restype = ctypes.c_void_p
GDI32.RoundRect.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                            ctypes.c_int, ctypes.c_int, ctypes.c_int]
GDI32.RoundRect.restype = wintypes.BOOL
GDI32.Ellipse.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
GDI32.Ellipse.restype = wintypes.BOOL
GDI32.MoveToEx.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]
GDI32.MoveToEx.restype = wintypes.BOOL
GDI32.LineTo.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
GDI32.LineTo.restype = wintypes.BOOL
GDI32.CreateFontW.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                              ctypes.c_int, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                              wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                              wintypes.DWORD, wintypes.LPCWSTR]
GDI32.CreateFontW.restype = ctypes.c_void_p
GDI32.SelectObject.argtypes = [wintypes.HDC, ctypes.c_void_p]
GDI32.SelectObject.restype = ctypes.c_void_p
GDI32.SetTextColor.argtypes = [wintypes.HDC, wintypes.DWORD]
GDI32.SetTextColor.restype = wintypes.DWORD
GDI32.SetBkMode.argtypes = [wintypes.HDC, ctypes.c_int]
GDI32.SetBkMode.restype = ctypes.c_int
GDI32.TextOutW.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.LPCWSTR, ctypes.c_int]
GDI32.TextOutW.restype = wintypes.BOOL
GDI32.GetTextExtentPoint32W.argtypes = [wintypes.HDC, wintypes.LPCWSTR, ctypes.c_int,
                                        ctypes.POINTER(wintypes.SIZE)]
GDI32.GetTextExtentPoint32W.restype = wintypes.BOOL
GDI32.DeleteObject.argtypes = [ctypes.c_void_p]
GDI32.DeleteObject.restype = wintypes.BOOL
GDI32.CreateCompatibleDC.argtypes = [wintypes.HDC]
GDI32.CreateCompatibleDC.restype = wintypes.HDC
GDI32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
GDI32.CreateCompatibleBitmap.restype = ctypes.c_void_p
GDI32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
GDI32.BitBlt.restype = wintypes.BOOL
USER32.GetDC.argtypes = [wintypes.HWND]
USER32.GetDC.restype = wintypes.HDC
USER32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
USER32.ReleaseDC.restype = ctypes.c_int
SRCCOPY = 0x00CC0020

h_instance = KERNEL32.GetModuleHandleW(None)
# LoadImageW fails on this .ico (1813) and ExtractIconExW's handle rendered
# blank in the Win11 tray. Build the icon from the ICO's largest DIB via
# CreateIconFromResourceEx so the tray gets a high-res source for crisp scaling.
USER32.CreateIconFromResourceEx.argtypes = [ctypes.c_void_p, wintypes.DWORD,
                                            wintypes.BOOL, wintypes.DWORD,
                                            ctypes.c_int, ctypes.c_int, wintypes.UINT]
USER32.CreateIconFromResourceEx.restype = wintypes.HICON
h_icon = None
try:
    with open(ICON_PATH, 'rb') as _f:
        _ico = _f.read()
    _n = struct.unpack_from('<H', _ico, 4)[0]
    _best = None
    for _i in range(_n):
        _w, _h = struct.unpack_from('<BB', _ico, 6 + _i * 16)
        _sz, _off = struct.unpack_from('<II', _ico, 6 + _i * 16 + 8)
        _dims = (_w or 256)
        if _best is None or _dims > _best[0]:
            _best = (_dims, _sz, _off)
    if _best:
        _dib = _ico[_best[2]:_best[2] + _best[1]]
        h_icon = USER32.CreateIconFromResourceEx(_dib, len(_dib), True,
                                                 0x00030000, _best[0], _best[0], 0)
except Exception:
    h_icon = None
if not h_icon:
    h_icon = USER32.LoadImageW(None, ICON_PATH, IMAGE_ICON, 32, 32,
                               LR_LOADFROMFILE | LR_DEFAULTSIZE)
h_cursor = USER32.LoadCursorW(None, ctypes.c_void_p(IDC_ARROW))
hwnd_main = None
hwnd_popup = None
nid = None
cur_pct = 50
dragging = False

# Async brightness writer: HID writes take ~10ms; keep them off the UI thread
# so slider dragging stays smooth. Only the latest requested value is written.
_write_cond = threading.Condition()
_write_target = None
_write_thread = None

# Double-buffer cache to avoid flicker during high-frequency drag repaints.
_buf_hdc = None
_buf_bmp = None
_buf_w = 0
_buf_h = 0


def _brightness_writer():
    """Background loop that writes the latest requested brightness to HID."""
    global _write_target
    last_written = None
    while True:
        with _write_cond:
            while _write_target is None:
                _write_cond.wait()
            target = _write_target
            _write_target = None
        if target == last_written:
            continue
        try:
            set_brightness(target)
            last_written = target
        except Exception:
            pass


def request_write(pct):
    """Queue a brightness write; coalesces rapid changes to the latest value."""
    global _write_target
    with _write_cond:
        _write_target = pct
        _write_cond.notify()


def rgb(r, g, b):
    return (r & 0xFF) | ((g & 0xFF) << 8) | ((b & 0xFF) << 16)


def to_argb(bgr):
    """Convert GDI COLORREF (0x00BBGGRR) to GDI+ ARGB (0xAARRGGBB)."""
    r = bgr & 0xFF
    g = (bgr >> 8) & 0xFF
    b = (bgr >> 16) & 0xFF
    return 0xFF000000 | (r << 16) | (g << 8) | b


def draw_aa_circle(hdc, cx, cy, r, color):
    """Anti-aliased filled circle via GDI+; falls back to GDI Ellipse."""
    graphics = ctypes.c_void_p()
    if GDIPLUS.GdipCreateFromHDC(hdc, ctypes.byref(graphics)) != 0:
        GDI32.Ellipse(hdc, cx - r, cy - r, cx + r, cy + r)
        return
    brush = ctypes.c_void_p()
    try:
        GDIPLUS.GdipSetSmoothingMode(graphics, 2)  # SmoothingModeHighQuality
        if GDIPLUS.GdipCreateSolidFill(to_argb(color), ctypes.byref(brush)) == 0:
            GDIPLUS.GdipFillEllipse(graphics, brush, float(cx - r), float(cy - r),
                                    float(2 * r), float(2 * r))
            GDIPLUS.GdipDeleteBrush(brush)
    finally:
        GDIPLUS.GdipDeleteGraphics(graphics)


def is_dark_mode():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize')
        val, _ = winreg.QueryValueEx(key, 'AppsUseLightTheme')
        winreg.CloseKey(key)
        return val == 0
    except Exception:
        return False


def get_accent_color():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Microsoft\Windows\DWM')
        val, _ = winreg.QueryValueEx(key, 'AccentColor')
        winreg.CloseKey(key)
        return rgb(val & 0xFF, (val >> 8) & 0xFF, (val >> 16) & 0xFF)
    except Exception:
        c = USER32.GetSysColor(COLOR_HIGHLIGHT)
        return rgb(c & 0xFF, (c >> 8) & 0xFF, (c >> 16) & 0xFF)


def is_autostart():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r'Software\Microsoft\Windows\CurrentVersion\Run')
        val, _ = winreg.QueryValueEx(key, APP_NAME)
        winreg.CloseKey(key)
        v = val.lower()
        return ('studio-brightness' in v or 'brightness_tray' in v
                or 'studiobrightness' in v)
    except Exception:
        return False


def set_autostart(enable):
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                         r'Software\Microsoft\Windows\CurrentVersion\Run',
                         0, winreg.KEY_SET_VALUE)
    if enable:
        if getattr(sys, 'frozen', False):
            # PyInstaller exe: autorun the exe directly.
            cmd = f'"{os.path.abspath(sys.executable)}"'
        else:
            script = os.path.abspath(__file__).replace('.py', '.pyw')
            pythonw = os.path.join(os.path.dirname(sys.executable), 'pythonw.exe')
            if not os.path.exists(pythonw):
                pythonw = sys.executable.replace('python.exe', 'pythonw.exe')
            cmd = f'"{pythonw}" "{script}"'
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, cmd)
    else:
        try:
            winreg.DeleteValue(key, APP_NAME)
        except FileNotFoundError:
            pass
    winreg.CloseKey(key)


def update_tip(pct):
    global nid
    if not nid:
        return
    nid.uFlags = NIF_TIP
    nid.szTip = f'Studio Display 亮度: {pct}%'
    SHELL32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))


def apply_brightness(pct, from_track=False, defer_write=False):
    """Update UI immediately; write HID asynchronously to keep dragging smooth.

    defer_write=True skips the HID write (used during active dragging); the
    final value is committed once on mouse-up.
    """
    global cur_pct
    pct = max(0, min(100, int(pct)))
    cur_pct = pct
    if hwnd_popup:
        USER32.InvalidateRect(hwnd_popup, None, False)
    update_tip(pct)
    if not defer_write:
        request_write(pct)


def scale_for(hwnd):
    try:
        dpi = USER32.GetDpiForWindow(hwnd)
    except Exception:
        return 1.0
    return dpi / 96.0 if dpi else 1.0


def pct_from_x(hwnd, x):
    s = scale_for(hwnd)
    return max(0, min(100, round((x - TRACK_X * s) / (TRACK_W * s) * 100)))


def draw_sun(hdc, cx, cy, s, color):
    """Minimal white sun matching the tray icon: solid core + 8 short rays.

    Drawn with GDI+ (antialiased) so edges stay smooth at high DPI. Geometry
    mirrors brightness.ico: core r=6.5 (at scale 32), rays t=8.8..14.5 with
    1.3 half-width and round caps.
    """
    graphics = ctypes.c_void_p()
    if GDIPLUS.GdipCreateFromHDC(hdc, ctypes.byref(graphics)) != 0:
        return
    argb = to_argb(color)
    # brightness.ico is authored in a 32px coordinate space (core r=6.5,
    # rays 8.8..14.5). Scale it so the outer ray tips land at ~12*s, matching
    # the panel's icon_r and the original sun size.
    k = (12.0 / 14.5) * s
    try:
        GDIPLUS.GdipSetSmoothingMode(graphics, 2)  # high quality

        core_r = 6.5 * k
        brush = ctypes.c_void_p()
        if GDIPLUS.GdipCreateSolidFill(argb, ctypes.byref(brush)) == 0:
            GDIPLUS.GdipFillEllipse(graphics, brush,
                                    float(cx - core_r), float(cy - core_r),
                                    float(2 * core_r), float(2 * core_r))
            GDIPLUS.GdipDeleteBrush(brush)

        pen = ctypes.c_void_p()
        if GDIPLUS.GdipCreatePen1(argb, 2.6 * k, 2, ctypes.byref(pen)) == 0:
            GDIPLUS.GdipSetPenStartCap(pen, 2)  # round cap
            GDIPLUS.GdipSetPenEndCap(pen, 2)
            t0, t1 = 8.8 * k, 14.5 * k
            for i in range(8):
                a = math.pi * i / 4
                ca, sa = math.cos(a), math.sin(a)
                GDIPLUS.GdipDrawLine(graphics, pen,
                                     float(cx + t0 * ca), float(cy + t0 * sa),
                                     float(cx + t1 * ca), float(cy + t1 * sa))
            GDIPLUS.GdipDeletePen(pen)
    finally:
        GDIPLUS.GdipDeleteGraphics(graphics)


def draw_popup(hwnd):
    global _buf_hdc, _buf_bmp, _buf_w, _buf_h
    ps = PAINTSTRUCT()
    win_hdc = USER32.BeginPaint(hwnd, ctypes.byref(ps))
    s = scale_for(hwnd)
    w, h = int(POPUP_W * s), int(POPUP_H * s)

    # (Re)allocate the offscreen buffer only when the size changes.
    if _buf_hdc is None:
        screen = USER32.GetDC(None)
        _buf_hdc = GDI32.CreateCompatibleDC(screen)
        USER32.ReleaseDC(None, screen)
    if _buf_bmp is None or _buf_w != w or _buf_h != h:
        if _buf_bmp:
            GDI32.DeleteObject(_buf_bmp)
        screen = USER32.GetDC(None)
        _buf_bmp = GDI32.CreateCompatibleBitmap(screen, w, h)
        USER32.ReleaseDC(None, screen)
        GDI32.SelectObject(_buf_hdc, _buf_bmp)
        _buf_w, _buf_h = w, h
    hdc = _buf_hdc  # draw everything offscreen

    tx, ty = int(TRACK_X * s), int(TRACK_Y * s)
    tw, th = int(TRACK_W * s), max(4, int(TRACK_H * s))
    dark = is_dark_mode()
    accent = get_accent_color()
    if dark:
        bg = rgb(30, 30, 32)
        border = rgb(70, 70, 74)
        pct_color = rgb(245, 245, 247)
        sun_color = rgb(255, 255, 255)  # pure white sun, same as tray icon
        track_bg = rgb(110, 110, 114)
        thumb_color = rgb(250, 250, 252)
    else:
        bg = rgb(250, 250, 252)
        border = rgb(205, 205, 210)
        pct_color = rgb(34, 34, 38)
        sun_color = rgb(40, 40, 44)  # dark sun on light card (white would vanish)
        track_bg = rgb(205, 205, 210)
        thumb_color = rgb(255, 255, 255)

    created = []

    # Opaque card background; whole window is made translucent via LWA_ALPHA,
    # which keeps text crisp while letting the desktop show through.
    hbr_bg = GDI32.CreateSolidBrush(bg)
    created.append(hbr_bg)
    old_br = GDI32.SelectObject(hdc, hbr_bg)
    hpen = GDI32.CreatePen(0, max(1, int(s)), border)
    created.append(hpen)
    old_pen = GDI32.SelectObject(hdc, hpen)
    GDI32.RoundRect(hdc, 0, 0, w, h, int(ROUND_R * s), int(ROUND_R * s))

    GDI32.SetBkMode(hdc, TRANSPARENT)

    # Top row: sun icon + large percentage, centered as a group.
    font_pct = GDI32.CreateFontW(-int(22 * s), 0, 0, 0, 600, 0, 0, 0, 0, 0, 0, 5, 0, 'Segoe UI')
    created.append(font_pct)
    old_font = GDI32.SelectObject(hdc, font_pct)
    pct_str = f'{cur_pct}%'
    size = wintypes.SIZE()
    GDI32.GetTextExtentPoint32W(hdc, pct_str, len(pct_str), ctypes.byref(size))

    icon_r = max(6, int(10 * s))      # radius incl. rays
    gap = int(8 * s)
    row_w = icon_r * 2 + gap + size.cx
    left = (w - row_w) // 2
    sun_cx = left + icon_r
    sun_cy = int(31 * s)
    draw_sun(hdc, sun_cx, sun_cy, s, sun_color)

    GDI32.SetTextColor(hdc, pct_color)
    text_y = sun_cy - int(14 * s)
    GDI32.TextOutW(hdc, left + icon_r * 2 + gap, text_y, pct_str, len(pct_str))
    GDI32.SelectObject(hdc, old_font)

    # Bottom: slim track with filled portion and round thumb.
    hbr_track = GDI32.CreateSolidBrush(track_bg)
    created.append(hbr_track)
    GDI32.SelectObject(hdc, hbr_track)
    rad = max(2, int(th // 2))
    GDI32.RoundRect(hdc, tx, ty, tx + tw, ty + th, rad, rad)

    fill_w = int(tw * cur_pct / 100)
    if fill_w > 0:
        hbr_fill = GDI32.CreateSolidBrush(accent)
        created.append(hbr_fill)
        GDI32.SelectObject(hdc, hbr_fill)
        GDI32.RoundRect(hdc, tx, ty, tx + fill_w, ty + th, rad, rad)

    cx = tx + fill_w
    cy = ty + th // 2
    r = max(6, int(8 * s))
    draw_aa_circle(hdc, cx, cy, r, thumb_color)

    GDI32.SelectObject(hdc, old_br)
    GDI32.SelectObject(hdc, old_pen)
    for obj in created:
        GDI32.DeleteObject(obj)

    # One-shot blit of the complete frame — no partial-frame flicker.
    GDI32.BitBlt(win_hdc, 0, 0, w, h, hdc, 0, 0, SRCCOPY)
    USER32.EndPaint(hwnd, ctypes.byref(ps))


def show_popup():
    global hwnd_popup, cur_pct
    if not hwnd_popup:
        return
    try:
        pct, _ = get_brightness()
        cur_pct = max(0, min(100, pct))
    except Exception:
        pass
    s = scale_for(hwnd_popup)
    w, h = int(POPUP_W * s), int(POPUP_H * s)
    region = GDI32.CreateRoundRectRgn(0, 0, w, h, int(ROUND_R * s), int(ROUND_R * s))
    USER32.SetWindowRgn(hwnd_popup, region, True)
    pos = POINT()
    USER32.GetCursorPos(ctypes.byref(pos))
    wa = wintypes.RECT()
    USER32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(wa), 0)
    left, top, right, bottom = wa.left, wa.top, wa.right, wa.bottom
    x = pos.x - w // 2
    x = max(left + 8, min(x, right - w - 8))
    y = pos.y - h - 12
    if y < top + 8:
        y = top + 8
    USER32.SetWindowPos(hwnd_popup, HWND_TOPMOST, x, y, w, h,
                        SWP_SHOWWINDOW)
    USER32.InvalidateRect(hwnd_popup, None, False)
    USER32.SetForegroundWindow(hwnd_popup)
    USER32.SetTimer(hwnd_popup, 1, 4000, None)


def hide_popup():
    global dragging
    if hwnd_popup:
        USER32.ShowWindow(hwnd_popup, 0)
        USER32.KillTimer(hwnd_popup, 1)
        if dragging:
            dragging = False
            USER32.ReleaseCapture()


def refresh_popup():
    USER32.KillTimer(hwnd_popup, 1)
    USER32.SetTimer(hwnd_popup, 1, 4000, None)


@WNDPROC
def popup_proc(hwnd, msg, wparam, lparam):
    global cur_pct, dragging
    if msg == WM_PAINT:
        draw_popup(hwnd)
        return 0
    if msg == WM_SETCURSOR:
        USER32.SetCursor(h_cursor)
        return 1
    if msg == WM_ERASEBKGND:
        return 1
    if msg == WM_LBUTTONDOWN:
        x = ctypes.c_short(lparam & 0xFFFF).value
        cur_pct = pct_from_x(hwnd, x)
        dragging = True
        USER32.SetCapture(hwnd)
        refresh_popup()
        apply_brightness(cur_pct, from_track=True)
        return 0
    if msg == WM_MOUSEMOVE and dragging:
        x = ctypes.c_short(lparam & 0xFFFF).value
        new_pct = pct_from_x(hwnd, x)
        if new_pct != cur_pct:
            cur_pct = new_pct
            refresh_popup()
            # Write asynchronously during drag: brightness ramps in real time,
            # while the ~10ms HID latency stays off the UI thread.
            apply_brightness(cur_pct, from_track=True)
        return 0
    if msg == WM_LBUTTONUP and dragging:
        dragging = False
        USER32.ReleaseCapture()
        refresh_popup()
        request_write(cur_pct)  # commit final value once
        return 0
    if msg == WM_MOUSEWHEEL:
        delta = ctypes.c_short((wparam >> 16) & 0xFFFF).value
        cur_pct = max(0, min(100, cur_pct + (5 if delta > 0 else -5)))
        refresh_popup()
        apply_brightness(cur_pct, from_track=True)
        return 0
    if msg == WM_TIMER:
        hide_popup()
        return 0
    if msg == WM_ACTIVATE and (wparam & 0xFFFF) == 0:
        USER32.KillTimer(hwnd, 1)
        USER32.SetTimer(hwnd, 1, 600, None)
        return 0
    if msg == WM_CLOSE:
        hide_popup()
        return 0
    return USER32.DefWindowProcW(hwnd, msg, wparam, lparam)


@WNDPROC
def main_proc(hwnd, msg, wparam, lparam):
    global nid
    # Explorer restarts/rebuilds its tray and broadcasts TaskbarCreated;
    # re-add our icon so it never stays missing after logon.
    if WM_TASKBARCREATED and msg == WM_TASKBARCREATED:
        add_tray_icon()
        return 0
    # Retry loop for the case Explorer wasn't ready at startup.
    if msg == WM_TIMER and wparam == TRAY_RETRY_TIMER:
        if add_tray_icon():
            USER32.KillTimer(hwnd, TRAY_RETRY_TIMER)
        return 0
    if msg == WM_TRAY:
        ev = lparam & 0xFFFF
        if ev == WM_LBUTTONUP:
            show_popup()
        elif ev == WM_RBUTTONUP:
            menu = USER32.CreatePopupMenu()
            USER32.AppendMenuW(menu, MF_STRING, IDM_OPEN, '调节亮度')
            USER32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            USER32.AppendMenuW(menu, MF_STRING, IDM_UP, '亮度 +10%')
            USER32.AppendMenuW(menu, MF_STRING, IDM_DOWN, '亮度 -10%')
            USER32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            flags = MF_STRING | (MF_CHECKED if is_autostart() else 0)
            USER32.AppendMenuW(menu, flags, IDM_AUTOSTART, '开机自启')
            USER32.AppendMenuW(menu, MF_STRING, IDM_EXIT, '退出')
            p = POINT()
            USER32.GetCursorPos(ctypes.byref(p))
            USER32.SetForegroundWindow(hwnd)
            USER32.TrackPopupMenu(menu, TPM_LEFTALIGN | TPM_RIGHTBUTTON,
                                  p.x, p.y, 0, hwnd, None)
            USER32.DestroyMenu(menu)
        elif ev == WM_MOUSEWHEEL:
            delta = ctypes.c_short((wparam >> 16) & 0xFFFF).value
            try:
                cur, _ = get_brightness()
                apply_brightness(cur + (5 if delta > 0 else -5))
            except Exception:
                pass
        return 0
    if msg == WM_COMMAND:
        cmd = wparam & 0xFFFF
        if cmd == IDM_OPEN:
            show_popup()
        elif cmd == IDM_UP or cmd == IDM_DOWN:
            try:
                cur, _ = get_brightness()
                apply_brightness(cur + (10 if cmd == IDM_UP else -10))
            except Exception:
                pass
        elif cmd == IDM_AUTOSTART:
            set_autostart(not is_autostart())
        elif cmd == IDM_EXIT:
            USER32.PostQuitMessage(0)
        return 0
    if msg == WM_APP_SHOW:
        show_popup()
        return 0
    if msg == WM_APP_EXIT:
        USER32.PostQuitMessage(0)
        return 0
    if msg == WM_DESTROY:
        USER32.PostQuitMessage(0)
        return 0
    return USER32.DefWindowProcW(hwnd, msg, wparam, lparam)


def add_tray_icon():
    """Register the tray icon; returns True on success.

    At logon Explorer's notification area may not be ready yet, so NIM_ADD
    can fail silently. Callers retry on a timer until this succeeds.
    """
    if not nid or not nid.hWnd:
        return False
    ctypes.set_last_error(0)
    ok = bool(SHELL32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)))
    return ok


def register_class(name, proc, style=0):
    wc = WNDCLASSW()
    wc.style = style
    wc.lpfnWndProc = proc
    wc.cbClsExtra = 0
    wc.cbWndExtra = 0
    wc.hInstance = h_instance
    wc.hIcon = h_icon
    wc.hCursor = h_cursor
    wc.hbrBackground = None
    wc.lpszMenuName = None
    wc.lpszClassName = name
    return USER32.RegisterClassW(ctypes.byref(wc))




def main():
    global hwnd_main, hwnd_popup, nid, WM_TASKBARCREATED

    # Explorer rebuilds the notification area on logon/restart and broadcasts
    # this message; we re-add our tray icon whenever it fires.
    WM_TASKBARCREATED = USER32.RegisterWindowMessageW('TaskbarCreated')

    # Single instance: Run key + Scheduled Task can both launch us at logon.
    # Clear last-error first: a successful CreateMutex does not reset it, and a
    # stale 183 from an earlier call would make the first instance exit.
    ctypes.set_last_error(0)
    mutex = KERNEL32.CreateMutexW(None, True, 'Local\\StudioBrightnessTray_Single')
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        return

    try:
        shcore = ctypes.WinDLL('shcore')
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            USER32.SetProcessDPIAware()
        except Exception:
            pass

    global _write_thread
    _write_thread = threading.Thread(target=_brightness_writer, daemon=True)
    _write_thread.start()

    register_class('BrightnessMainClass', main_proc)
    register_class('BrightnessPopupClass', popup_proc, CS_DROPSHADOW)

    # Win11's modern tray may skip icons whose owner window has zero size.
    # Give the hidden message window a real (off-screen) 1x1 rect so the icon
    # is accepted and rendered reliably at logon.
    hwnd_main = USER32.CreateWindowExW(0, 'BrightnessMainClass', 'BrightnessTray',
                                       0, -100, -100, 1, 1, None, None, h_instance, None)
    hwnd_popup = USER32.CreateWindowExW(WS_EX_TOOLWINDOW | WS_EX_TOPMOST | WS_EX_LAYERED,
                                        'BrightnessPopupClass', 'Studio Display 亮度',
                                        WS_POPUP,
                                        0, 0, POPUP_W, POPUP_H, None, None, h_instance, None)
    region = GDI32.CreateRoundRectRgn(0, 0, POPUP_W, POPUP_H, ROUND_R, ROUND_R)
    USER32.SetWindowRgn(hwnd_popup, region, True)
    # Translucent: desktop shows through while text stays crisp (no ClearType loss).
    USER32.SetLayeredWindowAttributes(hwnd_popup, 0, UI_ALPHA, LWA_ALPHA)

    nid = NOTIFYICONDATAW()
    nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
    nid.hWnd = hwnd_main
    nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
    nid.uCallbackMessage = WM_TRAY
    nid.hIcon = h_icon
    nid.szTip = 'Studio Display 亮度'
    if not add_tray_icon():
        # Tray not ready yet at logon — retry every 1.5s until it appears.
        USER32.SetTimer(hwnd_main, TRAY_RETRY_TIMER, 1500, None)

    try:
        pct, _ = get_brightness()
        update_tip(pct)
    except Exception:
        pass


    msg = MSG()
    while USER32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
        USER32.TranslateMessage(ctypes.byref(msg))
        USER32.DispatchMessageW(ctypes.byref(msg))

    SHELL32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))


if __name__ == '__main__':
    main()
