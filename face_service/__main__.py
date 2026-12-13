"""
Jalankan dari folder proyek:
    python -m face_service            # kamera asli + jendela registrasi
    python -m face_service --fake     # tanpa kamera (uji)
    python -m face_service --headless # tanpa jendela
    python -m face_service --check    # periksa kamera, rsid_py, .env, dan server (tidak mengubah data)
"""
import argparse
import logging
import time

from .backend import BackendClient
from .config import Config
from .core import FaceCore
from .device import FakeDevice, RsidDevice
from .local_api import LocalApi
from .tts import Speaker


def main(argv=None):
    ap = argparse.ArgumentParser(prog="face_service")
    ap.add_argument("--fake", action="store_true", help="pakai kamera tiruan")
    ap.add_argument("--headless", action="store_true", help="tanpa jendela")
    ap.add_argument("--no-tts", action="store_true", help="matikan suara")
    ap.add_argument("--check", action="store_true", help="periksa kamera, rsid_py, .env, dan server lalu keluar")
    ap.add_argument("--port", type=int)
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    cfg = Config.load()
    if a.check:
        from .check import run_check
        return run_check(cfg)
    if a.fake:
        cfg.device = "fake"
    if a.no_tts:
        cfg.tts = "none"
    if a.port:
        cfg.port = a.port

    device = FakeDevice() if cfg.device == "fake" else RsidDevice()
    backend = BackendClient(cfg)
    speaker = Speaker(cfg.tts, cfg.tts_rate)
    core = FaceCore(cfg, device, backend, speaker)
    if cfg.device != "fake" and cfg.accounts():
        from .schools import SchoolDirectory
        core.schools = SchoolDirectory(cfg)
        core.schools.refresh_async()
    api = LocalApi(core, cfg.host, cfg.port, debug_device=device if cfg.device == "fake" else None)
    api.start()
    core.start()
    logging.getLogger("face").info("backend=%s  device=%s  tts=%s  api=127.0.0.1:%d",
                                   cfg.backend_url, cfg.device, cfg.tts, api.port)
    try:
        if a.headless:
            while True:
                time.sleep(1)
        else:
            from .ui import run_ui
            run_ui(core, cfg)
    except KeyboardInterrupt:
        pass
    finally:
        core.stop()
        api.stop()


if __name__ == "__main__":
    raise SystemExit(main())
