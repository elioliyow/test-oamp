"""Klien untuk oamp-backend (Go/Gin). Memakai endpoint yang SUDAH ada."""
import logging
import threading

import requests

log = logging.getLogger("face.backend")


class BackendError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class BackendClient:
    def __init__(self, cfg, timeout=6.0):
        self.base = cfg.backend_url
        self.user = cfg.backend_user
        self.password = cfg.backend_pass
        self.timeout = timeout
        self._token = None
        self.user_info = {}             # isi "user" dari respons login (id, role, school_id, school{name})
        self._lock = threading.Lock()
        self._s = requests.Session()

    # ---- util ----
    def _conn_error(self, e):
        """Pesan yang bisa langsung ditindaklanjuti kalau server tidak terjangkau."""
        if isinstance(e, requests.ConnectionError):
            return (f"Server OAMP tidak aktif di {self.base}. Nyalakan backend-nya "
                    "(atau mock_backend), atau perbaiki API_SERVER_URL di .env. "
                    "Cek dengan: python -m face_service --check")
        if isinstance(e, requests.Timeout):
            return f"Server OAMP di {self.base} tidak menjawab (timeout)."
        return f"tidak bisa menghubungi server: {e}"

    def _login(self):
        if not self.user or not self.password:
            raise BackendError("FACE_USER / FACE_PASS belum diisi di .env")
        try:
            r = self._s.post(f"{self.base}/api/v1/auth/login",
                             json={"username": self.user, "password": self.password},
                             timeout=self.timeout)
        except requests.RequestException as e:
            raise BackendError(self._conn_error(e))
        if r.status_code in (400, 401):
            try:
                body = r.json()
                server_msg = str(body.get("message") or body.get("error") or "").strip()
            except Exception:
                server_msg = ""
            raise BackendError(
                f"login gagal ({r.status_code}) untuk user '{self.user}' di {self.base}"
                f"{': ' + server_msg if server_msg else ''}. "
                "Periksa FACE_USER / FACE_PASS di .env: harus akun guru yang punya sekolah di server ini.",
                r.status_code)
        if r.status_code != 200:
            raise BackendError(f"login gagal ({r.status_code})", r.status_code)
        body = r.json()
        self._token = body.get("token")
        if not self._token:
            raise BackendError("respons login tidak berisi token")
        self.user_info = body.get("user") or {}

    @property
    def school_id(self):
        return self.user_info.get("school_id")

    @property
    def school_name(self):
        return ((self.user_info.get("school") or {}).get("name") or "").strip()

    def login_info(self):
        """Login lalu kembalikan data akun (role, school_id, school.name)."""
        with self._lock:
            self._login()
        return self.user_info

    def _request(self, method, path, auth=True, **kw):
        for attempt in (1, 2):
            headers = {}
            if auth:
                with self._lock:
                    if not self._token:
                        self._login()
                    headers["Authorization"] = f"Bearer {self._token}"
            try:
                r = self._s.request(method, f"{self.base}{path}", headers=headers,
                                    timeout=self.timeout, **kw)
            except requests.RequestException as e:
                raise BackendError(self._conn_error(e))
            if r.status_code == 401 and auth and attempt == 1:
                with self._lock:
                    self._token = None
                continue
            return r
        raise BackendError("tidak berwenang (401)", 401)

    @staticmethod
    def _data(r):
        try:
            body = r.json()
        except ValueError:
            raise BackendError(f"respons bukan JSON ({r.status_code})", r.status_code)
        if r.status_code >= 400:
            raise BackendError(body.get("message") or body.get("error") or f"HTTP {r.status_code}", r.status_code)
        return body.get("data", body)

    # ---- endpoint ----
    def ping(self):
        try:
            return self._s.get(f"{self.base}/health", timeout=3).status_code == 200
        except requests.RequestException:
            return False

    def register_participant(self, nickname, grade, age=None, gender=None):
        """POST /api/v1/participants (butuh token guru). UID dibuat otomatis oleh backend.
        age (3..150) dan gender ('male'/'female') opsional; dikirim hanya kalau valid."""
        body = {"name": nickname, "grade": grade}
        if isinstance(age, int) and 3 <= age <= 150:
            body["age"] = age
        if gender in ("male", "female"):
            body["gender"] = gender
        r = self._request("POST", "/api/v1/participants", json=body)
        d = self._data(r)
        if not d.get("uid"):
            raise BackendError("backend tidak mengembalikan UID")
        return {"id": d.get("id"), "uid": d["uid"], "name": d.get("name", nickname), "grade": d.get("grade", grade),
                "age": d.get("age", body.get("age", 0)), "gender": d.get("gender", body.get("gender", ""))}

    def get_participant(self, uid):
        """GET /api/v1/participants/uid/{uid}. None kalau tidak ada."""
        r = self._request("GET", f"/api/v1/participants/uid/{uid}", auth=False)
        if r.status_code == 404:
            return None
        return self._data(r)

    def delete_participant(self, pid):
        r = self._request("DELETE", f"/api/v1/participants/{pid}")   # token ikut dikirim, siap kalau endpoint ini nanti diproteksi
        if r.status_code not in (200, 204, 404):
            raise BackendError(f"hapus peserta gagal ({r.status_code})", r.status_code)

    # ---- opsional: butuh patch backend face_links ----
    def create_face_link(self, uid, device_serial):
        r = self._request("POST", "/api/v1/face-links", json={"uid": uid, "device_serial": device_serial})
        return self._data(r)

    def delete_face_link(self, uid):
        r = self._request("DELETE", f"/api/v1/face-links/{uid}")
        if r.status_code not in (200, 204, 404):
            raise BackendError(f"hapus face link gagal ({r.status_code})", r.status_code)

    def list_face_links(self):
        return self._data(self._request("GET", "/api/v1/face-links"))
