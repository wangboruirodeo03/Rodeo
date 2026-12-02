"""Cross-platform brightness control for Apple Studio Display.

The Studio Display exposes a vendor-specific USB HID interface whose feature
report carries the backlight level. ``hidapi`` works on Windows, macOS and
Linux, so a single protocol implementation covers all three platforms.

Public API (used by every platform tray):
    get_brightness() -> (percent, raw)
    set_brightness(percent) -> (percent, raw)
    close_device()
    is_available() -> bool
"""
import struct
import threading

try:
    import hid
except ImportError as exc:  # pragma: no cover - dependency guard
    raise RuntimeError(
        "hidapi is required: pip install hidapi"
    ) from exc

# Apple Inc.
VENDOR_ID = 0x05AC
# Studio Display's brightness HID interface (verified on Windows; the USB
# interface layout is identical on macOS/Linux since it is device-side).
INTERFACE_NR = 7
REPORT_ID = 1
REPORT_LEN = 7
MIN_RAW = 400
MAX_RAW = 60000

_dev = None
_dev_lock = threading.Lock()


def find_display():
    """Return the HID device entry for the Studio Display, or None."""
    try:
        devices = hid.enumerate(VENDOR_ID, 0)
    except Exception:
        return None
    for d in devices:
        # Prefer the known interface; fall back to any Apple HID device whose
        # product string mentions "Display" (helps across OS/versions).
        if d.get("interface_number") == INTERFACE_NR:
            return d
    for d in devices:
        product = (d.get("product_string") or "")
        if "Display" in product or "Studio" in product:
            return d
    return None


def _device():
    """Return a shared, open HID handle (opened lazily, reused across writes)."""
    global _dev
    with _dev_lock:
        if _dev is not None:
            return _dev
        d = find_display()
        if not d:
            raise RuntimeError("Studio Display HID interface not found")
        h = hid.device()
        h.open_path(d["path"])
        _dev = h
        return _dev


def close_device():
    """Close the shared HID handle (safe to call repeatedly / at exit)."""
    global _dev
    with _dev_lock:
        if _dev is not None:
            try:
                _dev.close()
            except Exception:
                pass
            _dev = None


def is_available():
    """True if a compatible Studio Display HID interface is present."""
    return find_display() is not None


def raw_to_pct(raw):
    return round((raw - MIN_RAW) / (MAX_RAW - MIN_RAW) * 100)


def pct_to_raw(pct):
    pct = max(0, min(100, int(pct)))
    return int(MIN_RAW + (MAX_RAW - MIN_RAW) * pct / 100)


def get_brightness():
    """Read current brightness. Returns (percent 0-100, raw value)."""
    h = _device()
    buf = bytes(h.get_feature_report(REPORT_ID, REPORT_LEN))
    if len(buf) < 5:
        raise RuntimeError(f"short HID report: {len(buf)}")
    raw = struct.unpack_from("<I", buf, 1)[0]
    return raw_to_pct(raw), raw


def set_brightness(pct):
    """Set brightness in percent. Returns (percent, raw) actually written."""
    h = _device()
    raw = pct_to_raw(pct)
    payload = struct.pack("<BI", REPORT_ID, raw) + b"\x00" * 2
    h.send_feature_report(payload)
    return pct, raw
