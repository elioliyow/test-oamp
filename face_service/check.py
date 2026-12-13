"""
Pemeriksaan awal: python -m face_service --check

Mengecek satu per satu apa yang dibutuhkan face_service dan mengatakan apa yang harus
diperbaiki. Tidak mengubah data apa pun (tidak membuat peserta, tidak merekam wajah).
Tutup RSID Viewer sebelum menjalankan, karena port kamera hanya bisa dipakai satu program.
"""
import struct
import sys

import requests

from .backend import BackendClient, BackendError
from .config import ROOT, Config
from .device import DeviceError, RsidDevice, _search_dirs

OK, BAD, SKIP = "[OK]    ", "[GAGAL] ", "[LEWATI]"


def _line(tag, text, hint=""):
    print(f"{tag} {text}")
    if hint:
        for h in hint.splitlines():
            print(f"         -> {h}")


def _alive(base):
    """Server dianggap hidup kalau menjawab HTTP apa pun (tidak semua backend punya /health)."""
    try:
        requests.get(base, timeout=3)
        return True
    except requests.RequestException:
        return False


def run_check(cfg=None):
    cfg = cfg or Config.load()
    fails = 0

    # 1. Python
    v = sys.version_info
    bits = struct.calcsize("P") * 8
    if (v.major, v.minor) == (3, 12) and bits == 64:
        _line(OK, f"Python {v.major}.{v.minor}.{v.micro} ({bits}-bit)")
    else:
        fails += 1
        _line(BAD, f"Python {v.major}.{v.minor}.{v.micro} ({bits}-bit)",
              "rsid_py dibuat untuk Python 3.12 64-bit (nama file .pyd mengandung cp312).\n"
              "Jalankan dari face_venv yang dibuat dengan: py -3.12 -m venv face_venv")

    # 2. Paket pip
    for mod, pip in (("requests", "requests"), ("dotenv", "python-dotenv"),
                     ("customtkinter", "customtkinter"), ("pyttsx3", "pyttsx3")):
        try:
            __import__(mod)
            _line(OK, f"paket {pip}")
        except Exception as e:
            if mod == "pyttsx3":
                _line(SKIP, f"paket {pip} tidak ada, suara dimatikan ({e})",
                      "pip install -r requirements_face.txt   (atau isi FACE_TTS=none di .env)")
            else:
                fails += 1
                _line(BAD, f"paket {pip} tidak ada", "pip install -r requirements_face.txt")

    # 3. rsid_py + kamera
    dev = RsidDevice()
    try:
        dev.open()
        _line(OK, f"rsid_py termuat dari: {getattr(dev._rsid, '__file__', '?')}")
        _line(OK, f"kamera F455 terhubung di {dev.serial}")
        names = [n for n in dir(dev._rsid.AuthenticateStatus) if not n.startswith("_")]
        _line(OK, "nama AuthenticateStatus: " + ", ".join(names))
        if "Forbidden" not in names:
            fails += 1
            _line(BAD, "status 'Forbidden' tidak ada di build ini",
                  "Isi FACE_UNKNOWN_STATUSES=<nama status 'wajah tidak cocok'> di .env, pilih dari daftar di atas.")
        try:
            ids = dev.query_user_ids()
            _line(OK, f"wajah tersimpan di kamera: {len(ids)} ({', '.join(ids[:8])}{'...' if len(ids) > 8 else ''})")
        except Exception as e:
            fails += 1
            _line(BAD, f"query_user_ids gagal: {e}")
    except DeviceError as e:
        fails += 1
        _line(BAD, "kamera / rsid_py", str(e))
        dirs = ", ".join(str(d) for d in _search_dirs()) or "(tidak ada)"
        print(f"         folder yang dicari: {dirs}")
    finally:
        dev.close()

    # 4. .env
    env_file = ROOT / ".env"
    if env_file.exists():
        _line(OK, f".env ditemukan: {env_file}")
    else:
        fails += 1
        _line(BAD, ".env tidak ditemukan", "Copy-Item .env.example .env   (lalu isi API_SERVER_URL, FACE_USER, FACE_PASS)")
    print(f"         API/FACE_BACKEND_URL = {cfg.backend_url}")
    print(f"         FACE_USER            = {cfg.backend_user or '(kosong)'}")
    print(f"         FACE_PASS            = {'(terisi)' if cfg.backend_pass else '(kosong)'}")

    # 5. Server OAMP (database)
    be = BackendClient(cfg)
    if _alive(cfg.backend_url):
        _line(OK, f"server menjawab di {cfg.backend_url}")
        if not cfg.accounts():
            fails += 1
            _line(BAD, "FACE_USER / FACE_PASS belum diisi di .env",
                  "Isi dengan akun guru yang punya sekolah. Untuk mock_backend: guru / guru123")
        else:
            from .schools import SchoolDirectory
            sd = SchoolDirectory(cfg)
            sd.refresh()
            for c in sd.choices():
                _line(OK, f"sekolah '{c['name']}' (id {c['id']}): akun guru bisa login")
            for e in sd.errors:
                fails += 1
                _line(BAD, "akun sekolah", e)
            if len(sd.choices()) == 1:
                _line(SKIP, "hanya satu sekolah yang bisa dipakai, kotak pilihan sekolah tidak tampil di form",
                      "Untuk sekolah kedua: tambah FACE_USER_2 dan FACE_PASS_2 di .env (akun guru sekolah itu)")
    else:
        fails += 1
        _line(BAD, f"server tidak menjawab di {cfg.backend_url}",
              "Tanpa server, registrasi dan login wajah tidak bisa jalan (UID dicek ke server).\n"
              "Pilih salah satu: (a) nyalakan oamp-backend,  (b) uji lokal: python -m face_service.mock_backend,\n"
              "(c) arahkan API_SERVER_URL ke server yang sudah ada. Lihat PANDUAN_PLUGIN.md bagian 'Database'.")

    print()
    if fails:
        print(f"Ada {fails} masalah di atas. Perbaiki dari yang paling atas.")
    else:
        print("Semua siap. Jalankan: python -m face_service")
    return 1 if fails else 0
