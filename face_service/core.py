"""
Otak face_service (tanpa UI, bisa diuji headless).

Tugas:
  - menjalankan loop autentikasi F455 di background
  - wajah dikenal  -> sapa + terbitkan "event login" (diambil main.py lewat API lokal)
  - wajah asing    -> tawarkan registrasi (UI)
  - register()     -> buat peserta di backend, daftarkan wajah ke F455, rollback kalau gagal
"""
import json
import logging
import queue
import random
import re
import threading
import time
from pathlib import Path

from .backend import BackendError
from .device import DeviceError, MAX_USER_ID

log = logging.getLogger("face.core")
PHRASES_PATH = Path(__file__).with_name("phrases.json")


class RegistrationError(Exception):
    def __init__(self, message, phrase="enroll_fail"):
        super().__init__(message)
        self.phrase = phrase


def age_from_grade(grade, base=6):
    """Perkiraan usia dari kelas SD: kelas N -> base + N tahun (4A -> 10). None kalau tidak bisa ditentukan."""
    m = re.search(r"\d+", str(grade or ""))
    if not m or base <= 0:
        return None
    age = base + int(m.group())
    return age if 3 <= age <= 150 else None


def validate_nick(raw, cfg):
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s or not re.fullmatch(r"[A-Za-z0-9 ]+", s):
        raise ValueError("Nama panggilan hanya boleh huruf dan angka.")
    if len(s) < cfg.nick_min:
        raise ValueError(f"Nama panggilan minimal {cfg.nick_min} huruf.")
    if len(s) > cfg.nick_max:
        raise ValueError(f"Nama panggilan maksimal {cfg.nick_max} huruf.")
    return " ".join(w.capitalize() for w in s.split(" "))


class FaceCore:
    def __init__(self, cfg, device, backend, speaker, phrases=None):
        self.cfg = cfg
        self.device = device
        self.backend = backend
        self.speaker = speaker
        self.phrases = phrases or json.loads(PHRASES_PATH.read_text(encoding="utf-8"))

        self.state = "starting"          # starting | idle | registering | error
        self.error = ""
        self.schools = None             # SchoolDirectory (opsional): pilihan sekolah saat registrasi
        self.seq = 0
        # penanda "nyala" ini: berubah tiap face_service dijalankan ulang, supaya klien (game) tahu nomor seq di-reset
        self.boot = f"{int(time.time() * 1000):x}"
        self.last_event = None           # {"seq","uid","nick","ts"}
        self.ui_events = queue.Queue()   # ("unknown_face", None) dst. untuk UI

        self._running = False
        self._thread = None
        self._paused = threading.Event()
        self._loop_active = threading.Event()
        self._reg_lock = threading.Lock()

        self._last_seen_uid = None
        self._last_seen_ts = 0.0
        self._playing_until = 0.0
        self._arrival_not_before = 0.0   # selama ini, wajah yang terlihat diabaikan (jeda setelah re-arm)
        self._unknown_times = []
        self._register_block_until = 0.0
        self._cache = self._load_cache()

    # ------------------------------------------------------------ util
    def _load_cache(self):
        try:
            return json.loads(Path(self.cfg.cache_path).read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_cache(self):
        try:
            Path(self.cfg.cache_path).write_text(json.dumps(self._cache, ensure_ascii=False, indent=1), encoding="utf-8")
        except Exception as e:
            log.warning("gagal simpan cache: %s", e)

    def say(self, key, **fmt):
        opts = self.phrases.get(key) or []
        if opts:
            self.speaker.speak(random.choice(opts).format(**fmt), key=key if key in ("enroll_keep", "too_far", "too_close") else None, min_gap=4.0)

    # ------------------------------------------------------------ status
    def status(self):
        return {
            "state": self.state,
            "error": self.error,
            "device_open": bool(self.device.is_open),
            "device_serial": self.device.serial,
            "seq": self.seq,
            "boot": self.boot,
            "playing": self._is_playing(time.time()),
            "known_nicknames": len(self._cache),
        }

    def event_after(self, after):
        ev = self.last_event
        if ev and ev["seq"] > after:
            return ev
        return None

    def set_playing(self, playing, rearm=False):
        """
        playing=True : anak sedang main, jangan sapa/login siapa pun (kedaluwarsa setelah playing_ttl).
        rearm=True   : game kembali ke layar input dan MENUNGGU login. Lupakan "anak yang sama masih duduk"
                       supaya anak yang masih di depan kamera dikenali lagi (setelah jeda singkat), dan hapus
                       status "sedang main" yang mungkin tertinggal karena game ditutup di tengah tes.
        """
        self._playing_until = time.time() + self.cfg.playing_ttl if playing else 0.0
        if rearm:
            self._last_seen_uid, self._last_seen_ts = None, 0.0
            self._unknown_times.clear()
            self._arrival_not_before = time.time() + max(0.0, self.cfg.rearm_delay)
            log.info("re-arm: game menunggu login, deteksi dibuka lagi dalam %.0f detik", self.cfg.rearm_delay)

    def _is_playing(self, now):
        return now < self._playing_until

    # ------------------------------------------------------------ siklus hidup
    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="face-loop")
        self._thread.start()

    def stop(self):
        self._running = False
        try:
            self.device.cancel()
        except Exception:
            pass
        if self._thread:
            self._thread.join(timeout=3)

    def _run(self):
        while self._running:
            if self._paused.is_set():
                time.sleep(0.1)
                continue
            if not self.device.is_open:
                try:
                    self.device.open()
                    self.error = ""
                except DeviceError as e:
                    self.state, self.error = "error", str(e)
                    time.sleep(3)
                    continue
            try:
                self._loop_active.set()
                if self._paused.is_set():       # pause diminta tepat saat loop mau mulai
                    continue
                if self.state != "registering":
                    self.state, self.error = "idle", ""
                self.device.run_auth_loop(self._on_auth)
            except DeviceError as e:
                self.state, self.error = "error", str(e)
                log.warning("loop autentikasi berhenti: %s", e)
                try:
                    self.device.close()
                except Exception:
                    pass
                time.sleep(2)
            except Exception:
                log.exception("error tak terduga di loop autentikasi")
                time.sleep(2)
            finally:
                self._loop_active.clear()
            time.sleep(0.05)

    def _pause_loop(self):
        self._paused.set()
        try:
            self.device.cancel()
        except Exception:
            pass
        t0 = time.time()
        last_cancel = t0
        while self._loop_active.is_set() and time.time() - t0 < 8:
            if time.time() - last_cancel > 0.25:     # ulangi cancel kalau loop baru saja mulai
                last_cancel = time.time()
                try:
                    self.device.cancel()
                except Exception:
                    pass
            time.sleep(0.05)

    def _resume_loop(self):
        self._paused.clear()

    # ------------------------------------------------------------ hasil autentikasi
    def _on_auth(self, kind, uid):
        now = time.time()
        if kind == "match" and uid:
            self._on_match(uid, now)
        elif kind == "unknown":
            self._on_unknown(now)
        elif kind == "spoof":
            log.warning("kemungkinan spoof (foto/video) terdeteksi")

    def _on_match(self, uid, now):
        if now < self._arrival_not_before:
            return          # jeda re-arm: jangan catat dulu, supaya setelah jeda dianggap kedatangan baru
        self._unknown_times.clear()
        prev_uid, prev_ts = self._last_seen_uid, self._last_seen_ts
        self._last_seen_uid, self._last_seen_ts = uid, now
        if self._is_playing(now) or self.state == "registering":
            return
        if uid == prev_uid and (now - prev_ts) < self.cfg.absence_seconds:
            return   # anak yang sama masih duduk di depan kamera
        threading.Thread(target=self._arrival, args=(uid, now), daemon=True).start()

    def _arrival(self, uid, now):
        nick = self._resolve_nick(uid)
        self._publish(uid, nick, now)
        self.say("greet", nick=nick)

    def _resolve_nick(self, uid):
        try:
            p = self.backend.get_participant(uid)
            if p and p.get("name"):
                self._cache[uid] = p["name"]
                self._save_cache()
                return p["name"]
        except BackendError as e:
            log.warning("lookup %s gagal: %s", uid, e)
        return self._cache.get(uid, uid)

    def _publish(self, uid, nick, ts=None):
        self.seq += 1
        self.last_event = {"seq": self.seq, "uid": uid, "nick": nick, "ts": ts or time.time()}
        log.info("event login #%d: %s (%s)", self.seq, uid, nick)

    def _on_unknown(self, now):
        if now < self._arrival_not_before:
            return
        if self._is_playing(now) or self.state != "idle" or now < self._register_block_until:
            return
        self._unknown_times = [t for t in self._unknown_times if now - t <= self.cfg.unknown_window]
        self._unknown_times.append(now)
        if len(self._unknown_times) >= self.cfg.unknown_hits:
            self._unknown_times.clear()
            self._register_block_until = now + self.cfg.register_cooldown
            self.say("unknown")
            self.ui_events.put(("unknown_face", None))

    # ------------------------------------------------------------ registrasi
    def _backend_for(self, school_id):
        """Klien backend untuk sekolah tertentu (akun guru sekolah itu)."""
        if school_id is None or self.schools is None:
            return self.backend
        client = self.schools.client_for(school_id)
        if client is None:
            raise RegistrationError("Akun guru untuk sekolah itu belum bisa login. "
                                    "Cek FACE_USER_n / FACE_PASS_n di .env (python -m face_service --check).",
                                    "backend_fail")
        return client

    def school_choices(self):
        return self.schools.choices() if self.schools else []

    def register(self, nick_raw, grade, progress=None, gender=None, school_id=None):
        """Blocking. Memanggil progress(stage, message). Melempar ValueError/RegistrationError.
        gender: 'male' / 'female' / None. Usia diperkirakan dari kelas (lihat age_from_grade).
        school_id: sekolah tujuan; peserta dibuat lewat akun guru sekolah itu (lihat schools.py). None = akun utama."""
        progress = progress or (lambda stage, msg: None)
        nick = validate_nick(nick_raw, self.cfg)
        if grade not in self.cfg.grades:
            raise ValueError("Pilih kelas dulu.")
        be = self._backend_for(school_id)
        if not self._reg_lock.acquire(blocking=False):
            raise RegistrationError("Sedang ada pendaftaran lain.", "backend_fail")

        created = None
        enrolled_uid = None
        self.state = "registering"
        try:
            progress("creating", "Membuat data peserta...")
            try:
                created = be.register_participant(
                    nick, grade, age=age_from_grade(grade, self.cfg.age_base), gender=gender)
            except BackendError as e:
                raise RegistrationError(f"Server: {e}", "backend_fail")
            uid = created["uid"]
            if len(uid) > MAX_USER_ID:
                raise RegistrationError("UID terlalu panjang untuk kamera. Pakai nama panggilan yang lebih pendek.", "enroll_fail")

            self._pause_loop()
            progress("enroll", "Lihat ke kamera dan tetap diam...")
            self.say("enroll_start")
            enrolled_uid = uid
            ok, detail = self.device.enroll(
                uid,
                on_progress=lambda pose: progress("enroll", f"Merekam wajah ({pose})..."),
                on_hint=self._on_enroll_hint,
            )
            if not ok:
                if "Duplicate" in detail:
                    raise RegistrationError("Wajah ini sudah terdaftar di kamera.", "duplicate")
                raise RegistrationError(f"Pendaftaran wajah gagal ({detail}).", "enroll_fail")

            progress("verifying", "Memeriksa...")
            if uid not in self.device.query_user_ids():
                raise RegistrationError("Wajah tidak tersimpan di kamera.", "enroll_fail")

            if self.cfg.use_face_links:
                try:
                    be.create_face_link(uid, self.device.serial)
                except BackendError as e:
                    log.warning("face link gagal disimpan (non-fatal): %s", e)

            self._cache[uid] = created["name"]
            self._save_cache()
            now = time.time()
            self._last_seen_uid, self._last_seen_ts = uid, now
            self._publish(uid, created["name"], now)
            self.say("enroll_done", nick=created["name"])
            progress("done", f"Halo {created['name']}! UID: {uid}")
            return {"uid": uid, "nick": created["name"], "grade": grade,
                    "age": created.get("age", 0), "gender": created.get("gender", "")}

        except Exception as e:
            # rollback supaya server dan kamera tetap sinkron
            if enrolled_uid:
                try:
                    self.device.remove_user(enrolled_uid)
                except Exception:
                    pass
            if created and created.get("id") is not None:
                try:
                    be.delete_participant(created["id"])
                except Exception as e2:
                    log.error("ROLLBACK GAGAL, peserta %s masih ada di server: %s", created.get("uid"), e2)
            if isinstance(e, RegistrationError):
                self.say(e.phrase)
                progress("error", str(e))
            elif not isinstance(e, ValueError):
                progress("error", f"Error: {e}")
            raise
        finally:
            self._resume_loop()
            self.state = "idle"
            self._register_block_until = time.time() + self.cfg.register_cooldown
            self._reg_lock.release()

    def cancel_registration(self):
        try:
            self.device.cancel()
        except Exception:
            pass

    def _on_enroll_hint(self, hint):
        h = (hint or "").lower()
        if "far" in h:
            self.say("too_far")
        elif "close" in h:
            self.say("too_close")
