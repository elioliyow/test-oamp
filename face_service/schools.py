"""
Daftar sekolah untuk form registrasi.

Di backend OAMP, sekolah sebuah peserta ditentukan oleh AKUN GURU yang membuatnya (school_id diambil dari token login,
isi form diabaikan). Akun admin tidak punya sekolah. Jadi "memilih sekolah" berarti mendaftarkan lewat akun guru
sekolah itu. Satu akun per sekolah dikonfigurasi di .env:

    FACE_USER=kiosk_uswah      FACE_PASS=...       # akun utama
    FACE_USER_2=kiosk_menur    FACE_PASS_2=...     # sekolah kedua (sampai _9)

Nama dan id sekolah TIDAK ditulis di .env: dibaca dari respons login tiap akun.
"""
import dataclasses
import logging
import threading
import time

from .backend import BackendClient, BackendError

log = logging.getLogger("face.schools")


class SchoolDirectory:
    def __init__(self, cfg, client_factory=BackendClient):
        self.cfg = cfg
        self._factory = client_factory
        self._clients = {}      # school_id -> BackendClient (sudah login)
        self._names = {}        # school_id -> nama
        self.errors = []
        self.version = 0        # naik tiap refresh selesai (UI memantau ini)
        self.last_refresh = 0.0
        self._lock = threading.Lock()
        self._busy = False

    def refresh(self):
        clients, names, errors = {}, {}, []
        for user, password in self.cfg.accounts():
            client = self._factory(dataclasses.replace(self.cfg, backend_user=user, backend_pass=password))
            try:
                client.login_info()
            except BackendError as e:
                errors.append(f"{user}: {e}")
                continue
            sid = client.school_id
            if sid is None:
                errors.append(f"{user}: akun ini tidak punya sekolah (pakai akun guru yang punya sekolah)")
                continue
            if sid in clients:
                errors.append(f"{user}: sekolahnya sama dengan akun lain, dilewati")
                continue
            clients[sid] = client
            names[sid] = client.school_name or f"Sekolah {sid}"
        for e in errors:
            log.warning("akun sekolah dilewati: %s", e)
        with self._lock:
            self._clients, self._names, self.errors = clients, names, errors
            self.last_refresh = time.time()
            self.version += 1

    def refresh_async(self, max_age=0.0):
        """Refresh di thread lain (login bisa lambat bila server mati). Dilewati kalau masih baru/sedang jalan."""
        with self._lock:
            if self._busy or (time.time() - self.last_refresh) < max_age:
                return
            self._busy = True

        def work():
            try:
                self.refresh()
            except Exception as e:      # jangan sampai thread mati diam-diam
                log.error("refresh sekolah gagal: %s", e)
            finally:
                with self._lock:
                    self._busy = False

        threading.Thread(target=work, daemon=True, name="school-refresh").start()

    def choices(self):
        with self._lock:
            return sorted(({"id": i, "name": n} for i, n in self._names.items()), key=lambda c: c["name"].lower())

    def client_for(self, school_id):
        with self._lock:
            return self._clients.get(school_id)
