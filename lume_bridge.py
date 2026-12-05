"""Local bridge that exposes Studio Display HID brightness to Lume's Control Center.

Lume's native brightness backend only speaks DDC/CI and WMI, neither of which
works for an Apple Studio Display on Windows.  The Control Center page is a
WebView2 document, so it can reach a loopback HTTP endpoint.  This service
speaks the other end of that conversation and drives the HID interface we
already implemented in ``brightness_core``.

Endpoints (bound to 127.0.0.1 only):
    GET  /brightness   -> {"available": bool, "level": 0-100, "raw": int}
    POST /brightness   -> {"value": 0-100}; returns the same shape as GET
    GET  /health       -> {"ok": true, "service": "studio-brightness-bridge"}
    OPTIONS *          -> CORS preflight

The service is headless and writes a small rotating log next to the exe.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from brightness_core import get_brightness, set_brightness

HOST = "127.0.0.1"
PORT = 37821
MAX_LOG_BYTES = 256 * 1024
_log_lock = threading.Lock()


def _log_dir() -> str:
    root = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(root, "StudioBrightnessBridge")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError:
        path = os.path.dirname(os.path.abspath(__file__))
    return path


LOG_PATH = os.path.join(_log_dir(), "bridge.log")
STATE_FILE = os.path.join(os.path.dirname(LOG_PATH), "state.txt")
COMMAND_FILE = os.path.join(os.path.dirname(LOG_PATH), "command.txt")


def log(message: str) -> None:
    """Append a timestamped line, keeping the log small."""
    line = "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), message)
    try:
        with _log_lock:
            if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > MAX_LOG_BYTES:
                with open(LOG_PATH, "wb"):
                    pass
            with open(LOG_PATH, "a", encoding="utf-8") as handle:
                handle.write(line)
    except OSError:
        pass


def snapshot() -> dict:
    """Read the real brightness from the display."""
    try:
        level, raw = get_brightness()
        return {"available": True, "level": int(level), "raw": int(raw)}
    except Exception as exc:
        log("read failed: %s" % exc)
        return {"available": False, "level": 0, "raw": 0, "error": str(exc)}


def file_bridge_loop() -> None:
    """File-based channel used by the native dxva2 proxy inside Lume.

    The proxy only needs two text files, which keeps the DLL free of any
    networking or HID code.  A negative/missing state file means "not
    available", so Lume simply shows its normal unsupported brightness row.
    """
    while True:
        try:
            level, _ = get_brightness()
            temporary = STATE_FILE + ".tmp"
            with open(temporary, "w", encoding="ascii") as handle:
                handle.write(str(int(level)))
            os.replace(temporary, STATE_FILE)
        except Exception:
            try:
                os.remove(STATE_FILE)
            except OSError:
                pass
        try:
            if os.path.isfile(COMMAND_FILE):
                with open(COMMAND_FILE, encoding="ascii") as handle:
                    value = int(handle.read().strip())
                set_brightness(max(0, min(100, value)))
                os.remove(COMMAND_FILE)
                log("proxy set %s%%" % value)
        except Exception as exc:
            log("proxy command failed: %s" % exc)
            try:
                os.remove(COMMAND_FILE)
            except OSError:
                pass
        time.sleep(0.25)


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "StudioBrightnessBridge/1.0"

    # Keep the Windows service silent; diagnostics go to bridge.log.
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        pass

    def _headers(self, length: int = 0) -> None:
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(length))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def _send(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self._headers(len(body))
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._headers(0)

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/health":
            self._send({"ok": True, "service": "studio-brightness-bridge"})
        elif path == "/brightness":
            self._send(snapshot())
        else:
            self._send({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/brightness":
            self._send({"error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > 4096:
                raise ValueError("invalid body length")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            value = payload.get("value")
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("value must be a number")
            percent = max(0, min(100, int(round(value))))
            set_brightness(percent)
            result = snapshot()
            log("set %s%% -> available=%s level=%s" % (percent, result["available"], result["level"]))
            self._send(result)
        except Exception as exc:
            log("set failed: %s\n%s" % (exc, traceback.format_exc(limit=3)))
            self._send({"available": False, "level": 0, "error": str(exc)}, 500)


class Server(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> int:
    log("starting bridge on %s:%d" % (HOST, PORT))
    try:
        server = Server((HOST, PORT), Handler)
    except OSError as exc:
        log("cannot bind: %s" % exc)
        return 1
    threading.Thread(target=file_bridge_loop, name="lume-file-bridge", daemon=True).start()
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        log("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
