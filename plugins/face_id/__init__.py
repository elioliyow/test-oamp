"""
Plugin face_id: jembatan antara main.py dan face_service (F455).

  poll_uid()   dipanggil dari InputScreen (lewat hook): mengembalikan UID anak yang baru dikenali
               kameranya, sekali saja, atau None.
  online()     True kalau face_service sedang menjawab (untuk teks status di layar input).
  handle(...)  (plugin bus) memberi tahu face_service kapan anak sedang main supaya tidak
               disapa/di-login ulang di tengah permainan.

Kalau face_service tidak berjalan, semuanya diam dan game berjalan seperti biasa.
"""
import json
import os
import threading
import time
import urllib.request

_PORT = os.getenv("FACE_PORT", "8765")
_BASE = f"http://127.0.0.1:{_PORT}"
_EVENT_TTL = 30.0           # abaikan event login yang lebih tua dari ini (detik)
_POLL_EVERY = 0.4

_lock = threading.Lock()
_started = False
_after = 0
_boot = None               # penanda nyala face_service terakhir yang kita lihat
_pending = None             # {"seq","uid","nick","ts"}
_warned = False
_online = False


def _http(method, path, body=None, timeout=0.6):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(_BASE + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode() or "{}")


def _warn_once(msg):
    global _warned
    if not _warned:
        _warned = True
        print(f">>> [FACE] {msg}")


def _poll_once():
    """Satu putaran polling. Melempar exception kalau face_service tidak terjangkau."""
    global _after, _pending, _warned, _online, _boot
    d = _http("GET", f"/event?after={_after}")
    _online = True
    if _warned:
        print(">>> [FACE] face_service terhubung")
        _warned = False
    boot, seq = d.get("boot"), d.get("seq", 0)
    with _lock:
        # face_service dijalankan ulang: nomor seq-nya mulai lagi dari 0. Tanpa reset, event baru
        # (seq 1, 2, ...) dianggap "sudah pernah dilihat" dan dibuang, sehingga game tidak pernah diberi tahu.
        restarted = (_boot is not None and boot is not None and boot != _boot) or (
            isinstance(seq, int) and seq < _after)
        if boot is not None:
            _boot = boot
        if restarted:
            print(">>> [FACE] face_service dijalankan ulang, nomor event di-reset")
            _after, _pending = 0, None
            return
        ev = d.get("event")
        if ev:
            _after = max(_after, ev["seq"])
            if time.time() - ev.get("ts", 0) <= _EVENT_TTL:
                _pending = ev


def _poll_loop():
    global _online
    while True:
        try:
            _poll_once()
        except Exception:
            _online = False
            _warn_once("face_service belum berjalan (login wajah dinonaktifkan sementara)")
        time.sleep(_POLL_EVERY)


def _ensure_started():
    global _started
    if _started:
        return
    with _lock:
        if _started:
            return
        _started = True
    threading.Thread(target=_poll_loop, daemon=True, name="face-poll").start()


def poll_uid():
    """Non-blocking. UID baru dari wajah (sekali pakai) atau None."""
    global _pending
    if os.getenv("FACE_ID", "on").strip().lower() in ("off", "0", "false", "no"):
        return None
    _ensure_started()
    with _lock:
        ev, _pending = _pending, None
    if ev and time.time() - ev.get("ts", 0) <= _EVENT_TTL:
        return ev["uid"]
    return None


def online():
    """True kalau face_service menjawab. Memulai polling bila belum."""
    if os.getenv("FACE_ID", "on").strip().lower() in ("off", "0", "false", "no"):
        return False
    _ensure_started()
    return _online


class FaceIdPlugin:
    def handle(self, event, data):
        try:
            if event in ("face_start", "level_start", "level_complete"):
                _http("POST", "/state", {"playing": True})
            elif event == "test_finished":
                _http("POST", "/state", {"playing": False})
            elif event == "face_wait":      # layar input terbuka: game menunggu login (buka deteksi lagi)
                _http("POST", "/state", {"playing": False, "rearm": True})
        except Exception:
            pass    # face_service mati: abaikan


def create(base):
    return FaceIdPlugin()
