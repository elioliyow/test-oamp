# Rangkuman Lengkap: OAMP + Kamera Wajah F455 + Server TABDT

Dokumen ini merangkum **semua yang sudah dikerjakan** dan **semua langkah dari nol** sampai sistemmu jalan sebagai satu kesatuan.
Bahasanya dibuat sederhana. Kalau ada istilah asing, ada penjelasannya di tempat.

Path yang dipakai sebagai contoh (ganti sesuai komputermu):

| Apa | Lokasi contoh |
|---|---|
| Game OAMP + face_service | `D:\oamp-2026-rewrite` |
| Server TABDT (backend + frontend) | `D:\TABDT-main` |
| Hasil build SDK kamera | `D:\rsid_0.25.0\build` |

---

## Daftar isi

1. [Gambaran besar dalam satu halaman](#1-gambaran-besar-dalam-satu-halaman)
2. [Rangkuman perubahan yang sudah dilakukan](#2-rangkuman-perubahan-yang-sudah-dilakukan)
3. [Alat yang harus terpasang](#3-alat-yang-harus-terpasang)
4. [BAGIAN A: Server TABDT (database, backend, frontend)](#4-bagian-a-server-tabdt)
5. [BAGIAN B: Game OAMP](#5-bagian-b-game-oamp)
6. [BAGIAN C: Kamera wajah (face_venv)](#6-bagian-c-kamera-wajah-face_venv)
7. [BAGIAN D: Pasang perbaikan dan hook](#7-bagian-d-pasang-perbaikan-dan-hook)
8. [Menjalankan sehari-hari](#8-menjalankan-sehari-hari)
9. [Pengaturan yang bisa diubah](#9-pengaturan-yang-bisa-diubah)
10. [Semua masalah yang pernah muncul dan solusinya](#10-semua-masalah-yang-pernah-muncul-dan-solusinya)
11. [Contekan perintah](#11-contekan-perintah)
12. [Keamanan dan privasi](#12-keamanan-dan-privasi)
13. [Yang sudah dan belum diuji](#13-yang-sudah-dan-belum-diuji)

---

## 1. Gambaran besar dalam satu halaman

Sistemmu terdiri dari **lima program** yang berjalan bersamaan. Anggap seperti sebuah sekolah kecil:

| # | Program | Perumpamaan | Tugasnya |
|---|---|---|---|
| 1 | **PostgreSQL** | Lemari arsip | Menyimpan semua data: peserta, sekolah, akun, hasil tes |
| 2 | **Backend TABDT** (`oamp-backend`) | Petugas arsip | Satu-satunya yang boleh membuka lemari. Semua program lain "menitip pesan" ke petugas ini lewat internet lokal (HTTP) |
| 3 | **face_service** | Petugas pintu | Mengurus kamera F455: mengenali wajah, menyapa, mendaftarkan anak baru |
| 4 | **Game OAMP** (`main.py`) | Ruang tes | Tes Block Design. Mengambil data anak dari petugas arsip, lalu menyimpan hasilnya |
| 5 | **Frontend TABDT** (opsional) | Papan pengumuman untuk guru | Situs web untuk melihat data, mengelola akun, laporan |

Aliran datanya:

```
Kamera F455 --USB--> face_service ----(HTTP lokal, port 8765)----> Game OAMP
                          |                                            |
                          +----------> Backend TABDT <-----------------+
                                       (port 8080)  <---- Frontend (browser, port 5173)
                                            |
                                       PostgreSQL
```

**Aturan emas:** program Python **tidak pernah** langsung menyentuh database. Semuanya lewat backend.

### Di mana data disimpan

| Data | Disimpan di |
|---|---|
| **Wajah anak** (data biometrik) | **Di dalam kamera F455**. Tidak pernah dikirim ke server |
| Nama, kelas, usia, jenis kelamin, UID | Database PostgreSQL (lewat backend) |
| Hasil tes | Database (lewat `POST /game/submit`). Kalau server mati: file `results/*.json` |
| Pengaturan | File `.env` (ada tiga: backend, game, frontend) |

**UID** = kode unik anak, dibuat otomatis oleh server dari nama panggilan (contoh: `budi1`). Wajah di kamera diberi nama sama dengan UID-nya. Itulah penghubung kamera dan database.

---

## 2. Rangkuman perubahan yang sudah dilakukan

### 2.1 Kondisi awal

Folder `oamp-2026-rewrite` yang kamu unduh adalah game OAMP versi "rewrite". Di dalamnya sudah ada `face_service`, `plugins`,
dan `backend_patch`, tetapi **belum berfungsi** di komputermu karena beberapa hal yang kita temukan satu per satu.

### 2.2 Masalah yang ditemukan dan perbaikannya

| # | Masalah | Penyebab | Perbaikan |
|---|---|---|---|
| 1 | `rsid_py` tidak ada | SDK dulu dibuild tanpa wrapper Python | Dibuild ulang dengan `-DRSID_PY=ON`, pybind11 diganti ke 2.13.6 (yang bawaan terlalu tua untuk Python 3.12). Rinciannya ada di PPT tutorial |
| 2 | Kode kamera salah nama | Kode memakai `SerialConfig`, padahal di SDK 0.25.0 cukup `connect("COM10")` | `device.py` ditulis ulang sesuai API aslimu |
| 3 | Kamera tidak ditemukan / error tidak jelas | Pesan error terlalu teknis | Pesan error sekarang berisi petunjuk ("taruh `.pyd` dan `rsid.dll` di folder proyek", dst.) |
| 4 | Jendela registrasi: "tidak bisa menghubungi server" | Server TABDT belum dinyalakan | Pesan baru: "Server OAMP tidak aktif di ... nyalakan backend-nya" |
| 5 | Login wajah tidak pernah masuk ke game | Skrip pemasang hook mencari kode di `main.py` versi lama, padahal versi rewrite memecahnya ke `ui/` | `install_hooks.py` ditulis ulang untuk `ui/input_screen.py` dan `ui/game_screen.py` |
| 6 | Wajah dikenali tapi game tidak ada reaksi | Layar input versi rewrite **menyembunyikan** bagian UID dan tombol Mulai **menghapus** UID | Hook baru: tulisan status, form terisi otomatis, hitung mundur 3 detik, mulai otomatis, tombol "Bukan saya" |
| 7 | Hasil tes tidak punya usia yang benar | Pendaftaran wajah hanya tanya nama dan kelas | Usia diperkirakan dari kelas (kelas 4 = 10 tahun), jenis kelamin boleh dipilih |
| 8 | `face_service` di-restart, kamera menyapa tapi game tidak lanjut | Nomor urut event di `face_service` mulai dari 0 lagi, game masih ingat nomor lama dan membuangnya | Ditambah penanda "nyala ke berapa"; game otomatis reset ingatannya |
| 9 | Setelah main, kamera tidak mengenali anak yang sama lagi | Anak yang terlihat terus dianggap "masih duduk" selama 60 detik | Game memberi tahu `face_service` setiap layar input terbuka, deteksi dibuka lagi setelah 4 detik |
| 10 | `FACE_USER` salah padahal `.env` benar | Variabel lama di terminal mengalahkan `.env` | `face_service` sekarang memakai `.env` (sama seperti game) |
| 11 | Backend TABDT berhenti: `constraint "uni_participants_uid" does not exist` | Dua cara pembuat tabel (SQL dan GORM) memberi nama berbeda pada satu batasan | Hapus batasan lama satu kali lewat SQL |
| 13 | Sekolah tidak bisa dipilih saat registrasi | Backend menentukan sekolah dari akun guru yang login, bukan dari isi form | Satu akun guru per sekolah (`FACE_USER_2`, ...); form memakai akun sekolah yang dipilih |
| 12 | `JWT_SECRET` tidak ada di `.env.example` | Kode memakainya, contoh `.env` lupa memuatnya | Ditambahkan manual (lihat bagian 4.4) |

### 2.3 File yang diubah atau ditambahkan (di `oamp-face-fix.zip`)

| File | Status | Isi |
|---|---|---|
| `face_service/device.py` | diubah | Koneksi kamera F455 lewat `rsid_py` build 0.25.0 |
| `face_service/backend.py` | diubah | Pesan error jelas; kirim usia dan jenis kelamin saat mendaftar |
| `face_service/core.py` | diubah | Usia dari kelas; penanda nyala; re-arm setelah main |
| `face_service/config.py` | diubah | `.env` menang atas variabel terminal; `FACE_AGE_BASE`, `FACE_REARM_DELAY` |
| `face_service/ui.py` | diubah | Pilihan jenis kelamin di form registrasi |
| `face_service/local_api.py` | diubah | Mengirim penanda nyala; menerima perintah re-arm |
| `face_service/mock_backend.py` | diubah | Server tiruan: data tersimpan ke `mock_db.json` |
| `face_service/check.py` | **baru** | Perintah `--check` (pemeriksaan otomatis, termasuk tiap akun sekolah) |
| `face_service/schools.py` | **baru** | Daftar sekolah dari akun guru; pendaftaran lewat akun sekolah yang dipilih |
| `face_service/__main__.py` | diubah | Menambah opsi `--check` |
| `face_service/tests/` | diubah + baru | 50 tes otomatis |
| `plugins/install_hooks.py` | diubah | Pemasang hook untuk struktur rewrite |
| `plugins/face_id/__init__.py` | diubah | Status online, reset otomatis, sinyal mulai/menunggu |
| `requirements_face.txt` | diubah | Daftar pustaka `face_venv` yang lengkap |
| `run_face.bat` | **baru** | Menyalakan `face_service` dengan satu klik |
| `PANDUAN_PLUGIN.md`, `PANDUAN_SISTEM_LENGKAP.md`, `backend_patch/PATCH.md`, README | diubah/baru | Dokumentasi |

File di folder **game lain** (`ui/game_screen.py`, `ui/input_screen.py`) tidak diganti dari zip. Keduanya diubah oleh `install_hooks.py`
dengan backup otomatis (`*.bak_plugins`) dan bisa dikembalikan persis seperti aslinya (`--remove`).

---

## 3. Alat yang harus terpasang

Pasang sekali. Setelah memasang apa pun, **tutup dan buka lagi PowerShell** supaya perintahnya dikenali.

| Alat | Untuk apa | Cek di PowerShell |
|---|---|---|
| **Python** (versi yang cocok dengan `requirements.txt`, yang sekarang kamu pakai) | Game OAMP | `python --version` |
| **Python 3.12 (64-bit)** | `face_service`. Harus 3.12 karena `rsid_py` dibuild untuk 3.12 | `py -3.12 --version` |
| **Go** (`go.mod` meminta 1.26) | Menjalankan backend | `go version` |
| **PostgreSQL** | Database | `psql --version` |
| **Node.js 18+** | Hanya untuk frontend (opsional) | `node -v` |
| **Visual Studio Code** | Mengedit file (opsional tapi enak) | |
| **Dua file kamera** `rsid_py.cp312-win_amd64.pyd` dan `rsid.dll` | Menyambung Python ke kamera | lihat bagian 6 |

Satu pengaturan Windows agar skrip venv bisa jalan (sekali saja):

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

> **Catatan PowerShell:** kalau menulis `-DNAMA=3.5` atau nilai berisi titik tanpa kutip, PowerShell bisa memotongnya. Bungkus seluruh argumen dengan
> tanda kutip tunggal. Ini sempat jadi masalah saat membuild SDK.

---

## 4. BAGIAN A: Server TABDT

Ini bagian paling panjang dan **harus selesai dulu**, karena registrasi dan login wajah bergantung padanya.

### 4.1 Apa saja yang ada di TABDT

Folder `TABDT-main` berisi dua proyek.

**`oamp-backend`** (program Go, "petugas arsip"):

| Folder/file | Isi |
|---|---|
| `cmd/api` | Program server utama |
| `cmd/createadmin` | Program kecil untuk membuat akun admin pertama |
| `internal/controller` | Logika tiap fitur (auth, peserta, sekolah, hasil tes, ekspor, room duel, turnamen, pembayaran, analisis AI, sinkronisasi) |
| `internal/route` | Daftar alamat API |
| `internal/model`, `internal/dto` | Bentuk data |
| `internal/middleware`, `internal/auth` | Pemeriksa login dan pembuat token |
| `internal/websocket`, `internal/sync` | Fitur duel real-time dan sinkronisasi ke cloud |
| `migrations/` | Empat skrip SQL pembuat tabel (skema awal, akun, kode sekolah, waktu tiap tugas) |
| `pkg/llm`, `pkg/response` | Penghubung ke AI (OpenAI, Gemini, Claude, MiniMax) dan format jawaban |
| `.env.example`, `.env.docker` | Contoh pengaturan |
| `Dockerfile`, `API.md`, `README.md` | Docker dan dokumentasi |

**Tabel database** yang dibuat (dari file migrasi): `participants` (peserta), `schools` (sekolah), `users` (akun login), `game_sessions`,
`game_results` (hasil tes), `rooms` dan `player_states` (duel), `tournaments`, `tournament_players`, `tournament_matches` (turnamen), `event_batches` (gelombang acara).

**Fitur backend** (dari daftar alamat API): login dan akun, profil, sekolah, peserta, papan peringkat, ekspor (Excel, PDF, CSV, rapor, kirim Telegram),
batch acara, pembayaran Midtrans, penyimpanan hasil tes, room duel, turnamen, analisis AI per peserta, dan sinkronisasi ke cloud.

**`oamp-frontend`** (situs web React): halaman Login, Register, Dashboard, Participants, Schools, User, Analytics, Export, Tournaments,
Pendaftaran, Admin, dan lainnya (dari nama file halaman). Login lewat browser di `http://localhost:5173`.

**Tiga jenis akun:**

| Role | Fungsi | Punya sekolah? |
|---|---|---|
| `admin` | Mengelola semua sekolah dan akun | **Tidak** |
| `guru` | Mendaftarkan anak, UID dibuat otomatis | **Harus punya** |
| `orang_tua` | Melihat data anaknya | Punya |

Akun untuk kamera (`kiosk`) harus **role `guru` yang punya sekolah**. Akun `admin` tidak bisa karena server menolak membuat UID otomatis untuk akun tanpa sekolah.

### 4.2 Pasang PostgreSQL dan buat database

1. Jalankan installer PostgreSQL, klik Next. Saat diminta **password untuk user `postgres`**, buat password sederhana
   **tanpa simbol** (huruf dan angka saja, contoh `oamp12345`). Simbol seperti `@ # / : %` merusak alamat koneksi backend. **Catat passwordnya.** Port biarkan `5432`.
2. Cek layanan database menyala (biasanya otomatis):

```powershell
Get-Service *postgres*
```

Kolom `Status` harus `Running`. Kalau `Stopped`, nyalakan (PowerShell sebagai administrator, ganti nama sesuai hasil perintah di atas):

```powershell
Start-Service postgresql-x64-17
```

3. Buat database kosong bernama `oamp` (ganti `17` dengan versimu). Ini membuat "lemari kosong"; tabelnya dibuat backend sendiri nanti:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE DATABASE oamp;"
```

Ketik password tadi (saat mengetik tidak terlihat, itu normal). Berhasil kalau muncul `CREATE DATABASE`.

*Alternatif jika kamu punya Docker (tanpa memasang PostgreSQL):*

```powershell
docker run --name oamp-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=oamp -p 5432:5432 -d postgres:16
```

Dengan cara ini database `oamp` langsung ada dan `DB_PASSWORD=postgres`. Nyalakan lagi sesudah restart dengan `docker start oamp-db`.

### 4.3 Buat file `.env` backend

Backend hanya membaca file bernama **`.env`**, bukan `.env.example`. Jadi salin dulu:

```powershell
cd D:\TABDT-main\oamp-backend
Copy-Item .env.example .env
notepad .env
```

### 4.4 Isi `.env` backend, termasuk "token" (`JWT_SECRET`)

**Apa itu token dan JWT_SECRET?** Saat kamu login, server memberi **token**: semacam tiket masuk bertanda tangan yang berlaku 24 jam. Setiap
permintaan berikutnya cukup menunjukkan tiket itu. **`JWT_SECRET`** adalah tinta rahasia untuk menandatangani tiket. Kalau tinta ini tidak diisi
atau mudah ditebak, orang lain bisa memalsukan tiket. Variabel ini dipakai kode tetapi **tidak ada di `.env.example`**, jadi harus ditambah sendiri.

Buat nilai acak panjang:

```powershell
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)
```

Salin hasilnya. Lalu di `.env` backend, ubah **dua hal**:

| Baris | Isi |
|---|---|
| `DB_PASSWORD=` | password PostgreSQL yang kamu buat tadi (tulis langsung, tanpa kutip dan tanpa spasi di sekitar `=`) |
| `JWT_SECRET=` | **tambahkan baris baru** di paling bawah, isi dengan teks acak tadi |

Yang boleh dibiarkan: `DB_HOST=localhost`, `DB_USER=postgres`, `DB_NAME=oamp`, `DB_PORT=5432`, `PORT=8080`, `CORS_ORIGINS=*`.
Baris `AI_*`, `MIDTRANS_*`, `TELEGRAM_*`, `CLOUD_SYNC_*` biarkan contoh; akibatnya hanya fitur analisis AI, pembayaran, notifikasi Telegram, dan sinkronisasi
cloud yang belum aktif. Login wajah tidak bergantung padanya.

Cek tanpa menampilkan rahasia:

```powershell
Get-Content .env | Select-String "^DB_|^PORT|^JWT_SECRET" | ForEach-Object { ($_ -replace '(PASSWORD|SECRET)=.+','$1=(terisi)') }
```

### 4.5 Jalankan backend pertama kali

**Harus dari dalam folder `oamp-backend`**, karena folder `migrations` dibaca lewat alamat relatif:

```powershell
cd D:\TABDT-main\oamp-backend
go run ./cmd/api
```

Pertama kali Go mengunduh pustaka (beberapa menit). Berhasil kalau akhirnya muncul:

```
Schema migrations applied successfully
Database Connected and Migrated successfully
Server starting on :8080
```

**Kalau muncul error `constraint "uni_participants_uid" ... does not exist`** (terjadi padamu): dua cara pembuat tabel saling bertabrakan.
SQL menamai batasan `participants_uid_key`, sedangkan kode Go mencari `uni_participants_uid`. Hapus batasan lama **satu kali saja**
(GORM lalu membuat indeks unik pengganti, jadi UID tetap tidak bisa kembar):

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d oamp -c "ALTER TABLE participants DROP CONSTRAINT participants_uid_key;"
```

Lalu jalankan `go run ./cmd/api` lagi. **Jangan** mengisi `DISABLE_AUTO_MIGRATE=true` sebagai jalan pintas: kolom `school_id` di tabel
`participants` hanya dibuat oleh langkah itu, tanpanya pendaftaran peserta gagal.

Biarkan jendela ini terbuka (server hidup selama jendela terbuka). Di jendela PowerShell **lain**, tes:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health
```

Harus tampil `database: connected`.

### 4.6 Buat akun admin, sekolah, dan akun kiosk

Lakukan di jendela PowerShell kedua. Backend harus tetap menyala.

**a. Akun admin** (username `admin`, password awal `admin123`, tertulis tetap di kode, jadi **ganti** nanti lewat halaman profil frontend):

```powershell
cd D:\TABDT-main\oamp-backend
go run ./cmd/createadmin
```

**b. Sekolah.** Backend tidak punya fitur membuat sekolah, jadi lewat SQL. Kode maksimal 10 karakter dan harus unik:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d oamp -c "INSERT INTO schools (name, code) VALUES ('Sekolah Uji', 'SU');"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d oamp -c "SELECT id, name, code FROM schools;"
```

Catat angka `id` sekolah (biasanya `1`).

**c. Akun guru untuk kamera.** Ganti `school_id` kalau `id` sekolahmu bukan 1, dan ganti passwordnya (minimal 6 karakter):

```powershell
$body = @{ name="Kiosk Wajah"; username="kiosk"; password="GantiPasswordIni1"; role="guru"; school_id=1 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/registerParticipant -ContentType 'application/json' -Body $body
```

Berhasil kalau hasilnya berisi `token` dan `user` dengan `role: guru`. Cek login:

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/login -ContentType 'application/json' -Body '{"username":"kiosk","password":"GantiPasswordIni1"}'
$login.user
```

### 4.6b Dua sekolah: pilihan sekolah di form registrasi

Di backend OAMP, **sekolah sebuah peserta ditentukan oleh akun guru yang membuatnya**, bukan oleh isi form. Backend mengambil `school_id`
dari token login dan mengabaikan yang lain, dan akun `admin` tidak punya sekolah sehingga tidak bisa dipakai memilih. Karena itu cara memilih
sekolah yang aman adalah **satu akun guru per sekolah**, dan form registrasi memakai akun sekolah yang dipilih.

Backend sudah menyiapkan dua sekolah (dari file migrasi): **SDIT Al Uswah Surabaya** (kode `IT`) dan **SDN Menur Pumpungan IV** (kode `SM`).
Database barumu hanya punya sekolah yang kamu tambahkan sendiri, jadi samakan dulu (ganti `18` dengan versi PostgreSQL-mu):

```powershell
$psql = "C:\Program Files\PostgreSQL\18\bin\psql.exe"
& $psql -U postgres -d oamp -c "SELECT id, name, code FROM schools ORDER BY id;"
```

Kalau yang ada hanya sekolah uji (`id 1`, misalnya "Sekolah Uji"), ubah menjadi sekolah pertama lalu tambah yang kedua:

```powershell
& $psql -U postgres -d oamp -c "UPDATE schools SET name='SDIT Al Uswah Surabaya', code='IT' WHERE id=1;"
& $psql -U postgres -d oamp -c "INSERT INTO schools (name, code) VALUES ('SDN Menur Pumpungan IV', 'SM');"
& $psql -U postgres -d oamp -c "SELECT id, name, code FROM schools ORDER BY id;"
```

Sekolah kedua harus mendapat `id = 2`. Backend memakai nomor dua digit untuk UID sekolah itu (`sari01`), sedangkan sekolah lain memakai nomor biasa (`budi1`).
Peserta lama (yang dibuat lewat akun `kiosk`) tetap berada di sekolah 1.

Buat akun guru untuk sekolah kedua (akun `kiosk` yang sudah ada tetap untuk sekolah 1):

```powershell
$body = @{ name="Kiosk Menur"; username="kiosk_menur"; password="PasswordKuat2"; role="guru"; school_id=2 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/registerParticipant -ContentType 'application/json' -Body $body
```

Lalu di `D:\oamp-2026-rewrite\.env` isi **dua akun** (akun kedua memakai akhiran `_2`, boleh sampai `_9`):

```
FACE_USER=kiosk
FACE_PASS=PasswordKuat1
FACE_USER_2=kiosk_menur
FACE_PASS_2=PasswordKuat2
```

Nama dan id sekolah **tidak** ditulis di `.env`; dibaca dari server saat akun login. Restart `run_face.bat`, lalu periksa:

```powershell
python -m face_service --check
```

Harus tampil satu baris `[OK] sekolah '...' (id N): akun guru bisa login` untuk tiap sekolah. Di form registrasi muncul kotak
**"Sekolah mana?"** di paling atas (hanya kalau ada dua sekolah atau lebih; satu sekolah tampilannya tidak berubah). Peserta yang didaftarkan
tersimpan di sekolah yang dipilih. Buktikan lewat database:

```powershell
& $psql -U postgres -d oamp -c "SELECT uid, name, school_id FROM participants ORDER BY id;"
```

Kalau salah satu akun gagal login, sekolahnya tidak muncul di pilihan dan form menampilkan peringatan kecil ("Ada akun sekolah lain yang gagal login").

### 4.7 Frontend (opsional)

```powershell
cd D:\TABDT-main\oamp-frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Buka `http://localhost:5173` dan login dengan `admin` atau `kiosk`.

| Variabel `.env` frontend | Isi |
|---|---|
| `VITE_API_URL` | `http://localhost:8080/api/v1` (sudah benar kalau backend di komputer yang sama) |
| `VITE_ADMIN_PIN` | PIN mode admin. Contoh bawaan `7890`, **ganti** |
| `VITE_MIDTRANS_CLIENT_KEY` | Hanya untuk pembayaran, boleh dibiarkan |

Setelah mengubah `.env` frontend, hentikan (`Ctrl+C`) lalu jalankan lagi `npm run dev`.

### 4.8 Menyalakan dan mematikan server sehari-hari

**Menyalakan** (urutan wajib: database, lalu backend):

1. Database: biasanya sudah `Running` sendiri. Cek `Get-Service *postgres*` (Docker: `docker start oamp-db`).
2. Backend:

```powershell
cd D:\TABDT-main\oamp-backend
go run ./cmd/api
```

3. Cek: `Invoke-RestMethod http://127.0.0.1:8080/health`.

**Supaya tidak ikut mati bila VS Code ditutup**, jalankan di jendela PowerShell sendiri:

```powershell
Start-Process powershell -ArgumentList '-NoExit','-Command','cd D:\TABDT-main\oamp-backend; go run ./cmd/api'
```

**Satu klik:** simpan teks ini sebagai `D:\TABDT-main\start_server.bat` (di Notepad pilih "Save as type: All files"):

```bat
@echo off
cd /d D:\TABDT-main\oamp-backend
echo Menyalakan server OAMP... (tutup jendela ini untuk mematikan)
go run ./cmd/api
pause
```

**Mematikan:** `Ctrl+C` di jendela backend. Data tidak hilang, tersimpan di database.
Menutup VS Code yang menjalankan backend ikut mematikan server.

---

## 5. BAGIAN B: Game OAMP

### 5.1 Environment game (`oamp_venv`)

"Venv" adalah folder berisi Python dan pustaka khusus untuk satu proyek, supaya tidak bentrok dengan proyek lain.

```powershell
cd D:\oamp-2026-rewrite
py -m venv oamp_venv
.\oamp_venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install sounddevice
```

Kalau berhasil, awal baris PowerShell berubah menjadi `(oamp_venv) PS D:\oamp-2026-rewrite>`. `sounddevice` dipakai audio dan plugin suara,
tetapi tidak tercantum di `requirements.txt`. Kalau `oamp_venv` sudah kamu punya dan game sudah jalan, lewati langkah ini.

### 5.2 `.env` game

File ada di **`D:\oamp-2026-rewrite\.env`** (bukan yang di folder backend):

```powershell
Copy-Item .env.example .env      # lewati jika .env sudah ada
```

Tambahkan atau ubah tiga baris ini (satu baris per nama, jangan dobel):

```
API_SERVER_URL=http://127.0.0.1:8080
FACE_USER=kiosk
FACE_PASS=GantiPasswordIni1
```

Tanpa garis miring di akhir alamat, tanpa spasi di sekitar `=`, tanpa tanda kutip. `FACE_PASS` harus **sama persis** dengan password yang kamu buat di
bagian 4.6c. File `.env` ini dibaca oleh game dan oleh `face_service`.

---

## 6. BAGIAN C: Kamera wajah (face_venv)

### 6.1 Environment kamera (Python 3.12)

Dibuat **terpisah** dari `oamp_venv` karena game berat (torch, opencv, mediapipe) sedangkan `face_service` ringan, dan karena `rsid_py` hanya cocok dengan Python 3.12.

```powershell
cd D:\oamp-2026-rewrite
py -3.12 -m venv face_venv
.\face_venv\Scripts\Activate.ps1
python -m pip install -r requirements_face.txt
```

Isi `requirements_face.txt`: `requests`, `python-dotenv`, `customtkinter`, `pyttsx3`. **Jangan** memasang `requirements.txt` game di sini.

### 6.2 Dua file kamera

Hasil build SDK (`rsid_py` dibuat dari SDK 0.25.0; langkah membuildnya ada di PPT tutorial). Salin ke folder proyek, sejajar dengan `main.py`:

```powershell
Copy-Item D:\rsid_0.25.0\build\lib\Release\rsid_py.cp312-win_amd64.pyd D:\oamp-2026-rewrite\
Copy-Item D:\rsid_0.25.0\build\bin\Release\rsid.dll D:\oamp-2026-rewrite\
```

Nama `.pyd` **harus mengandung `cp312`**. Kalau kamu membuild ulang SDK, salin ulang kedua file.

### 6.3 Periksa semuanya

**Tutup RSID Viewer dulu** (port kamera hanya bisa dipakai satu program), lalu:

```powershell
.\face_venv\Scripts\Activate.ps1
python -m face_service --check
```

Perintah ini tidak mengubah data. Semua baris harus `[OK]`. Dua baris kunci:

```
[OK]     server menjawab di http://127.0.0.1:8080
[OK]     login sebagai 'kiosk' berhasil
```

Kalau ada `[GAGAL]`, bacalah petunjuk di bawahnya dan perbaiki dari baris paling atas.

### 6.4 Bersihkan wajah uji lama (sekali saja)

Wajah yang dulu kamu daftarkan lewat RSID Viewer (misalnya `elio`) **tidak punya peserta di database**, jadi game akan bilang "UID tidak ditemukan".
Hapus **semua** wajah di kamera (RSID Viewer dan face_service harus tertutup; pastikan memang hanya wajah uji):

```powershell
python -c "import os; os.add_dll_directory(os.getcwd()); import rsid_py as r; a=r.FaceAuthenticator(); a.connect(r.discover_devices()[0]); print('sebelum:', a.query_user_ids()); a.remove_all_users(); a.disconnect()"
```

Perintah ini tidak menampilkan apa-apa kalau sukses selain daftar wajah sebelumnya. Cek ulang dengan `--check`: harus `wajah tersimpan di kamera: 0`.

---

## 7. BAGIAN D: Pasang perbaikan dan hook

1. Ekstrak `oamp-face-fix.zip` ke `D:\oamp-2026-rewrite` dan **timpa** file yang sama.
2. Pasang hook ke game (sekali; aman diulang):

```powershell
python plugins\install_hooks.py --dry-run     # lihat dulu apa yang akan dipasang
python plugins\install_hooks.py               # pasang (backup otomatis: ui\*.py.bak_plugins)
python plugins\install_hooks.py --status      # kedua file harus TERPASANG
```

Skrip ini hanya memakai pustaka standar sehingga bisa dijalankan dari environment mana pun. Kalau kode game kelak berubah dan ada bagian yang tidak cocok,
skrip berhenti **tanpa mengubah apa pun**.

3. Cabut hook kapan saja: `python plugins\install_hooks.py --remove` (file kembali persis seperti aslinya).
4. Setiap kali ada pembaruan kode: **tutup lalu nyalakan ulang face_service dan game**, karena keduanya hanya membaca kode saat mulai.

---

## 8. Menjalankan sehari-hari

### 8.1 Urutan menyalakan

| # | Program | Perintah | Environment |
|---|---|---|---|
| 1 | Database | otomatis (cek `Get-Service *postgres*`) | |
| 2 | Backend | `cd D:\TABDT-main\oamp-backend` lalu `go run ./cmd/api` | |
| 3 | Frontend (opsional) | `cd D:\TABDT-main\oamp-frontend` lalu `npm run dev` | |
| 4 | face_service | `cd D:\oamp-2026-rewrite` lalu `.\run_face.bat` | `face_venv` (dipilih otomatis oleh `.bat`) |
| 5 | Game | `.\oamp_venv\Scripts\Activate.ps1` lalu `python main.py` | `oamp_venv` |

Sebelum menyalakan nomor 4, **tutup RSID Viewer**. Mematikan dengan urutan terbalik: game, face_service, backend. Data aman di database,
wajah aman di kamera, jadi besok tinggal dinyalakan lagi tanpa daftar ulang.

### 8.2 Apa yang dialami anak

```
duduk di depan kamera -> kamera mengenali -> game mengambil data dari server
 -> form terisi sendiri -> "Halo, Budi! Tes dimulai dalam 3..." -> tes mulai
 -> hasil tersimpan di server atas nama UID anak itu
```

1. Anak duduk 30–100 cm di depan F455, wajah menghadap lurus.
2. **Anak sudah terdaftar:** disapa lewat suara. Di kartu DATA PESERTA game muncul tulisan hijau "Halo, Budi! Tes dimulai dalam 3..." lalu tes mulai sendiri.
   Tombol **"Bukan saya"** membatalkan (kalau kamera salah mengenali, atau anak tidak mau main).
3. **Anak belum terdaftar:** setelah wajah asing terdeteksi beberapa kali, jendela registrasi menawarkan daftar. Isi nama panggilan (huruf dan angka, 2–20 karakter), kelas, dan jenis
   kelamin (boleh "Lewati"). Kalau ada dua sekolah, pilih dulu **sekolahnya** di kotak paling atas. Ikuti arahan di layar dan suara. Server membuat UID otomatis, kamera merekam wajah, lalu game langsung mengambil alih seperti langkah 2.
4. Selama bermain, tidak ada sapaan atau login baru.
5. Selesai: hasil masuk ke server dan muncul di frontend.

### 8.3 Arti tulisan status di kartu DATA PESERTA

| Tulisan | Artinya |
|---|---|
| "Login wajah aktif: duduk di depan kamera F455, atau isi data di atas." | face_service jalan, menunggu wajah |
| "Login wajah belum aktif (face_service belum jalan)..." | nyalakan `.\run_face.bat`; form manual tetap bisa dipakai |
| "Wajah dikenali, mengambil data..." | memeriksa UID ke server |
| "UID '...' tidak ada di server..." | wajah ada di kamera tapi pesertanya tidak ada di database |
| "Halo, Budi! Tes dimulai dalam N..." | login berhasil, hitung mundur |
| "(usia belum tercatat)" | peserta ini usianya 0 (lihat bagian 9) |

### 8.4 Kalau anak tidak mau bermain

| Situasi | Yang dilakukan | Hasilnya |
|---|---|---|
| Anak terdeteksi, tidak mau main | Tekan **"Bukan saya"** selama hitung mundur | Login dibatalkan, game tetap terbuka menunggu anak berikutnya |
| Mau mengakhiri sesi | Tekan **X** di jendela game | Seluruh program berhenti dengan aman. Tidak ada hasil tes tersimpan; data anak dan wajahnya tetap ada |
| Anak langsung pergi tanpa menekan apa pun | (tidak ada) | Hitung mundur habis dan tes tetap mulai tanpa pemain. Tinggal ditutup |

Kalau kiosk sering dilewati anak yang tidak berniat main, isi `FACE_AUTOSTART_SECONDS=0` di `.env` game: tes hanya mulai setelah tombol **Mulai Latihan** ditekan.

### 8.5 Mode Kompetisi

Setelah wajah dikenali, game mengecek jadwal turnamen lalu menampilkan tombol Duel/Turnamen seperti biasa. Tes **tidak** mulai otomatis di mode ini.

---

## 9. Pengaturan yang bisa diubah

Semua di `.env` game (`D:\oamp-2026-rewrite\.env`). Setelah mengubah, **restart** face_service dan game.

| Variabel | Bawaan | Fungsi |
|---|---|---|
| `API_SERVER_URL` | `http://127.0.0.1:8080` | Alamat server backend |
| `FACE_USER`, `FACE_PASS` | (wajib) | Akun guru kiosk (sekolah pertama) |
| `FACE_USER_2`, `FACE_PASS_2` (sampai `_9`) | kosong | Akun guru untuk sekolah lain. Setiap akun yang berhasil login menambah satu pilihan di kotak "Sekolah mana?" |
| `FACE_AUTOSTART_SECONDS` | `3` | Hitung mundur sebelum tes mulai. `0` = harus menekan Mulai |
| `FACE_REARM_DELAY` | `4` | Detik jeda setelah layar input terbuka sebelum anak yang masih duduk dikenali lagi |
| `FACE_AGE_BASE` | `6` | Perkiraan usia = angka ini + angka kelas (4A = 10). `0` = jangan isi usia |
| `FACE_ABSENCE_SECONDS` | `60` | Anak harus menghilang selama ini sebelum disapa ulang |
| `FACE_GRADES` | `1A,...,6D` | Daftar pilihan kelas di form registrasi |
| `FACE_COM` | otomatis | Paksa port kamera, misalnya `COM10` |
| `FACE_RSID_DIR` | folder proyek | Folder lain tempat `rsid_py*.pyd` dan `rsid.dll` berada |
| `FACE_UNKNOWN_STATUSES` | `Forbidden` | Nama status "wajah tidak cocok" (sudah terbukti benar di kameramu) |
| `FACE_ID` | `on` | `off` mematikan login wajah di game |
| `FACE_TTS` | `pyttsx3` | `none` mematikan suara sapaan |
| `FACE_PORT` | `8765` | Port komunikasi lokal face_service ↔ game |

**Soal usia.** Game memakai usia untuk menghitung skor visuo-spasial, jadi usia tidak boleh kosong. Karena pendaftaran wajah hanya menanyakan nama dan kelas,
usia **diperkirakan dari kelas**. Ini perkiraan; ubah dasarnya dengan `FACE_AGE_BASE`. Peserta yang dibuat sebelum pembaruan, atau lewat situs web tanpa usia,
berusia 0: game tetap jalan, tetapi skor visuo-spasialnya tidak bermakna.

**Soal prioritas `.env`.** Nilai di `.env` menang atas variabel yang tersangkut di terminal (game dan face_service sama-sama begitu). `face_service` mencetak
peringatan bila ada yang ditimpa. Nilai hanya dibaca saat program mulai, jadi **restart** setelah mengubah.

---

## 10. Semua masalah yang pernah muncul dan solusinya

| Gejala | Penyebab | Solusi |
|---|---|---|
| Registrasi: "Server OAMP tidak aktif" (WinError 10061) | Backend belum jalan atau jendelanya tertutup | Nyalakan backend (bagian 4.8) |
| Registrasi: "login gagal: FACE_USER / FACE_PASS ... salah" | Isi `.env` tidak cocok dengan akun di database | Tes login manual. Cara termudah: skrip pembaca `.env` di bawah tabel ini. Samakan akun dan password, **restart** `run_face.bat` |
| Registrasi: "School is required for automatic UID generation" | `FACE_USER` adalah admin atau guru tanpa sekolah | Pakai akun guru yang punya sekolah (bagian 4.6c) |
| Backend: `AutoMigrate failed ... uni_participants_uid` | Batasan bernama berbeda | `ALTER TABLE participants DROP CONSTRAINT participants_uid_key;` (bagian 4.5) |
| Backend: `Migration init failed (skipping)` | `go run` dijalankan bukan dari folder `oamp-backend` | `cd D:\TABDT-main\oamp-backend` dulu |
| Backend: `Database connection failed` | PostgreSQL mati, password atau nama database salah, atau password berisi simbol | Cek `Get-Service *postgres*` dan `DB_*` di `.env` backend |
| Backend: `go: ... requires go >= 1.26` | Go terlalu lama | Pasang Go terbaru |
| `psql` tidak dikenali | Folder `bin` PostgreSQL tidak ada di PATH | Pakai path lengkap `& "C:\Program Files\PostgreSQL\17\bin\psql.exe"` |
| Membuat akun guru: "Sekolah tidak ditemukan" | Tabel `schools` kosong atau `school_id` salah | Tambahkan sekolah (bagian 4.6b) |
| Port 8080 sudah dipakai | Server tiruan atau program lain masih jalan | Matikan, atau ubah `PORT` di `.env` backend (lalu ubah `API_SERVER_URL`) |
| `modul rsid_py tidak ditemukan` / `DLL load failed` | `.pyd` atau `rsid.dll` tidak di folder proyek, atau bukan Python 3.12 | Salin dua file (bagian 6.2), jalankan dari `face_venv` |
| `gagal terhubung ke F455` | RSID Viewer masih terbuka, atau kabel USB | Tutup RSID Viewer; bisa paksa `FACE_COM=COM10` |
| Game: "UID '...' tidak ditemukan" | Wajah ada di kamera tapi tidak ada pesertanya di database | Hapus wajah uji dari kamera, daftar ulang lewat jendela registrasi (bagian 6.4) |
| Wajah asing tidak memicu form daftar | Nama status "tidak cocok" berbeda | `--check` menampilkan semua nama status; isi `FACE_UNKNOWN_STATUSES` |
| Kamera menyapa tapi game tidak lanjut setelah face_service di-restart | Nomor event di-reset (bug lama, sudah diperbaiki) | Pasang pembaruan dan **restart game juga**. Sementara: restart game setiap kali face_service di-restart |
| Setelah main, kamera tidak mengenali anak yang sama | Anak dianggap "masih duduk" (bug lama, sudah diperbaiki) | Pasang pembaruan. Jeda dikontrol `FACE_REARM_DELAY` |
| Game tidak login otomatis | Hook belum terpasang, atau face_service mati, atau `FACE_ID=off` | `python plugins\install_hooks.py --status`; nyalakan `run_face.bat`; hapus `FACE_ID=off` |
| `ModuleNotFoundError: sounddevice` | Belum terpasang di `oamp_venv` | `python -m pip install sounddevice` |
| Frontend tidak bisa login / jaringan error | Backend mati, atau `VITE_API_URL` salah | Nyalakan backend; restart `npm run dev` setelah mengubah `.env` |

Skrip pembaca `.env` untuk menguji login yang **persis** dipakai face_service (tidak mencetak password atau token):

```powershell
$f = "D:\oamp-2026-rewrite\.env"
$u = (Select-String -Path $f -Pattern '^FACE_USER=(.*)$' | Select-Object -Last 1).Matches[0].Groups[1].Value.Trim()
$p = (Select-String -Path $f -Pattern '^FACE_PASS=(.*)$' | Select-Object -Last 1).Matches[0].Groups[1].Value.Trim()
$body = @{ username = $u; password = $p } | ConvertTo-Json
(Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/login -ContentType 'application/json' -Body $body).user
```

Berhasil: tampil data akun dengan `role: guru`. Error 401: `.env` tidak cocok dengan akun di database. Error koneksi: backend belum menyala.

---

## 11. Contekan perintah

**Pertama kali (urutan lengkap dari nol):**

```powershell
# --- Server ---
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE DATABASE oamp;"
cd D:\TABDT-main\oamp-backend
Copy-Item .env.example .env          # lalu isi DB_PASSWORD dan tambah JWT_SECRET
go run ./cmd/api                     # biarkan hidup; jika error constraint, lihat bagian 4.5
# (jendela PowerShell baru)
cd D:\TABDT-main\oamp-backend
go run ./cmd/createadmin
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d oamp -c "INSERT INTO schools (name, code) VALUES ('Sekolah Uji', 'SU');"
# lalu buat akun kiosk (bagian 4.6c)

# --- Game ---
cd D:\oamp-2026-rewrite
py -m venv oamp_venv
.\oamp_venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install sounddevice
deactivate

# --- Kamera ---
py -3.12 -m venv face_venv
.\face_venv\Scripts\Activate.ps1
python -m pip install -r requirements_face.txt
Copy-Item D:\rsid_0.25.0\build\lib\Release\rsid_py.cp312-win_amd64.pyd .
Copy-Item D:\rsid_0.25.0\build\bin\Release\rsid.dll .
# isi .env game: API_SERVER_URL, FACE_USER, FACE_PASS
python -m face_service --check
deactivate

# --- Pasang perbaikan ---
# (ekstrak oamp-face-fix.zip ke folder proyek, timpa)
python plugins\install_hooks.py
```

**Setiap hari:**

```powershell
# 1. Server (jendela sendiri)
cd D:\TABDT-main\oamp-backend ; go run ./cmd/api
# 2. Kamera
cd D:\oamp-2026-rewrite ; .\run_face.bat
# 3. Game
cd D:\oamp-2026-rewrite ; .\oamp_venv\Scripts\Activate.ps1 ; python main.py
```

**Pemeriksaan cepat:**

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health                        # server hidup?
python -m face_service --check                                        # kamera, .env, server, login
python plugins\install_hooks.py --status                              # hook terpasang?
Invoke-RestMethod http://127.0.0.1:8080/api/v1/participants           # peserta yang terdaftar
```

---

## 12. Keamanan dan privasi

**Data wajah anak adalah data biometrik.** Siapkan persetujuan orang tua/sekolah. Wajah hanya tersimpan di kamera; server hanya menyimpan UID, nama panggilan,
kelas, usia, dan jenis kelamin. Jangan memakai nama lengkap sebagai nama panggilan.

Temuan dari membaca kode backend (**perlu kamu waspadai bila server dibuka ke jaringan luas atau internet**):

| Temuan | Risikonya | Saran |
|---|---|---|
| `POST /auth/registerParticipant` terbuka untuk siapa saja | Siapa pun yang bisa menjangkau server bisa membuat akun guru | Jangan buka ke internet tanpa penjagaan |
| `DELETE /participants/:id` tidak memakai login dan ikut menghapus hasil tes | Peserta bisa dihapus orang tak berhak | Beri `AuthRequired` pada rutenya di kode backend |
| Password admin awal `admin123` tertulis di kode | Mudah ditebak | Ganti segera setelah login pertama |
| `CORS_ORIGINS=*` | Terlalu longgar | Hanya untuk uji lokal; isi alamat frontend sebenarnya |
| `JWT_SECRET` kosong | Token bisa dipalsukan | Selalu isi dengan teks acak panjang |

Jaga kerahasiaan: file `.env` (tiga buah), `mock_db.json` bila dipakai, dan jangan membagikan isi token atau password di tempat umum.
Ganti password `kiosk` dari contoh `GantiPasswordIni1` dengan yang kuat sebelum dipakai sungguhan, lalu samakan `FACE_PASS` di `.env` game.

Analisis AI per peserta hanya berjalan untuk peserta premium dan butuh `AI_*` terisi. Itu fitur terpisah dari login wajah.

---

## 13. Yang sudah dan belum diuji

**Sudah diuji:**

- 50 tes otomatis lulus (kamera tiruan, server tiruan, dan komunikasi HTTP nyata antara face_service dan plugin).
- Pemasang hook pada salinan proyek: terpasang, dua kali pasang tidak menggandakan, hasil lolos kompilasi, `--remove` mengembalikan file identik dengan aslinya.
- Logika layar input (login, hitung mundur, mulai otomatis, batal, mode kompetisi) diuji dengan widget tiruan.
- Di komputermu sendiri: build `rsid_py`, koneksi kamera, backend + database, login `kiosk`, registrasi wajah, login wajah masuk ke game (sudah kamu konfirmasi berjalan).

**Belum diuji:**

- Tampilan layar Tkinter sungguhan secara menyeluruh (tata letak dan warna tulisan status di kartu DATA PESERTA).
- `face_service` + `enroll` + `remove_user` untuk banyak anak sekaligus dalam jangka panjang.
- Patch Go di `backend_patch/` (tabel `face_links`): cocok dengan backend aslimu dari hasil pembacaan kode, tetapi belum dikompilasi. Tidak diperlukan untuk login dan registrasi wajah.
- Fitur backend yang tidak terkait kamera: AI, pembayaran Midtrans, notifikasi Telegram, sinkronisasi cloud, turnamen.

Kalau ada langkah yang gagal, kirim **pesan error lengkap** beserta **perintah yang kamu ketik** (jangan kirim isi `.env`, password, atau token).
