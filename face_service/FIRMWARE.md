# Kompatibilitas firmware F455 <-> rsid_py

## Aturan intinya

Halaman PyPI `realsenseid` menyatakan: **pasang versi paket yang sama dengan versi firmware yang sedang berjalan di kamera**.
Jadi urutannya selalu: baca versi firmware kamera → pilih rilis SDK yang membawa firmware itu → pasang `rsid_py` dengan versi yang sama.

Tidak ada datasheet yang memuat tabel kompatibilitas ini. Sumbernya adalah catatan rilis di
https://github.com/realsenseai/RealSenseID/releases dan halaman https://pypi.org/project/realsenseid

## Tabel SDK (host) ↔ firmware yang dibundel

| Rilis SDK / rsid_py | Firmware | Catatan dari catatan rilis |
|---|---|---|
| **0.38.2** | 6.9.0.301 | Satu-satunya yang ada di PyPI. **Butuh lisensi** (firmware ≥ 5.7.0.301) agar pengenalan wajah dan anti-spoof jalan |
| 0.40.0 | 7.0.0.304 | Database lama perlu dikonversi |
| 0.40.10 | 7.5.0.303 | Upgrade **tidak menyimpan database**: Export dulu di rsid-viewer. Batas 1000 user |
| 0.40.11 | 7.5.0.310 | (firmware 7.5.0.308 dirilis terpisah) |
| 0.42.0 | 7.7.0.300 | Enroll mewajibkan wajah frontal |
| 0.45.0 | 7.9.1.300 | Setelah upgrade, atur ulang device config (struktur berubah) |
| **1.3.1** | **8.2.0.300** | **Langganan lisensi tidak diperlukan lagi** |
| 3.3.2 | tidak disebut di catatan rilis | Deteksi kompatibilitas firmware↔host diperbaiki; validasi saat update firmware; batas F450 1000 user |
| 3.6.1 (terbaru) | tidak disebut di catatan rilis | Menghapus `MatcherConfidenceLevel` dari konfigurasi |

Rilis yang lebih tua (0.1x) memakai firmware seri 1.x sampai 3.x; tidak relevan kalau unitmu baru.

## Cara mengecek firmware kamera

1. Tutup semua program lain yang memakai kamera (port COM hanya boleh dipegang satu program).
2. Buka **rsid-viewer** dan sambungkan ke kamera. Versi firmware tampil di informasi perangkat / menu update firmware.
   (Kalau tidak kelihatan di tampilan, cek log viewer saat connect.)
3. Catat angkanya, mis. `7.5.0.303`, lalu cari di tabel di atas.

## Dua jalan keluar

**A. Samakan rsid_py dengan firmware yang sudah ada di kamera (paling aman, data tidak tersentuh)**
- Firmware 6.9.0.301 → `pip install realsenseid==0.38.2` (ada wheel Windows untuk Python 3.10 sampai 3.13).
- Firmware lain → PyPI tidak punya wheel-nya. Build `rsid_py` dari tag rilis yang sesuai di GitHub
  (ikuti README bagian Python wrapper di tag itu).

**B. Ubah firmware kamera agar cocok dengan rsid_py yang sudah ada**
- Dilakukan lewat rsid-viewer (Update Firmware). **Export database dulu** (tombol Export di viewer): beberapa
  upgrade menghapus database kamera, artinya semua wajah harus didaftarkan ulang.
- Firmware 5.7.0.301 sampai 7.9.x butuh lisensi untuk pengenalan wajah. Firmware 8.2.0.300 (SDK 1.3.1) tidak.
  Jangan upgrade ke firmware seri 6.x kecuali sudah punya lisensi.

Rekomendasi: kalau unit boleh di-upgrade, tuju **SDK 1.3.1 + firmware 8.2.0.300** (tanpa lisensi), lalu build `rsid_py` dari tag `v1.3.1`.

## API berbeda antar versi

Contoh resmi PyPI untuk 0.38.2 memakai `rsid_py.FaceAuthenticator(PORT)` dan `f.authenticate(on_faces=..., on_result=...)`.
SDK yang lebih baru punya `discover_devices()` dan konstruktor `FaceAuthenticator(device_type, port)`.
`face_service/device.py` mencoba kedua bentuk. Untuk versi tanpa `discover_devices`, isi port manual di `.env`:

```
FACE_PORT_COM=COM9
```

(`FACE_PORT` yang tanpa `_COM` adalah port API lokal 8765, jangan tertukar.)

## Diagnosis

```powershell
python -m face_service.diagnose_device            # cari otomatis
python -m face_service.diagnose_device COM9       # paksa port
```

Mencetak versi `rsid_py`, isi modulnya, port COM, dan hasil tiap bentuk konstruktor. Kirim keluarannya kalau masih gagal.
