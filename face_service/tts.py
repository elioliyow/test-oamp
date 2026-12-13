"""
Suara (TTS). Default: pyttsx3 (SAPI5 di Windows, offline).
Semua pembicaraan berjalan di thread sendiri, jadi UI dan game tidak menunggu.
"""
import logging
import queue
import threading
import time

log = logging.getLogger("face.tts")


class Speaker:
    def __init__(self, engine="pyttsx3", rate=165, voice_hint=("indo", "id-id", "andika", "gadis", "ardi")):
        self.engine_name = engine
        self.rate = rate
        self.voice_hint = voice_hint
        self.spoken = []                   # riwayat (berguna untuk uji)
        self._q = queue.Queue(maxsize=8)
        self._last_by_key = {}
        self._thread = None
        if engine == "pyttsx3":
            self._thread = threading.Thread(target=self._worker, daemon=True, name="tts")
            self._thread.start()

    def speak(self, text, key=None, min_gap=0.0):
        if not text:
            return
        now = time.monotonic()
        if key is not None and (now - self._last_by_key.get(key, -1e9)) < min_gap:
            return
        if key is not None:
            self._last_by_key[key] = now
        self.spoken.append(text)
        log.info("[TTS] %s", text)
        if self._thread is None:
            return
        # hanya simpan yang terbaru kalau antrean penuh
        try:
            self._q.put_nowait(text)
        except queue.Full:
            try:
                self._q.get_nowait()
            except queue.Empty:
                pass
            try:
                self._q.put_nowait(text)
            except queue.Full:
                pass

    def _worker(self):
        try:
            import pyttsx3
            eng = pyttsx3.init()
            eng.setProperty("rate", self.rate)
            chosen = None
            for v in eng.getProperty("voices"):
                blob = f"{getattr(v, 'name', '')} {getattr(v, 'id', '')} {getattr(v, 'languages', '')}".lower()
                if any(h in blob for h in self.voice_hint):
                    chosen = v
                    break
            if chosen:
                eng.setProperty("voice", chosen.id)
                log.info("Suara TTS: %s", chosen.name)
            else:
                log.warning("Tidak ada suara Bahasa Indonesia di PC ini; memakai suara bawaan "
                            "(pengucapan bisa aneh). Pasang paket bahasa Indonesia di Windows.")
        except Exception as e:
            log.warning("pyttsx3 tidak bisa dipakai (%s); suara dimatikan, teks hanya dicatat.", e)
            self._thread = None
            return
        while True:
            text = self._q.get()
            try:
                eng.say(text)
                eng.runAndWait()
            except Exception as e:
                log.warning("TTS gagal: %s", e)
