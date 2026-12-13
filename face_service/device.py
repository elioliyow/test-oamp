"""
Lapisan perangkat F455.

Semua kode lain hanya bicara ke antarmuka Device. Ada dua implementasi:
  RsidDevice  -> kamera asli (modul rsid_py hasil build SDK RealSenseID 0.25.0, Python 3.12)
  FakeDevice  -> tiruan di memori, untuk uji tanpa kamera

Hasil autentikasi dinormalkan menjadi:
  kind = "match"   (uid terisi)  wajah dikenali
         "unknown"               ada wajah tapi tidak cocok dengan siapa pun
         "spoof"                 terdeteksi foto/video/topeng
         "other"                 hal lain (tidak ada wajah, dll.)
"""
import logging
import os
import queue
import re
import sys
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path

log = logging.getLogger("face.device")

MAX_USER_ID = 30   # batas panjang user_id di F45x


class DeviceError(Exception):
    pass


class Device(ABC):
    serial = ""

    @property
    @abstractmethod
    def is_open(self) -> bool: ...

    @abstractmethod
    def open(self): ...

    @abstractmethod
    def close(self): ...

    @abstractmethod
    def run_auth_loop(self, on_result, on_hint=None):
        """Blocking. Memanggil on_result(kind, uid) sampai cancel() dipanggil."""

    @abstractmethod
    def cancel(self): ...

    @abstractmethod
    def enroll(self, user_id, on_progress=None, on_hint=None):
        """Blocking. Mengembalikan (ok: bool, detail: str)."""

    @abstractmethod
    def query_user_ids(self): ...

    @abstractmethod
    def remove_user(self, user_id): ...


# --------------------------------------------------------------------------
def _search_dirs():
    """Folder tempat rsid_py*.pyd dan rsid.dll boleh berada."""
    here = Path(__file__).resolve().parent
    dirs = []
    extra = os.getenv("FACE_RSID_DIR", "").strip()
    if extra:
        dirs.append(Path(extra))
    dirs += [here.parent, here / "vendor"]          # folder proyek, face_service/vendor
    return [d for d in dirs if d.is_dir()]


def _prepare_rsid_path():
    """Python 3.8+ tidak mencari DLL lewat PATH: daftarkan folder pencarian secara eksplisit."""
    for d in _search_dirs():
        if str(d) not in sys.path:
            sys.path.insert(0, str(d))
        if hasattr(os, "add_dll_directory"):
            try:
                os.add_dll_directory(str(d))
            except OSError:
                pass


def _explain_import_error(err):
    """Ubah ImportError rsid_py menjadi petunjuk yang bisa langsung dikerjakan."""
    tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    found = [f.name for d in _search_dirs() for f in d.glob("rsid_py*") if f.suffix in (".pyd", ".so")]
    msg = str(err)
    if "DLL load failed" in msg:
        return (f"rsid_py ditemukan tetapi rsid.dll tidak bisa dimuat ({msg}). "
                "Salin rsid.dll (dari build\\bin\\Release) ke folder yang sama dengan rsid_py*.pyd, "
                "dan pastikan Python 64-bit.")
    if found and not any(tag in n for n in found):
        return (f"file {found[0]} dibuat untuk versi Python lain; environment ini {tag} "
                f"(Python {sys.version_info.major}.{sys.version_info.minor}). "
                "Aktifkan face_venv (Python 3.12) atau build ulang rsid_py.")
    return (f"modul rsid_py tidak ditemukan ({msg}). Taruh rsid_py.{tag}-win_amd64.pyd dan rsid.dll "
            "di folder proyek (sejajar main.py), lalu jalankan dari face_venv.")


def _port_of(item):
    """discover_devices() di build 0.25.0 mengembalikan string port; versi lain bisa berupa objek."""
    if isinstance(item, str):
        return item
    for attr in ("serial_port", "port"):
        v = getattr(item, attr, None)
        if v:
            return str(v)
    return str(item)


def _normalize_port(port):
    """COM10 ke atas wajib berbentuk \\\\.\\COM10 di Windows; bentuk ini juga aman untuk COM1-9."""
    if re.fullmatch(r"(?i)com\d+", port or ""):
        return "\\\\.\\" + port.upper()
    return port


class RsidDevice(Device):
    """
    Kamera F455 asli lewat rsid_py (build SDK 0.25.0, Python 3.12).

    API yang dipakai (sudah dicek dengan help(rsid_py.FaceAuthenticator) di perangkat pengguna):
      discover_devices() -> list[str]            contoh: ['\\\\.\\COM10']
      FaceAuthenticator() ; .connect(port: str) ; .disconnect()
      .authenticate_loop(on_result(status, user_id), on_hint(status))
      .enroll(on_result(status), on_progress(pose), on_hint(status), user_id=...)
      .query_user_ids() ; .remove_user(user_id) ; .cancel()
    Tidak ada SerialConfig di versi ini.
    """

    def __init__(self, port=None):
        self._rsid = None
        self._f = None
        self._port = port or os.getenv("FACE_COM", "").strip() or None
        self._lock = threading.Lock()
        self._seen_status = set()
        # status autentikasi yang dianggap "wajah tidak dikenal" (bisa diubah lewat .env)
        raw = os.getenv("FACE_UNKNOWN_STATUSES", "Forbidden")
        self._unknown_names = {x.strip().lower() for x in raw.split(",") if x.strip()}

    @property
    def is_open(self):
        return self._f is not None

    def _pick_port(self, rsid):
        if self._port:
            return _normalize_port(self._port)
        try:
            devices = list(rsid.discover_devices())
        except Exception as e:
            raise DeviceError(f"discover_devices gagal: {e}")
        if not devices:
            raise DeviceError("F455 tidak ditemukan. Cek kabel USB dan tutup RSID Viewer. "
                              "Bisa juga isi FACE_COM=COM10 di .env.")
        return _port_of(devices[0])

    def open(self):
        _prepare_rsid_path()
        try:
            import rsid_py
        except ImportError as e:
            raise DeviceError(_explain_import_error(e))
        self._rsid = rsid_py
        port = self._pick_port(rsid_py)
        fa = None
        try:
            fa = rsid_py.FaceAuthenticator()
            fa.connect(port)
        except Exception as e:
            try:
                if fa is not None:
                    fa.disconnect()
            except Exception:
                pass
            raise DeviceError(f"gagal terhubung ke F455 di {port}: {e}. "
                              "Pastikan RSID Viewer / program lain yang memakai kamera sudah ditutup.")
        self._f = fa
        self.serial = port          # build ini tidak memberi nomor seri; port dipakai sebagai label
        log.info("F455 terhubung di %s", port)

    def close(self):
        f, self._f = self._f, None
        try:
            if f is not None:
                f.disconnect()
        except Exception as e:
            log.debug("disconnect: %s", e)

    @staticmethod
    def _name(status):
        return str(status).split(".")[-1]

    def _note_status(self, kind, name):
        """Catat nama status baru satu kali, supaya nama asli dari kamera terlihat di log."""
        key = (kind, name)
        if key not in self._seen_status:
            self._seen_status.add(key)
            log.info("status %s dari kamera: %s", kind, name)

    def run_auth_loop(self, on_result, on_hint=None):
        if not self._f:
            raise DeviceError("perangkat belum terbuka")
        rsid = self._rsid

        def _res(status, user_id=None, *_):
            name = self._name(status)
            self._note_status("auth", name)
            if status == rsid.AuthenticateStatus.Success:
                on_result("match", user_id)
            elif name.lower() in self._unknown_names:
                on_result("unknown", None)
            elif "spoof" in name.lower():
                on_result("spoof", None)
            else:
                on_result("other", None)

        def _hint(*args):
            name = self._name(args[0]) if args else ""
            self._note_status("hint", name)
            if on_hint:
                on_hint(name)

        try:
            self._f.authenticate_loop(on_result=_res, on_hint=_hint)
        except Exception as e:
            raise DeviceError(f"authenticate_loop gagal: {e}")

    def cancel(self):
        try:
            if self._f:
                self._f.cancel()
        except Exception as e:
            log.debug("cancel: %s", e)

    def enroll(self, user_id, on_progress=None, on_hint=None):
        if not self._f:
            raise DeviceError("perangkat belum terbuka")
        if len(user_id) > MAX_USER_ID:
            return False, "UserIdTooLong"
        rsid = self._rsid
        box = {"status": None}

        def _res(status, *_):
            box["status"] = status

        def _prog(pose, *_):
            if on_progress:
                on_progress(self._name(pose))

        def _hint(*args):
            name = self._name(args[0]) if args else ""
            self._note_status("enroll-hint", name)
            if on_hint:
                on_hint(name)

        try:
            self._f.enroll(on_result=_res, on_progress=_prog, on_hint=_hint, user_id=user_id)
        except Exception as e:
            return False, f"Exception:{e}"
        st = box["status"]
        if st is not None and st == rsid.EnrollStatus.Success:
            return True, "Success"
        return False, self._name(st) if st is not None else "NoResult"

    def query_user_ids(self):
        return list(self._f.query_user_ids())

    def remove_user(self, user_id):
        self._f.remove_user(user_id)


# --------------------------------------------------------------------------
class FakeDevice(Device):
    """Perangkat tiruan. inject(...) mensimulasikan wajah di depan kamera."""

    def __init__(self, enroll_delay=0.2):
        self.serial = "FAKE-0001"
        self.users = set()
        self.enroll_delay = enroll_delay
        self.fail_enroll = None            # None | "duplicate" | nama status lain
        self._q = queue.Queue()
        self._cancel = threading.Event()
        self._open = False

    @property
    def is_open(self):
        return self._open

    def open(self):
        self._open = True

    def close(self):
        self._open = False

    def inject(self, kind, uid=None):
        self._q.put((kind, uid))

    def run_auth_loop(self, on_result, on_hint=None):
        self._cancel.clear()
        while not self._cancel.is_set():
            try:
                kind, uid = self._q.get(timeout=0.1)
            except queue.Empty:
                continue
            on_result(kind, uid)

    def cancel(self):
        self._cancel.set()

    def enroll(self, user_id, on_progress=None, on_hint=None):
        for pose in ("Center", "Left", "Right"):
            time.sleep(self.enroll_delay)
            if on_progress:
                on_progress(pose)
        if self.fail_enroll == "duplicate":
            return False, "DuplicateFaceprints"
        if self.fail_enroll:
            return False, str(self.fail_enroll)
        self.users.add(user_id)
        return True, "Success"

    def query_user_ids(self):
        return sorted(self.users)

    def remove_user(self, user_id):
        self.users.discard(user_id)
