# face_service: login wajah + registrasi (F455)

Program terpisah yang berjalan di PC yang sama dengan OAMP (`main.py`). Tugasnya:

- **Anak sudah terdaftar** → F455 mengenali → disapa lewat TTS → `main.py` login otomatis.
- **Anak baru** → ditawari daftar (nama panggilan + kelas) → wajah direkam → langsung login.

```
[F455]──USB──► face_service ──HTTP 127.0.0.1:8765──► plugins/face_id ──► main.py (App_Input)
                    │
                    └──HTTP──► oamp-backend (Go)   login guru, buat peserta, ambil nama
```

Database wajah ada **di dalam kamera** (user_id = UID peserta). Server hanya menyimpan UID, nama panggilan, kelas.

## Yang baru dan yang berubah

| | Apa |
|---|---|
| Baru | `face_service/` (program ini), `plugins/face_id/` |
| Diubah | `main.py`: 6 blok hook kecil (diapit `# [PLUGINS-BEGIN/END]`, bisa dicabut), `plugins/plugins.json`, `plugins/install_hooks.py` |
| Backend | **Tidak wajib diubah.** Patch opsional (tabel `face_links`) ada di `backend_patch/` |

Hook baru di `main.py`: satu method `_face_poll` di `App_Input` yang memperlakukan UID dari wajah
persis seperti hasil scan QR (mengisi kolom UID lalu `_cek_uid()`), jadi seluruh alur verifikasi lama tetap dipakai.

## Pasang (Windows PowerShell, dari folder proyek)

face_service memakai environment **terpisah** dari OAMP (OAMP berat: torch, opencv, mediapipe; face_service ringan,
tetapi wajib Python 3.12 karena `rsid_py` dibuat untuk 3.12):

```powershell
py -3.12 -m venv face_venv
.\face_venv\Scripts\Activate.ps1
python -m pip install -r requirements_face.txt
Copy-Item D:\rsid_0.25.0\build\lib\Release\rsid_py.cp312-win_amd64.pyd .
Copy-Item D:\rsid_0.25.0\build\bin\Release\rsid.dll .
python -m face_service --check          # periksa semuanya sebelum dipakai
```

Pasang hook ke game (sekali saja, environment mana pun, hanya memakai pustaka standar):

```powershell
python plugins\install_hooks.py            # backup otomatis: *.py.bak_plugins
```

Tambahkan ke `.env` (file yang sama dengan `API_SERVER_URL`):

```
API_SERVER_URL=http://127.0.0.1:8080
FACE_USER=akun_guru_kiosk        # akun role "guru" yang PUNYA sekolah (UID otomatis butuh school_id)
FACE_PASS=passwordnya
FACE_USER_2=akun_guru_sekolah_kedua   # opsional: satu akun guru per sekolah (sampai _9)
FACE_PASS_2=passwordnya
# opsional
FACE_GRADES=4A,4B,5A,5B,6A,6B   # daftar pilihan kelas
FACE_ABSENCE_SECONDS=60          # anak harus pergi segini lama sebelum disapa lagi
FACE_COM=COM10                   # paksa port kamera (default: otomatis lewat discover_devices)
FACE_RSID_DIR=D:\rsid\bin       # folder lain tempat rsid_py*.pyd dan rsid.dll berada
FACE_UNKNOWN_STATUSES=Forbidden  # nama status "wajah tidak cocok" di build SDK-mu
FACE_AGE_BASE=6                  # usia = 6 + angka kelas (4A -> 10). 0 = jangan isi usia
FACE_REARM_DELAY=4               # jeda sebelum anak yang masih duduk dikenali lagi setelah game kembali ke layar input
FACE_AUTOSTART_SECONDS=3         # dipakai game: hitung mundur sebelum tes mulai (0 = manual)
```

`rsid_py` build 0.25.0: `discover_devices()` mengembalikan daftar string port (contoh `\\.\COM10`),
`FaceAuthenticator()` lalu `.connect(port)`. Tidak ada `SerialConfig`. `device.py` sudah memakai bentuk ini.

## Uji TANPA kamera dan TANPA backend asli

```powershell
python -m unittest face_service.tests.test_flow -v     # 15 tes alur (kamera & server tiruan)
```

Coba manual dengan server tiruan + kamera tiruan:

```powershell
python -m face_service.mock_backend                    # terminal 1  (login: guru / guru123, port 8080; data tersimpan di face_service/mock_db.json)
# .env:  API_SERVER_URL=http://127.0.0.1:8080  FACE_USER=guru  FACE_PASS=guru123
python -m face_service --fake                          # terminal 2  (jendela registrasi muncul)
python main.py                                         # terminal 3
```

Dengan `--fake`, anak "muncul di depan kamera" lewat:
`curl -X POST 127.0.0.1:8765/debug/face -d "{\"uid\":\"elio1\"}"` (dikenal) atau `-d "{\"unknown\":true}"` (wajah asing, ulangi 3x).

## Pemakaian harian

1. Nyalakan backend, lalu `python -m face_service` (jendela kecil muncul di kiri atas).
2. Jalankan `python main.py` seperti biasa.
3. Anak duduk 30–100 cm di depan F455. Terdaftar → masuk otomatis. Belum → form daftar muncul.

`python -m face_service -v` menampilkan status mentah dari kamera (berguna untuk setel perilaku).

## Aturan perilaku (bisa diubah)

| Pengaturan | Default | Arti |
|---|---|---|
| `absence_seconds` | 60 | Anak yang sama tidak disapa/login ulang selama masih di depan kamera |
| `unknown_hits` / `unknown_window` | 3 kali / 6 dtk | Wajah asing harus terdeteksi beberapa kali sebelum menawarkan daftar (menghindari salah picu) |
| `register_cooldown` | 45 dtk | Jeda sebelum menawarkan daftar lagi |
| `playing_ttl` | 600 dtk | Selama anak main (diberi tahu plugin), tidak ada sapaan/login baru |

Kalimat suara ada di `face_service/phrases.json` (tiap kunci boleh banyak variasi, dipilih acak).
`{nick}` diganti nama panggilan.

## Registrasi: urutan dan pengaman

1. Validasi nama (huruf/angka, 2–20 karakter) dan kelas.
2. Backend membuat peserta (`name`=nama panggilan, `grade`=kelas) → dapat UID, misalnya `elio1`.
3. F455 merekam wajah dengan `user_id = UID`.
4. Diperiksa: UID memang ada di kamera. (Opsional: catat `face_links` di server.)
5. Gagal di langkah mana pun → **rollback**: wajah dihapus dari kamera dan peserta dihapus dari server.
6. Wajah yang sudah pernah terdaftar ditolak kamera (duplikat), jadi satu anak tidak bisa punya dua UID.

## Yang BELUM teruji (jujur)

- **Kamera F455 asli lewat `face_service`.** Di perangkat pengguna sudah terbukti (lewat skrip uji terpisah): `discover_devices`,
  `connect(port)`, `query_user_ids`, `authenticate` (hasil `Success`). `RsidDevice` diuji otomatis terhadap `rsid_py` tiruan yang
  bentuk API-nya sama dengan `help()` milik pengguna. Belum terbukti di kamera asli: `authenticate_loop`, `enroll`, `remove_user`.
  Nama status "tidak dikenal" diasumsikan `Forbidden`. Kalau wajah asing tidak memicu form daftar,
  jalankan `python -m face_service --check` (menampilkan semua nama status) dan lihat log `status auth dari kamera: ...`,
  lalu isi `FACE_UNKNOWN_STATUSES` di `.env`.
- **Petunjuk posisi wajah saat enroll** ("dekatkan", "mundur") memakai pencocokan kata pada nama hint
  dari kamera; kata-kata hint aslinya perlu dicek.
- **Tampilan jendela** (customtkinter). Logikanya diuji dengan widget palsu, tapi tampilan visual belum dilihat.
- **Suara Indonesia.** `pyttsx3` memakai suara yang terpasang di Windows. Tanpa paket suara
  Bahasa Indonesia, pengucapan akan aneh (ada peringatan di log). Alternatifnya TTS lain
  (cukup ganti isi `tts.py`).
- **Patch Go** di `backend_patch/` belum dikompilasi.

## Keamanan dan privasi

- Data wajah hanya ada di kamera; server tidak menyimpan citra atau faceprint.
- API lokal hanya mendengarkan `127.0.0.1`.
- Akun guru di `.env` bisa membuat peserta; simpan file itu dengan aman.
- **Temuan di backend:** `DELETE /api/v1/participants/:id` **tidak memakai autentikasi** dan juga
  menghapus hasil tes peserta itu. Registrasi memakainya untuk rollback. Sebaiknya endpoint itu
  diberi `AuthRequired()`; klien sudah mengirim token sehingga tetap berfungsi.
- Wajah anak = data biometrik: siapkan persetujuan orang tua/sekolah. Untuk menghapus wajah anak
  dari kamera pakai `remove_user(uid)` (dari `rsid_py`) atau reset kamera.

## Masalah umum

| Gejala | Cek |
|---|---|
| "modul rsid_py tidak ditemukan" / "DLL load failed" | `.pyd` bernama `cp312` dan `rsid.dll` harus di folder proyek; jalankan dari `face_venv` (Python 3.12). `python -m face_service --check` menjelaskan penyebabnya |
| "Server OAMP tidak aktif di http://127.0.0.1:8080" (WinError 10061) | Server belum dinyalakan. Lihat `PANDUAN_PLUGIN.md` bagian Database |
| "F455 tidak ditemukan" | Kabel USB, port COM (kadang perlu `\\.\COM10` untuk COM ≥ 10) |
| Daftar gagal: "FACE_USER / FACE_PASS belum diisi" | Isi `.env`, restart `face_service` |
| Daftar gagal: "UID is required" | Akun yang dipakai bukan role guru/admin, atau tidak punya sekolah |
| Anak dikenal tapi `main.py` tidak login | `face_service` jalan? Log `main.py` menulis `[FACE]`. Isi `FACE_ID=off` di `.env` untuk mematikan fitur |
| Suara terdengar dobel/aneh | Pasang suara Indonesia di Windows, atau `FACE_TTS=none` |
