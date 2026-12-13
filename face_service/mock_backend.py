"""
Server tiruan (stdlib) yang meniru endpoint oamp-backend yang dipakai face_service dan main.py.
Untuk uji TANPA Postgres/Go:   python -m face_service.mock_backend
Login:  guru / guru123  (ubah lewat env MOCK_USER / MOCK_PASS)

Saat dijalankan sebagai program, data peserta disimpan ke face_service/mock_db.json
(ubah lewat env MOCK_DB), jadi tidak hilang ketika server dimatikan. Ini penting:
wajah tersimpan permanen di kamera, jadi daftar peserta juga harus permanen.
Dipakai sebagai library (uji otomatis), data hanya di memori.
"""
import json
import os
import re
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class MockState:
    def __init__(self, db_path=None, accounts=None):
        self.lock = threading.Lock()
        self.participants = {}   # uid -> dict
        self.next_id = 1
        self.face_links = {}
        self.db_path = Path(db_path) if db_path else None
        self._load()
        self.user = os.getenv("MOCK_USER", "guru")
        self.password = os.getenv("MOCK_PASS", "guru123")
        self.token = "mock-token-123"
        # akun guru: username -> {password, school_id, school_name}. Default satu akun, sekolah 1.
        self.accounts = accounts or {self.user: {"password": self.password, "school_id": 1, "school_name": "Sekolah Uji"}}
        for i, (uname, acct) in enumerate(self.accounts.items()):
            acct.setdefault("username", uname)
            acct.setdefault("id", i + 1)
            acct["token"] = self.token if i == 0 else f"mock-token-{uname}"
        self.by_token = {a["token"]: a for a in self.accounts.values()}

    def _load(self):
        if not self.db_path or not self.db_path.exists():
            return
        try:
            d = json.loads(self.db_path.read_text(encoding="utf-8"))
            self.participants = d.get("participants", {})
            self.face_links = d.get("face_links", {})
            self.next_id = int(d.get("next_id", 1))
        except Exception as e:
            print(f"[mock] gagal baca {self.db_path}: {e} (mulai kosong)")

    def save(self):
        """Panggil saat memegang self.lock."""
        if not self.db_path:
            return
        try:
            tmp = self.db_path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"participants": self.participants, "face_links": self.face_links,
                                       "next_id": self.next_id}, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.db_path)
        except Exception as e:
            print(f"[mock] gagal simpan {self.db_path}: {e}")


def make_handler(st: MockState):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            raw = json.dumps(obj).encode()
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

        def _authed(self):
            """Akun yang cocok dengan token Bearer (dict, truthy) atau None."""
            h = self.headers.get("Authorization") or ""
            return st.by_token.get(h[7:]) if h.startswith("Bearer ") else None

        def _env(self, code, data=None, msg="", status="success"):
            self._send(code, {"status": status, "message": msg, "data": data})

        def do_GET(self):
            p = self.path.split("?")[0]
            if p == "/health":
                return self._send(200, {"status": "ok"})
            m = re.fullmatch(r"/api(?:/v1)?/participants/uid/([^/]+)", p)
            if m:
                with st.lock:
                    part = st.participants.get(m.group(1))
                if not part:
                    return self._env(404, None, "Participant not found", "error")
                return self._env(200, part, "Participant found")
            if re.fullmatch(r"/api/tournaments/active-match/[^/]+", p):
                return self._env(200, {"has_match": False})
            if p == "/api/v1/face-links":
                if not self._authed():
                    return self._send(401, {"error": "Token tidak ditemukan"})
                with st.lock:
                    return self._env(200, list(st.face_links.values()))
            self._send(404, {"error": "not found"})

        def do_POST(self):
            p = self.path.split("?")[0]
            body = self._body()
            if p == "/api/v1/auth/login":
                acct = st.accounts.get(body.get("username"))
                if acct and body.get("password") == acct["password"]:
                    return self._send(200, {"token": acct["token"], "user": {
                        "id": acct["id"], "username": acct["username"], "role": "guru", "school_id": acct["school_id"],
                        "school": {"id": acct["school_id"], "name": acct["school_name"]}}})
                return self._send(401, {"error": "Username atau password salah"})
            if p == "/api/v1/participants":
                acct = self._authed()
                if not acct:
                    return self._env(400, None, "UID is required", "error")  # sama seperti backend asli tanpa login
                name = (body.get("name") or "").strip()
                if not name or not body.get("grade"):
                    return self._env(400, None, "Name/Grade is required", "error")
                base = re.sub(r"[^a-z0-9]+", "", name.lower())
                with st.lock:
                    # meniru backend asli: sekolah dengan id 2 memakai nomor dua digit (budi01)
                    fmt = (lambda k: f"{base}{k:02d}") if acct["school_id"] == 2 else (lambda k: f"{base}{k}")
                    n = 1
                    while fmt(n) in st.participants:
                        n += 1
                    uid = fmt(n)
                    age = body.get("age") if isinstance(body.get("age"), int) else 0
                    gender = body.get("gender") if body.get("gender") in ("male", "female") else ""
                    part = {"id": st.next_id, "uid": uid, "name": name, "age": age, "grade": body["grade"],
                            "gender": gender, "school_id": acct["school_id"]}
                    st.next_id += 1
                    st.participants[uid] = part
                    st.save()
                return self._env(201, part, "Participant registered successfully")
            if p == "/api/v1/face-links":
                if not self._authed():
                    return self._send(401, {"error": "Token tidak ditemukan"})
                uid = body.get("uid")
                with st.lock:
                    if uid not in st.participants:
                        return self._env(404, None, "Participant not found", "error")
                    st.face_links[uid] = {"uid": uid, "device_serial": body.get("device_serial", "")}
                    st.save()
                return self._env(201, st.face_links[uid], "Face link saved")
            if p in ("/api/v1/game/submit", "/api/game/submit", "/api/game/event", "/api/v1/game/event"):
                return self._env(200, {}, "ok")
            self._send(404, {"error": "not found"})

        def do_DELETE(self):
            p = self.path.split("?")[0]
            m = re.fullmatch(r"/api/v1/participants/(\d+)", p)
            if m:
                pid = int(m.group(1))
                with st.lock:
                    for uid, part in list(st.participants.items()):
                        if part["id"] == pid:
                            del st.participants[uid]
                            st.face_links.pop(uid, None)
                            st.save()
                            return self._env(200, None, "deleted")
                return self._env(404, None, "Participant not found", "error")
            m = re.fullmatch(r"/api/v1/face-links/([^/]+)", p)
            if m:
                with st.lock:
                    st.face_links.pop(m.group(1), None)
                    st.save()
                return self._env(200, None, "deleted")
            self._send(404, {"error": "not found"})

    return H


class MockBackend:
    def __init__(self, host="127.0.0.1", port=0, db_path=None, accounts=None):
        self.state = MockState(db_path, accounts)
        self.httpd = ThreadingHTTPServer((host, port), make_handler(self.state))
        self.port = self.httpd.server_address[1]
        self.url = f"http://{host}:{self.port}"
        self._t = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self._t.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


if __name__ == "__main__":
    port = int(os.getenv("MOCK_PORT", "8080"))
    db = os.getenv("MOCK_DB") or str(Path(__file__).with_name("mock_db.json"))
    mb = MockBackend(port=port, db_path=db).start()
    print(f"Mock backend aktif di {mb.url}  (login: {mb.state.user} / {mb.state.password})")
    print(f"Data peserta disimpan di: {db}  ({len(mb.state.participants)} peserta dimuat)")
    print("Isi .env:  API_SERVER_URL=%s  FACE_USER=%s  FACE_PASS=%s" % (mb.url, mb.state.user, mb.state.password))
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
