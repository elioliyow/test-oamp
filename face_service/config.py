"""Konfigurasi face_service. Dibaca dari .env di folder proyek (sama dengan main.py)."""
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def load_env_file(path):
    """
    Baca .env dan jadikan sumber utama, SAMA seperti game (config.py di root memakai override=True).
    Variabel yang sudah tersangkut di terminal/Windows dan berbeda dari .env akan ditimpa, dengan peringatan
    (hanya nama variabelnya, nilai tidak dicetak). Mengembalikan daftar nama variabel yang ditimpa.
    """
    overridden = []
    try:
        from dotenv import dotenv_values, load_dotenv
        for k, v in (dotenv_values(path) or {}).items():
            if v is not None and k in os.environ and os.environ[k].strip() != v.strip():
                overridden.append(k)
        load_dotenv(path, override=True)
    except Exception:
        return overridden
    for k in overridden:
        print(f"[face_service] {k} di terminal berbeda dari .env: memakai nilai .env", file=sys.stderr)
    return overridden


load_env_file(ROOT / ".env")


def _env(name, default=""):
    return os.getenv(name, default).strip()


def _env_float(name, default):
    try:
        return float(_env(name, str(default)))
    except ValueError:
        return float(default)


def _default_grades():
    return [f"{n}{c}" for n in range(1, 7) for c in "ABCD"]


@dataclass
class Config:
    # --- backend (oamp-backend) ---
    backend_url: str = "http://127.0.0.1:8080"
    backend_user: str = ""          # akun guru/admin yang punya sekolah
    backend_pass: str = ""
    # akun guru tambahan, satu per sekolah: FACE_USER_2/FACE_PASS_2 ... FACE_USER_9/FACE_PASS_9
    extra_accounts: list = field(default_factory=list)
    use_face_links: bool = False    # true setelah patch backend (face_links) dipasang

    # --- perangkat & suara ---
    device: str = "rsid"            # rsid | fake
    tts: str = "pyttsx3"            # pyttsx3 | none
    tts_rate: int = 165

    # --- API lokal untuk main.py ---
    host: str = "127.0.0.1"
    port: int = 8765

    # --- form registrasi ---
    grades: list = field(default_factory=_default_grades)
    nick_min: int = 2
    nick_max: int = 20
    age_base: int = 6                   # usia = age_base + angka kelas (kelas 4 -> 10 th). 0/negatif = jangan isi usia

    # --- perilaku ---
    rearm_delay: float = 4.0            # jeda setelah game kembali ke layar input sebelum anak boleh dikenali lagi
    absence_seconds: float = 60.0       # anak harus "hilang" selama ini sebelum disapa lagi
    unknown_hits: int = 3               # berapa kali wajah asing terdeteksi sebelum menawarkan registrasi
    unknown_window: float = 6.0         # ...dalam jendela waktu ini (detik)
    register_cooldown: float = 45.0     # jeda sebelum menawarkan registrasi lagi
    playing_ttl: float = 600.0          # status "sedang main" kedaluwarsa setelah ini (detik)

    cache_path: Path = ROOT / "face_service" / "cache.json"

    def accounts(self):
        """Semua akun guru (user, password) yang dikonfigurasi, akun utama lebih dulu."""
        out = [(self.backend_user, self.backend_pass)] if self.backend_user else []
        return out + list(self.extra_accounts)

    @classmethod
    def load(cls):
        c = cls()
        c.backend_url = (_env("FACE_BACKEND_URL") or _env("API_SERVER_URL") or c.backend_url).rstrip("/")
        c.backend_user = _env("FACE_USER")
        c.backend_pass = _env("FACE_PASS")
        for i in range(2, 10):
            u = _env(f"FACE_USER_{i}")
            if u:
                c.extra_accounts.append((u, _env(f"FACE_PASS_{i}")))
        c.use_face_links = _env("FACE_USE_FACE_LINKS", "false").lower() in ("1", "true", "yes")
        c.device = _env("FACE_DEVICE", c.device).lower()
        c.tts = _env("FACE_TTS", c.tts).lower()
        c.tts_rate = int(_env_float("FACE_TTS_RATE", c.tts_rate))
        c.port = int(_env_float("FACE_PORT", c.port))
        grades = _env("FACE_GRADES")
        if grades:
            c.grades = [g.strip() for g in grades.split(",") if g.strip()]
        c.age_base = int(_env_float("FACE_AGE_BASE", c.age_base))
        c.rearm_delay = _env_float("FACE_REARM_DELAY", c.rearm_delay)
        c.absence_seconds = _env_float("FACE_ABSENCE_SECONDS", c.absence_seconds)
        c.register_cooldown = _env_float("FACE_REGISTER_COOLDOWN", c.register_cooldown)
        return c
