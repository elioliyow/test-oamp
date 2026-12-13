"""
Uji plugin TANPA menjalankan game/kamera.
Menembakkan event palsu seperti yang akan dikirim main.py.

  python plugins/simulate_events.py          -> dry-run (hanya mencetak file yang akan diputar)
  python plugins/simulate_events.py --real   -> benar-benar memutar suara
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if "--real" not in sys.argv:
    os.environ["VOICE_DRY_RUN"] = "1"

from plugins import emit  # noqa: E402

GAP = 2.2 if "--real" in sys.argv else 0.6
ctx = dict(nick="Budi", uid="TEST-001", mode="training")

print("=== MODE TRAINING ===")
for lvl in range(1, 9):
    emit("level_start", level=lvl, time_sec=0.0, **ctx)
    time.sleep(GAP)
    skipped = (lvl == 4)                      # simulasi level 4 dilewati
    emit("level_complete", level=lvl, time_sec=0.0 if skipped else 10.0 + lvl, **ctx)
    time.sleep(GAP)
emit("test_finished", times=[11, 12, 13, 0, 15, 16, 17, 18], **ctx)
time.sleep(GAP * 2)
emit("retry", **ctx)

print("\n=== MODE COMPETITION (hanya 'selesai' yang boleh bersuara) ===")
ctx["mode"] = "competition"
emit("level_start", level=2, time_sec=0.0, **ctx)
emit("level_complete", level=2, time_sec=9.0, **ctx)
time.sleep(GAP)
emit("test_finished", times=[9], **ctx)
time.sleep(GAP * 2)
print("\nSelesai.")
