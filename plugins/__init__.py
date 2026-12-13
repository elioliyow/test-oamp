"""
Sistem plugin OAMP (plug and play).

main.py hanya memanggil emit("nama_event", ...). Siapa yang mendengar
ditentukan di plugins/plugins.json. Kalau folder ini dihapus atau
PLUGINS=off di .env, game berjalan seperti biasa.
"""
import os
import threading
from pathlib import Path

_BASE = Path(__file__).resolve().parent.parent   # folder proyek (tempat main.py)
_bus = None
_lock = threading.Lock()


def _get_bus():
    global _bus
    if _bus is None:
        with _lock:
            if _bus is None:
                from .bus import Bus
                _bus = Bus(_BASE)
    return _bus


def emit(event, **data):
    """Kirim event ke semua plugin aktif. Tidak pernah melempar error ke pemanggil."""
    try:
        if os.getenv("PLUGINS", "on").strip().lower() in ("off", "0", "false", "no"):
            return
        _get_bus().emit(event, data)
    except Exception as e:  # plugin tidak boleh menjatuhkan game
        print(f">>> [PLUGINS] emit gagal: {e}")
