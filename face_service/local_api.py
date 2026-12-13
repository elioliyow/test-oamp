"""API HTTP lokal (hanya 127.0.0.1) yang dipakai plugin di main.py."""
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

log = logging.getLogger("face.api")


def _make_handler(core, debug_device):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return {}

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/status":
                return self._send(200, core.status())
            if u.path == "/event":
                try:
                    after = int(parse_qs(u.query).get("after", ["0"])[0])
                except ValueError:
                    after = 0
                return self._send(200, {"seq": core.seq, "boot": core.boot, "event": core.event_after(after)})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            u = urlparse(self.path)
            body = self._body()
            if u.path == "/state":
                core.set_playing(bool(body.get("playing")), rearm=bool(body.get("rearm")))
                return self._send(200, {"ok": True})
            if u.path == "/debug/face" and debug_device is not None:
                if body.get("unknown"):
                    debug_device.inject("unknown", None)
                else:
                    debug_device.inject("match", body.get("uid"))
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

    return H


class LocalApi:
    def __init__(self, core, host, port, debug_device=None):
        self.httpd = ThreadingHTTPServer((host, port), _make_handler(core, debug_device))
        self.port = self.httpd.server_address[1]
        self._t = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="face-api")

    def start(self):
        self._t.start()
        log.info("API lokal di http://127.0.0.1:%d", self.port)

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
