# Plugin OAMP (plug and play)

Plugin yang tersedia: **voice** (suara wav) dan **face_id** (jembatan ke `face_service`, login wajah F455; lihat `face_service/README.md` dan `PANDUAN_PLUGIN.md`).

`face_id` hanya memakai pustaka standar Python dan berbicara ke `face_service` lewat HTTP lokal (127.0.0.1:8765). Karena itu OAMP (oamp_venv) dan face_service (face_venv) boleh berada di environment berbeda.

Tahap 1: **suara** dari file wav di `AUDIO/`. Tidak mengubah logika game.

## Pasang (sekali saja)

1. Salin folder `plugins/` ke folder proyek, sejajar dengan `main.py`:

   ```
   oamp-2026-main/
   ├── main.py
   ├── AUDIO/
   └── plugins/      <- folder ini
   ```

2. Uji dulu tanpa game dan tanpa kamera:

   ```
   python plugins/simulate_events.py          # hanya mencetak file yang akan diputar
   python plugins/simulate_events.py --real   # benar-benar bersuara
   ```

3. Pasang hook (otomatis membuat backup `*.py.bak_plugins`):

   ```
   python plugins/install_hooks.py --dry-run   # lihat dulu apa yang akan dipasang
   python plugins/install_hooks.py
   ```

   Di struktur "rewrite", `main.py` hanya orkestrator, jadi hook dipasang di `ui/game_screen.py`
   (event suara dan status "sedang main") dan `ui/input_screen.py` (login otomatis dari wajah: status di kartu DATA PESERTA, form terisi dari server, hitung mundur lalu tes mulai tanpa mengetik, tombol "Bukan saya").
   Versi lama skrip ini menarget `main.py` monolit dan tidak pernah terpasang di struktur ini.

4. Jalankan game seperti biasa (`python main.py` atau `run_oamp.sh`).

## Yang terjadi saat bermain

| Kejadian | Suara |
|---|---|
| Level selesai (1 sampai 7) | Salah satu pujian, dengan peluang 70% supaya tidak setiap kali |
| Level dilewati / menyerah | `jangan_menyerah` |
| Tes selesai | `selesai` (memotong suara lain) |
| Mode kompetisi | Hanya `selesai` |

Nama file dipilih dari namanya. **Dengarkan dulu semua wav** untuk memastikan isinya sesuai.

## Mengubah perilaku

Edit `plugins/voice/voice.json` (tidak perlu menyentuh kode):

- `modes`: event mana yang bersuara di tiap mode
- `rules`: file wav apa untuk event apa. `play` boleh beberapa file (dipilih acak). `chance` = peluang bersuara. `priority` 2 memotong yang sedang bicara.
- `"enabled": true` pada aturan `next_level` untuk memakai `lanjut_lvl2..8` (default mati karena bisa bertabrakan dengan pujian)
- `volume`, `min_gap_seconds` (jeda minimal antar suara)

## Mematikan

- Sementara: tambahkan `PLUGINS=off` di `.env`
- Cabut hook: `python plugins/install_hooks.py --remove` (file kembali identik dengan aslinya)
- Hapus folder `plugins/` juga aman: `main.py` tetap jalan

## Cek status hook

```
python plugins/install_hooks.py --status
```

## Kalau tidak ada suara

- Jalankan `simulate_events.py --real`. Kalau tidak bersuara, masalahnya di perangkat audio, bukan di game.
- Lihat konsol: baris `>>> [VOICE]` menunjukkan file yang dicari dan error-nya.
- Pastikan `sounddevice` dan `soundfile` terpasang di environment OAMP (`pip install sounddevice` jika belum; `requirements.txt` hanya memuat `soundfile`).

## Menambah plugin baru nanti

1. Buat folder `plugins/nama/` dengan `__init__.py` berisi `create(base)` yang mengembalikan objek ber-method `handle(event, data)`.
2. Daftarkan di `plugins/plugins.json`: `{"enabled": ["voice", "nama"]}`.

Perintah `python plugins/install_hooks.py` juga memperbarui hook ke versi terbaru. Jika ada anchor yang tidak cocok
(kode game berubah), skrip berhenti tanpa mengubah file apa pun.

Event yang tersedia: `level_start`, `level_complete`, `test_finished`, `retry`
(data: `level`, `time_sec`, `nick`, `uid`, `mode`, `times`).
