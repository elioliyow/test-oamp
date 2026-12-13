"""
Plugin voice: suara "sosial" OAMP (sapaan, selamat datang, "udah lama nggak main").

YANG SUDAH ADA di game dan TIDAK diganti plugin ini: pujian per level, transisi level,
hitung mundur, "selesai" (core/audio.py). Plugin ini hanya menambah yang belum ada:
  - first_visit  : pertama kali terdeteksi di perangkat ini
  - returning    : datang lagi (belum lama)
  - absence      : sudah >= absence_days hari tidak datang
  - finish       : (default mati) ucapan selesai bernama

Mode (voice.json "mode" atau env VOICE_MODE):
  tts  kalimat penuh dengan nama (TTS), jatuh ke wav bila TTS tidak tersedia
  wav  hanya file wav yang sudah ada di AUDIO/ (tanpa nama)
  off  diam
Matikan total: env VOICE_PLUGIN=off.

Audio diputar lewat core.audio.play_audio sehingga antre bersama suara game
(tidak saling memotong).
"""
import hashlib
import json
import os
import queue
import random
import threading
import time
from pathlib import Path


def _log(msg):
    print(f">>> [VOICE] {msg}")


# ------------------------------------------------------------------ memori kunjungan
class VisitStore:
    """Catatan kunjungan per UID di perangkat ini: {uid: {"last_ts", "arrivals", "plays"}}."""

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._data = {}
        try:
            self._data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self._data = {}

    def get(self, uid):
        with self._lock:
            rec = self._data.get(uid)
            return dict(rec) if rec else None

    def touch_arrival(self, uid, now):
        with self._lock:
            rec = self._data.setdefault(uid, {"last_ts": 0, "arrivals": 0, "plays": 0})
            rec["last_ts"] = now
            rec["arrivals"] += 1
            self._save()

    def record_play(self, uid, now):
        with self._lock:
            rec = self._data.setdefault(uid, {"last_ts": 0, "arrivals": 0, "plays": 0})
            rec["last_ts"] = now
            rec["plays"] += 1
            self._save()

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except Exception as e:
            _log(f"gagal simpan memori kunjungan: {e}")


# ------------------------------------------------------------------ TTS -> file wav (cache)
class PyttsxSynth:
    """TTS offline (SAPI5 di Windows) yang menulis ke file wav, lalu di-cache per kalimat."""

    VOICE_HINT = ("indo", "id-id", "andika", "gadis", "ardi")

    def __init__(self, cache_dir, rate=165):
        self.cache_dir = Path(cache_dir)
        self.rate = rate
        self.available = True
        self._q = queue.Queue()
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._worker, daemon=True, name="voice-tts")
        self._thread.start()

    def _key(self, text):
        return hashlib.sha1(f"{self.rate}|{text}".encode("utf-8")).hexdigest()[:16]

    def synthesize(self, text, timeout=12.0):
        """Mengembalikan Path wav, atau None kalau gagal."""
        path = self.cache_dir / f"{self._key(text)}.wav"
        if path.exists() and path.stat().st_size > 0:
            return path
        self._ready.wait(10)                      # tunggu mesin TTS selesai inisialisasi
        if not self.available:
            return None
        done = threading.Event()
        box = {}
        self._q.put((text, path, done, box))
        if not done.wait(timeout):
            _log("TTS terlalu lama, dilewati")
            return None
        return box.get("path")

    def _worker(self):
        try:
            import pyttsx3
            eng = pyttsx3.init()
            eng.setProperty("rate", self.rate)
            for v in eng.getProperty("voices"):
                blob = f"{getattr(v, 'name', '')} {getattr(v, 'id', '')} {getattr(v, 'languages', '')}".lower()
                if any(h in blob for h in self.VOICE_HINT):
                    eng.setProperty("voice", v.id)
                    _log(f"suara TTS: {v.name}")
                    break
            else:
                _log("tidak ada suara Indonesia terpasang; memakai suara bawaan (pengucapan bisa aneh)")
        except Exception as e:
            _log(f"pyttsx3 tidak tersedia ({e}); jatuh ke file wav yang sudah ada")
            self.available = False
            self._ready.set()
            return
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._ready.set()
        while True:
            text, path, done, box = self._q.get()
            try:
                eng.save_to_file(text, str(path))
                eng.runAndWait()
                if path.exists() and path.stat().st_size > 0:
                    box["path"] = path
            except Exception as e:
                _log(f"TTS gagal: {e}")
            finally:
                done.set()


# ------------------------------------------------------------------ plugin
def _default_player(path):
    from core.audio import play_audio          # antre bersama suara game (_AUDIO_LOCK)
    play_audio(path)


class VoicePlugin:
    def __init__(self, base, cfg=None, synth=None, player=None, clock=time.time, store=None):
        self.base = Path(base)
        if cfg is None:
            cfg = json.loads(Path(__file__).with_name("voice.json").read_text(encoding="utf-8"))
        self.cfg = cfg
        self.mode = self._resolve_mode()
        self.clock = clock
        self.player = player or _default_player
        self.audio_dir = self.base / "AUDIO"
        self.min_gap = float(cfg.get("min_gap_seconds", 4))
        self.absence_days = float(cfg.get("absence_days", 7))
        self._last_spoken = -1e9

        data_dir = self.base / "plugins" / "data"
        self.store = store or VisitStore(data_dir / "visits.json")

        self.synth = synth
        if self.synth is None and self.mode == "tts":
            tcfg = cfg.get("tts", {})
            cache = Path(tcfg.get("cache_dir", "plugins/data/tts_cache"))
            if not cache.is_absolute():
                cache = self.base / cache
            self.synth = PyttsxSynth(cache, tcfg.get("rate", 165))
        _log(f"siap. mode={self.mode}")

    def _resolve_mode(self):
        if os.getenv("VOICE_PLUGIN", "on").strip().lower() in ("off", "0", "false", "no"):
            return "off"
        mode = (os.getenv("VOICE_MODE") or self.cfg.get("mode", "tts")).strip().lower()
        return mode if mode in ("tts", "wav", "off") else "tts"

    # ---------- event ----------
    def handle(self, event, data):
        uid = data.get("uid") or ""
        nick = data.get("nick") or ""
        now = self.clock()

        if event == "participant_verified" and uid:
            category = self._category(uid, now)
            self.store.touch_arrival(uid, now)
            self._maybe_speak(category, nick)
        elif event == "test_finished":
            if uid:
                self.store.record_play(uid, now)
            self._maybe_speak("finish", nick)

    def _category(self, uid, now):
        rec = self.store.get(uid)
        if not rec or rec.get("arrivals", 0) + rec.get("plays", 0) == 0:
            return "first_visit"
        days = (now - rec.get("last_ts", 0)) / 86400.0
        return "absence" if days >= self.absence_days else "returning"

    def _maybe_speak(self, category, nick):
        if self.mode == "off":
            return
        if not self.cfg.get("events", {}).get(category, False):
            return
        now = time.monotonic()
        if now - self._last_spoken < self.min_gap:
            return
        self._last_spoken = now

        path = None
        if self.mode == "tts" and self.synth is not None and nick:
            options = self.cfg.get("phrases", {}).get(category) or []
            if options:
                try:
                    path = self.synth.synthesize(random.choice(options).format(nick=nick))
                except Exception as e:
                    _log(f"TTS error: {e}")
        if path is None:
            name = (self.cfg.get("wav_fallback") or {}).get(category)
            if name:
                p = self.audio_dir / f"{name}.wav"
                if p.is_file():
                    path = p
                else:
                    _log(f"file wav tidak ditemukan: {p}")
        if path is None:
            return
        try:
            self.player(path)
        except Exception as e:
            _log(f"gagal memutar {Path(path).name}: {e}")


def create(base):
    return VoicePlugin(base)
