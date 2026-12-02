"""macOS menu-bar tray for Studio Display brightness.

Uses Cocoa (pyobjc) so the app is fully native and dependency-light. The
sun glyph is drawn with NSImage from a template image so it adapts to the
menu bar's light/dark appearance.

Install dependency:  pip install pyobjc-framework-Cocoa
Run:                 python tray_mac.py
"""
import os
import sys

from brightness_core import get_brightness, set_brightness, close_device

try:
    import objc
    from AppKit import (NSApplication, NSApp, NSStatusBar, NSMenu, NSMenuItem,
                        NSImage, NSVariableStatusItemLength, NSOnState, NSOffState,
                        NSAlert, NSInformationalAlertStyle)
    from Foundation import NSObject
except ImportError as exc:  # pragma: no cover
    raise RuntimeError(
        "macOS tray needs pyobjc: pip install pyobjc-framework-Cocoa"
    ) from exc

APP_NAME = "StudioBrightness"
if getattr(sys, "_MEIPASS", None):
    _RES = sys._MEIPASS
else:
    _RES = os.path.dirname(os.path.abspath(__file__))
ICON_PATH = os.path.join(_RES, "assets", "brightness.png")


class AppDelegate(NSObject):
    def init(self):
        self = objc.super(AppDelegate, self).init()
        if self is None:
            return None
        self.statusItem = None
        self.current = 0
        return self

    def applicationDidFinishLaunching_(self, notification):
        self.buildMenu()
        self.refresh()

    def buildMenu(self):
        status = NSStatusBar.systemStatusBar()
        self.statusItem = status.statusItemWithLength_(NSVariableStatusItemLength)
        # Template image renders as monochrome matching the menu bar theme.
        img = NSImage.alloc().initWithContentsOfFile_(ICON_PATH)
        if img is not None:
            img.setTemplate_(True)
            self.statusItem.setImage_(img)
        else:
            self.statusItem.setTitle_("☀")

        menu = NSMenu.alloc().init()
        self.titleItem = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "亮度: --%", None, "")
        self.titleItem.setEnabled_(False)
        menu.addItem_(self.titleItem)
        menu.addItem_(NSMenuItem.separatorItem())

        for label, delta in (("亮度 +10%", 10), ("亮度 -10%", -10)):
            item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                label, "changeBrightness:", "")
            item.setTag_(delta)
            menu.addItem_(item)

        menu.addItem_(NSMenuItem.separatorItem())
        self.autoItem = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "开机自启", "toggleAutostart:", "")
        menu.addItem_(self.autoItem)
        quitItem = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
            "退出", "quitApp:", "q")
        menu.addItem_(quitItem)

        self.statusItem.setMenu_(menu)
        self.updateAutostartState()

    def refresh(self):
        try:
            self.current, _ = get_brightness()
            self.titleItem.setTitle_("亮度: %d%%" % self.current)
        except Exception as exc:
            self.titleItem.setTitle_("设备未连接: %s" % exc)

    def changeBrightness_(self, sender):
        try:
            cur, _ = get_brightness()
            pct = max(0, min(100, cur + int(sender.tag())))
            set_brightness(pct)
            self.refresh()
        except Exception:
            pass

    def toggleAutostart_(self, sender):
        enabled = set_autostart(not is_autostart())
        self.updateAutostartState()

    def updateAutostartState(self):
        self.autoItem.setState_(NSOnState if is_autostart() else NSOffState)

    def quitApp_(self, sender):
        close_device()
        NSApp.terminate_(self)


def is_autostart():
    """Login item present? (macOS uses LaunchAgents plist)."""
    plist = os.path.expanduser("~/Library/LaunchAgents/com.studiobrightness.tray.plist")
    return os.path.exists(plist)


def set_autostart(enable):
    plist = os.path.expanduser("~/Library/LaunchAgents/com.studiobrightness.tray.plist")
    if not enable:
        if os.path.exists(plist):
            os.remove(plist)
        return False
    exe = sys.executable
    script = os.path.abspath(__file__)
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.studiobrightness.tray</string>
<key>ProgramArguments</key><array><string>{exe}</string><string>{script}</string></array>
<key>RunAtLoad</key><true/>
</dict></plist>
"""
    os.makedirs(os.path.dirname(plist), exist_ok=True)
    with open(plist, "w", encoding="utf-8") as f:
        f.write(xml)
    return True


def main():
    app = NSApplication.sharedApplication()
    delegate = AppDelegate.alloc().init()
    app.setDelegate_(delegate)
    app.run()


if __name__ == "__main__":
    main()
