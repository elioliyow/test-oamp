# Panduan: OAMP + login wajah F455 (plugin face_id)

Panduan ini menjawab: apa saja yang dibutuhkan, bagaimana menyambungkan ke database, dan kenapa hasil jalannya
sebelumnya "Belum berhasil".

## 1. Jawaban singkat: apa yang salah?

**Cara pakai environment-mu sudah benar.** Memisahkan `oamp_venv` (game, berat) dan `face_venv` (kamera wajah, Python 3.12)
memang rancangan program ini. Dua program itu berbicara lewat HTTP lokal, jadi tidak perlu satu environment.

Pesan di jendela registrasi:

```
tidak bisa menghubungi server: HTTPConnectionPool(host='127.0.0.1', port=8080) ... [WinError 10061]
No connection could be made because the target machine actively refused it
```

artinya **tidak ada program yang berjalan di 127.0.0.1:8080**. Itu server OAMP (backend + database) dan memang belum
dinyalakan. Kamera dan `rsid_py` tidak bermasalah ("Kamera: terhubung").

Dua hal lain yang perlu kamu tahu:

1. Login wajah **butuh server**. Wajah hanya menghasilkan UID. `main.py` lalu memverifikasi UID itu ke server
   (`GET /api/v1/participants/uid/{uid}`). Jika `API_SERVER_URL` kosong (mode offline), verifikasi selalu gagal
   ("UID tidak ditemukan").
2. Di kode proyek "rewrite" ini, hook plugin lama **tidak pernah terpasang**, karena skripnya mencari kode di `main.py`
   monolit yang sudah tidak ada. Sekarang `plugins/install_hooks.py` menarget `ui/input_screen.py` dan `ui/game_screen.py`.

## 2. Gambaran sistem

```
                     (environment: face_venv, Python 3.12)
 [F455] --USB--> face_service  <---- HTTP 127.0.0.1:8765 ----  plugins/face_id  <-- main.py (oamp_venv)
                     |                                                                  |
                     +---------------- HTTP ke API_SERVER_URL ---------------------------+
                                              |
                                  Server OAMP (backend Go) ---> database PostgreSQL
```

| Data | Disimpan di mana |
|---|---|
| Wajah (faceprint) | **Di dalam kamera F455**, dengan `user_id` = UID peserta. Tidak pernah ke server |
| Peserta: UID, nama panggilan, kelas | Database server (lewat backend). Untuk uji lokal: `face_service/mock_db.json` |
| Hasil tes | Server (`/api/v1/game/submit`). Jika server mati: `results/*.json` |
| Cache nama | `face_service/cache.json` (hanya cadangan) |

Program Python **tidak pernah terhubung langsung ke PostgreSQL**. Semuanya lewat API server, jadi tidak ada password
database di sisi komputer kiosk.

## 3. Yang dibutuhkan (checklist)

- [ ] Kamera F455 terpasang, RSID Viewer **ditutup** saat memakai `face_service` (port serial hanya satu pemakai)
- [ ] Python 3.12 (64-bit) untuk `face_venv`; `oamp_venv` boleh versi lain yang cocok dengan `requirements.txt`
- [ ] Dua file hasil build SDK: `rsid_py.cp312-win_amd64.pyd` dan `rsid.dll`
- [ ] **Server OAMP yang jalan** (pilihan di bagian 5) dan akun guru yang punya sekolah (`FACE_USER` / `FACE_PASS`)
- [ ] File `.env` di folder proyek

## 4. Persiapan (sekali saja)

Semua dari folder proyek (`D:\oamp-2026-rewrite`).

**4a. Environment game (oamp_venv)**

```powershell
py -m venv oamp_venv
.\oamp_venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install sounddevice        # dipakai core/audio.py dan plugin voice, tidak ada di requirements.txt
Copy-Item .env.example .env              # lewati jika .env sudah ada
```

**4b. Environment wajah (face_venv)**

```powershell
py -3.12 -m venv face_venv
.\face_venv\Scripts\Activate.ps1
python -m pip install -r requirements_face.txt
```

Jangan pasang `requirements.txt` di `face_venv`.

**4c. Salin file rsid ke folder proyek (sejajar main.py)**

```powershell
Copy-Item D:\rsid_0.25.0\build\lib\Release\rsid_py.cp312-win_amd64.pyd .
Copy-Item D:\rsid_0.25.0\build\bin\Release\rsid.dll .
```

Nama `.pyd` harus mengandung `cp312`. Kalau kamu membuild ulang SDK, salin ulang kedua file.

**4d. Isi `.env`**

```
API_SERVER_URL=http://127.0.0.1:8080
FACE_USER=guru
FACE_PASS=guru123
```

`guru / guru123` adalah akun server tiruan (bagian 5, opsi A). Untuk server sungguhan, pakai akun guru milikmu. File `.env`
yang sama dibaca `main.py` dan `face_service`; baris `FACE_*` tidak mengganggu game. Jangan commit `.env` ke Git.

**4e. Pasang hook plugin ke game**

```powershell
python plugins\install_hooks.py --dry-run     # lihat dulu
python plugins\install_hooks.py               # pasang; backup: ui\*.py.bak_plugins
python plugins\install_hooks.py --status      # kedua file harus TERPASANG
```

Hanya memakai pustaka standar, jadi bisa dari environment mana pun. Kalau kamu memperbarui kode game dan skrip melapor
anchor tidak cocok, tidak ada file yang diubah; kirimkan pesannya. Untuk melepas: `python plugins\install_hooks.py --remove`.

**4f. Periksa semuanya**

```powershell
.\face_venv\Scripts\Activate.ps1
python -m face_service --check
```

Perintah ini tidak mengubah data. Ia memeriksa versi Python, paket, `rsid_py`, kamera, `.env`, server, dan login, lalu
menjelaskan apa yang harus diperbaiki. Selesaikan dari baris `[GAGAL]` paling atas.

## 5. Database: tiga pilihan

Pilih **satu**. Semuanya cukup mengubah `API_SERVER_URL`, `FACE_USER`, `FACE_PASS` di `.env`.

### Opsi A: server tiruan (paling mudah, untuk mencoba sekarang)

Server kecil bawaan proyek, tanpa Go dan tanpa PostgreSQL:

```powershell
python -m face_service.mock_backend
```

Tampil `Mock backend aktif di http://127.0.0.1:8080 (login: guru / guru123)`. Biarkan jendela ini terbuka.

- Peserta disimpan ke `face_service/mock_db.json`, jadi **tetap ada setelah server dimatikan**. Ini penting karena wajah
  tersimpan permanen di kamera.
- **Keterbatasan:** hasil tes yang dikirim game (`/game/submit`) diterima tetapi **tidak disimpan**. Mode kompetisi/turnamen
  tidak berfungsi. Cocok untuk mencoba login dan registrasi wajah, bukan untuk data sungguhan.
- `mock_db.json` berisi nama anak. Jangan di-commit.

### Opsi B: server OAMP yang sudah ada

`.env.example` menunjuk ke `https://api.brainblock.id`. Kalau itu server milik kalian dan kamu diberi akun guru yang punya
sekolah, isi `API_SERVER_URL`, `FACE_USER`, `FACE_PASS` sesuai akun itu. Perhatikan: **registrasi akan menulis peserta ke
database produksi**. Coba dulu dengan satu anak uji, dan minta izin pemilik server. UID dan nama anak ikut tersimpan di sana.

### Opsi C: menjalankan backend asli (TABDT-main) di komputer ini

Langkah lengkap dan sudah dicocokkan dengan kode ada di **`PANDUAN_SISTEM_LENGKAP.md`**. Ringkasnya:

1. Pasang Go dan PostgreSQL, buat database `oamp`.
2. Di `oamp-backend`: salin `.env.example` ke `.env`, isi `DB_PASSWORD` dan tambahkan `JWT_SECRET` (tidak ada di contoh, tapi wajib).
3. `go run ./cmd/api` **dari dalam folder oamp-backend**, lalu `go run ./cmd/createadmin`.
4. Tambahkan sekolah lewat SQL (tidak ada fitur pembuatnya), lalu buat akun **guru yang punya sekolah** lewat API.
5. Isi `API_SERVER_URL`, `FACE_USER`, `FACE_PASS` di `.env` game, lalu `python -m face_service --check`.

Mulai dari opsi A untuk memastikan sisi kamera beres, lalu pindah ke sini tanpa mengubah kode.

### Catatan: wajah di kamera dan peserta di server harus sinkron

Kamera mengenali wajah lalu mengeluarkan **UID**. UID itu harus ada di server. Konsekuensinya:

- Wajah yang kamu daftarkan lewat **RSID Viewer** (misalnya `elio`) **tidak punya peserta di server**. Saat dikenali,
  game menjawab "UID 'elio' tidak ditemukan". Hapus wajah uji itu dari kamera, atau daftarkan ulang lewat jendela
  registrasi `face_service` (UID dibuat server, misalnya `elio1`).
- Jika kamu menghapus `mock_db.json` atau database, wajah lama di kamera menjadi yatim. Hapus juga dari kamera:

```powershell
# HAPUS SEMUA wajah di kamera. RSID Viewer dan face_service harus ditutup.
python -c "import os; os.add_dll_directory(os.getcwd()); import rsid_py as r; a=r.FaceAuthenticator(); a.connect(r.discover_devices()[0]); print('sebelum:', a.query_user_ids()); a.remove_all_users(); a.disconnect()"
```

## 6. Menjalankan sehari-hari

Tiga jendela PowerShell, dari folder proyek, urutannya:

| # | Environment | Perintah | Fungsi |
|---|---|---|---|
| 1 | (apa saja) | `python -m face_service.mock_backend` atau nyalakan backend | server + database |
| 2 | face_venv | `.\run_face.bat` | kamera + jendela registrasi (sama dengan `python -m face_service`) |
| 3 | oamp_venv | `python main.py` | game |

### Alur terpadu: dari duduk di depan kamera sampai hasil tersimpan

Tujuannya: anak **tidak mengetik apa pun** di game. Identitasnya datang dari wajah.

```
anak duduk -> F455 mengenali wajah -> face_service mengeluarkan UID
   -> game mengambil nama/usia/jenis kelamin dari server -> form terisi sendiri
   -> hitung mundur 3 detik -> tes mulai -> hasil dikirim ke server atas nama UID itu
```

1. Anak duduk 30–100 cm di depan F455.
2. **Sudah terdaftar:** disapa lewat suara. Di layar game, kartu DATA PESERTA terisi (nama, usia, jenis kelamin) dan muncul
   tulisan hijau **"Halo, Budi! Tes dimulai dalam 3..."** lalu tes mulai sendiri. Tombol **"Bukan saya"** membatalkan
   (misalnya kalau kamera salah mengenali), setelah itu form manual bisa dipakai seperti biasa.
3. **Belum terdaftar:** setelah wajah asing terdeteksi beberapa kali, jendela registrasi menawarkan daftar. Isi nama
   panggilan, kelas, dan jenis kelamin (boleh "Lewati"), lalu wajah direkam. Begitu selesai, game langsung mengambil alih
   seperti langkah 2.
4. Selama anak bermain tidak ada sapaan atau login ulang (game memberi tahu `face_service` lewat plugin). Setelah tes selesai,
   hasil masuk ke server dengan UID anak tersebut dan muncul di frontend.

Tulisan status di kartu DATA PESERTA menunjukkan keadaannya:

| Tulisan | Artinya |
|---|---|
| "Login wajah aktif: duduk di depan kamera F455, atau isi data di atas." | face_service jalan, menunggu wajah |
| "Login wajah belum aktif (face_service belum jalan)..." | nyalakan `.\run_face.bat`; form manual tetap bisa dipakai |
| "Wajah dikenali, mengambil data..." | memeriksa UID ke server |
| "UID '...' tidak ada di server..." | wajah ada di kamera tapi pesertanya tidak ada di database (lihat bagian 5) |
| "Halo, Budi! Tes dimulai dalam N..." | login berhasil, hitung mundur |

**Usia dan jenis kelamin.** Hasil tes memakai usia untuk menghitung skor visuo-spasial, jadi usia tidak boleh kosong.
Karena pendaftaran wajah hanya menanyakan nama dan kelas, usia **diperkirakan dari kelas**: `usia = 6 + angka kelas`
(kelas 4A = 10 tahun). Ini perkiraan; ubah dasarnya dengan `FACE_AGE_BASE` di `.env` (misalnya 5), atau isi `0` untuk tidak
mengisi usia sama sekali. Peserta yang dibuat sebelum pembaruan ini, atau lewat situs web tanpa usia, punya usia 0:
game tetap jalan, tetapi menampilkan "(usia belum tercatat)" dan skor visuo-spasialnya tidak bermakna.

Pengaturan opsional di `.env` game:

| Variabel | Default | Fungsi |
|---|---|---|
| `FACE_AUTOSTART_SECONDS` | `3` | Hitung mundur sebelum tes mulai. `0` = tidak mulai otomatis, anak/guru menekan Mulai |
| `FACE_USER_2`, `FACE_PASS_2` | kosong | Akun guru untuk sekolah kedua (sampai `_9`). Menambah kotak "Sekolah mana?" di form registrasi; lihat `PANDUAN_SISTEM_LENGKAP.md` bagian 3g |
| `FACE_REARM_DELAY` | `4` | Detik jeda setelah layar input terbuka sebelum anak yang masih duduk dikenali lagi |
| `FACE_AGE_BASE` | `6` | Dasar perkiraan usia dari kelas. `0` = jangan isi usia |
| `FACE_ID` | `on` | `off` mematikan login wajah di game |

**Mode Kompetisi** tetap memakai alur bawaan: setelah wajah dikenali, game mengecek jadwal turnamen lalu menampilkan tombol
Duel/Turnamen. Tes **tidak** mulai otomatis di mode itu.

`.\run_face.bat --check` untuk pemeriksaan, `.\run_face.bat -v` untuk log detail dari kamera.

## 7. Masalah umum

| Gejala | Penyebab / solusi |
|---|---|
| Jendela registrasi: "Server OAMP tidak aktif di ..." (WinError 10061) | Server belum jalan atau URL salah. Nyalakan server (bagian 5), samakan `API_SERVER_URL` |
| "login gagal: FACE_USER / FACE_PASS ... salah" | Isi akun guru yang benar di `.env`, restart `face_service` |
| "UID is required" saat daftar | Akun bukan guru/admin, atau tidak punya sekolah |
| "modul rsid_py tidak ditemukan" | `.pyd` dan `rsid.dll` belum di folder proyek, atau dijalankan dari environment bukan Python 3.12 |
| "DLL load failed" | `rsid.dll` tidak di folder yang sama dengan `.pyd`, atau Python 32-bit |
| "gagal terhubung ke F455 ..." | RSID Viewer masih terbuka, atau kabel USB. Bisa paksa `FACE_COM=COM10` |
| Dikenali kamera tapi game bilang "UID '...' tidak ditemukan" | Wajah itu tidak punya peserta di server (lihat catatan sinkron di bagian 5) |
| Wajah asing tidak memicu form daftar | Nama status "tidak cocok" di build-mu mungkin bukan `Forbidden`. Lihat log `status auth dari kamera: ...` atau `--check`, lalu isi `FACE_UNKNOWN_STATUSES` di `.env` |
| Kamera mengenali dan menyapa, tetapi game tidak lanjut (terjadi setelah `face_service` dinyalakan ulang) | Bug nomor event: `face_service` mulai dari 0 lagi, sedangkan game masih mengingat nomor lama dan membuang event baru. Sudah diperbaiki di versi terbaru, tetapi **game juga harus dinyalakan ulang** supaya memakai plugin baru. Sampai saat itu, solusi sementara: restart `main.py` setiap kali `face_service` di-restart. Konsol game mencetak `>>> [FACE] face_service dijalankan ulang, nomor event di-reset` kalau perbaikan bekerja |
| Setelah bermain lalu kembali ke layar input, kamera tidak mengenali anak yang sama lagi | `face_service` menganggap anak yang terlihat terus sebagai "masih duduk" dan tidak menyapa ulang sebelum ia menghilang `FACE_ABSENCE_SECONDS` (60 detik). Sekarang game memberi tahu `face_service` setiap layar input terbuka, sehingga deteksi dibuka lagi setelah `FACE_REARM_DELAY` detik (4). Konsekuensinya: anak yang tetap duduk akan login dan tes mulai lagi otomatis; tekan "Bukan saya", atau isi `FACE_AUTOSTART_SECONDS=0` supaya harus menekan Mulai |
| Game tidak login otomatis | `python plugins\install_hooks.py --status` harus TERPASANG; `face_service` harus jalan; `FACE_ID=off` tidak boleh ada di `.env`. Konsol game mencetak `>>> [FACE] ...` |
| Suara aneh / dobel | Pasang suara Bahasa Indonesia di Windows, atau `FACE_TTS=none` |
| `ModuleNotFoundError: sounddevice` di game | `pip install sounddevice` di oamp_venv |

## 8. Privasi

Wajah anak adalah data biometrik. Siapkan persetujuan orang tua/sekolah. Wajah hanya ada di kamera; server menyimpan UID,
nama panggilan, dan kelas. Akun guru di `.env` bisa membuat peserta, jadi simpan file itu dengan aman.

## 9. Apa yang sudah dan belum diuji

**Sudah diuji (di lingkungan pembuatan, tanpa kamera):**
- 24 tes otomatis lulus (`python -m unittest face_service.tests.test_flow -v`). Termasuk `RsidDevice` terhadap `rsid_py`
  tiruan yang bentuknya sama dengan `help(rsid_py.FaceAuthenticator)` milikmu: `connect(port)` tanpa `SerialConfig`,
  `authenticate_loop`, `enroll(user_id=...)`, `query_user_ids`, `remove_user`, port `COM10` ke atas.
- Pemasang hook pada salinan proyek: terpasang, dua kali pasang tidak menggandakan, kode hasil edit lolos kompilasi,
  `--remove` mengembalikan file identik dengan aslinya.
- Server tiruan menyimpan data lintas restart; pesan error server mati dan password salah.

**Belum diuji:**
- Kamera F455 asli lewat `face_service` untuk `authenticate_loop`, `enroll`, dan `remove_user`. (Yang sudah terbukti di
  kamera-mu: `discover_devices`, `connect`, `query_user_ids`, `authenticate`.)
- Nama status "wajah tidak cocok" (diasumsikan `Forbidden`) dan kata hint posisi wajah.
- Tampilan jendela registrasi dan jalannya hook di jendela game (hanya diuji kompilasi dan logikanya).
- Server OAMP sungguhan (Go/PostgreSQL) dan patch Go di `backend_patch/`.
