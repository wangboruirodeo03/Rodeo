"""Linux status-notifier tray for Studio Display brightness.

Uses AppIndicator3 (via PyGObject), the de-facto Linux tray standard used by
GNOME (with extension), KDE, XFCE, etc.

Install dependency (Debian/Ubuntu):
    sudo apt install python3-gi gir1.2-appindicator3-0.1 libhidapi-hidraw0
    pip install hidapi
Run:
    python tray_linux.py
"""
import os
import sys

from brightness_core import get_brightness, set_brightness, close_device

try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    try:
        gi.require_version("AppIndicator3", "0.1")
        from gi.repository import AppIndicator3
    except ValueError:
        AppIndicator3 = None
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "Linux tray needs PyGObject: sudo apt install python3-gi gir1.2-appindicator3-0.1"
    ) from exc

APP_ID = "studio-brightness"
if getattr(sys, "_MEIPASS", None):
    _RES = sys._MEIPASS
else:
    _RES = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(_RES, "assets", "brightness.png")
APP_NAME = "StudioBrightnessTray"


def is_autostart():
    desktop = os.path.expanduser("~/.config/autostart/studio-brightness.desktop")
    return os.path.exists(desktop)


def set_autostart(enable):
    desktop = os.path.expanduser("~/.config/autostart/studio-brightness.desktop")
    if not enable:
        if os.path.exists(desktop):
            os.remove(desktop)
        return False
    exe = sys.executable
    script = os.path.abspath(__file__)
    content = f"""[Desktop Entry]
Type=Application
Name=Studio Display Brightness
Exec={exe} {script}
Hidden=false
NoDisplay=false
X-GNOME-Autostart-enabled=true
"""
    os.makedirs(os.path.dirname(desktop), exist_ok=True)
    with open(desktop, "w", encoding="utf-8") as f:
        f.write(content)
    return True


_title_item = None


def build_indicator():
    global _title_item
    if AppIndicator3 is not None:
        ind = AppIndicator3.Indicator.new(
            APP_ID, "brightness", AppIndicator3.IndicatorCategory.SYSTEM_SERVICES
        )
        ind.set_icon_full(ICON_PATH, "Studio Display brightness")
        ind.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
    else:
        ind = None  # fallback: plain status icon below

    menu = Gtk.Menu.new()

    title = Gtk.MenuItem.new_with_label("亮度: --%")
    title.set_sensitive(False)
    menu.append(title)

    menu.append(Gtk.SeparatorMenuItem.new())

    for label, delta in (("亮度 +10%", 10), ("亮度 -10%", -10)):
        item = Gtk.MenuItem.new_with_label(label)
        item.connect("activate", lambda _w, d=delta: change(d))
        menu.append(item)

    menu.append(Gtk.SeparatorMenuItem.new())

    auto = Gtk.CheckMenuItem.new_with_label("开机自启")
    auto.set_active(is_autostart())
    auto.connect("toggled", lambda w: set_autostart(w.get_active()))
    menu.append(auto)

    quit_item = Gtk.MenuItem.new_with_label("退出")
    quit_item.connect("activate", lambda _w: quit_app())
    menu.append(quit_item)

    menu.show_all()

    if ind is not None:
        ind.set_menu(menu)
    else:
        icon = Gtk.StatusIcon.new_from_file(ICON_PATH)
        icon.connect("popup-menu", lambda w, b, t: menu.popup(
            None, None, lambda _m, x: None, None, b, t))
    _title_item = title
    return title


def change(delta):
    try:
        cur, _ = get_brightness()
        set_brightness(max(0, min(100, cur + delta)))
        if _title_item is not None:
            refresh(_title_item)
    except Exception:
        pass


def refresh(title_item):
    try:
        pct, _ = get_brightness()
        title_item.set_label("亮度: %d%%" % pct)
    except Exception as exc:
        title_item.set_label("设备未连接: %s" % exc)
    return True  # keep polling


def quit_app():
    close_device()
    Gtk.main_quit()


def main():
    title = build_indicator()
    refresh(title)
    GLib.timeout_add_seconds(2, lambda: refresh(title))
    try:
        Gtk.main()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
