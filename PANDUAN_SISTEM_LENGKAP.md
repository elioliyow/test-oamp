# Panduan lengkap: menjalankan sistem OAMP asli (backend + database + frontend) dan menyambungkan login wajah

Panduan ini ditulis dari **source asli** `TABDT-main` (`oamp-backend` dan `oamp-frontend`). Semua alamat API, nama variabel `.env`,
dan aturan akun di bawah sudah dicek langsung ke kodenya. Jalur Docker lengkap (`docker compose`) tidak dibahas karena
`docker-compose.yml` yang disebut di README tidak ada di folder itu.

Path contoh: `D:\TABDT-main` (backend dan frontend) dan `D:\oamp-2026-rewrite` (game desktop + face_service). Ganti sesuai lokasimu.

---

## 1. Bagian-bagian sistem, dan maksudnya

| Bagian | Apa itu | Wajib untuk login wajah? |
|---|---|---|
| **PostgreSQL** | Database. Tempat semua data disimpan (peserta, sekolah, akun, hasil tes) | **Ya** |
| **oamp-backend** (Go) | Server API. Satu-satunya program yang bicara ke PostgreSQL. Game desktop dan `face_service` hanya memanggil API-nya | **Ya** |
| **oamp-frontend** (React) | Situs web untuk admin/guru: daftar peserta, leaderboard, turnamen, laporan | Tidak. Berguna untuk melihat data dan mengelola akun |
| **Game desktop** (`main.py`) | Aplikasi tes Block Design di komputer kiosk | Ya |
| **face_service** | Program kamera wajah F455 | Ya |

Alur data:

```
F455 -> face_service -> (HTTP) -> oamp-backend -> PostgreSQL
                                      ^
Game desktop (main.py) ---------------+
Frontend (browser) --------------------+
```

**Jadi yang harus dinyalakan dulu adalah PostgreSQL, lalu backend.** Frontend opsional.

### Tiga jenis akun (role) di backend

| Role | Fungsi | Punya sekolah? |
|---|---|---|
| `admin` | Mengelola semua sekolah dan akun. Dibuat lewat program `createadmin` | **Tidak** |
| `guru` | Mendaftarkan anak. UID peserta dibuat otomatis | **Harus punya sekolah** |
| `orang_tua` | Melihat data anaknya | Punya sekolah |

Akun untuk `FACE_USER` di `.env` game harus **role `guru` yang punya sekolah**. Akun `admin` tidak bisa, karena backend menolak
pembuatan UID otomatis kalau akunnya tidak punya sekolah ("School is required for automatic UID generation").

---

## 2. Yang perlu dipasang (sekali saja)

| Alat | Cek | Catatan |
|---|---|---|
| **Go** | `go version` | `go.mod` meminta Go 1.26. Pasang Go terbaru dari go.dev. Go 1.21+ biasanya mengunduh versi yang dibutuhkan otomatis saat pertama jalan (butuh internet) |
| **PostgreSQL** | `psql --version` | Catat password user `postgres`. **Pakai password tanpa karakter khusus** (`@ # / : %`), karena backend memasukkannya ke URL koneksi |
| **Node.js 18+** | `node -v` | Hanya untuk frontend |

Alternatif PostgreSQL tanpa memasang di Windows, kalau kamu punya Docker:

```powershell
docker run --name oamp-db -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=oamp -p 5432:5432 -d postgres:16
```

Dengan cara ini database `oamp` sudah terbentuk (lewati langkah 3 bagian "buat database"), dan `DB_PASSWORD=postgres`.

---

## 3. Backend

### 3a. Buat database kosong

Dengan PostgreSQL terpasang, ganti `17` dengan versimu (atau tambahkan folder `bin` PostgreSQL ke PATH):

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -c "CREATE DATABASE oamp;"
```

Minta password, lalu tampil `CREATE DATABASE`. Maksudnya: membuat "lemari kosong" bernama `oamp`. Tabel-tabelnya dibuat backend sendiri nanti.

### 3b. Isi `.env` backend

```powershell
cd D:\TABDT-main\oamp-backend
Copy-Item .env.example .env
notepad .env
```

Yang **wajib** diubah:

| Variabel | Isi | Maksudnya |
|---|---|---|
| `DB_PASSWORD` | password PostgreSQL-mu | Supaya backend bisa masuk ke database |
| `JWT_SECRET` | **tambahkan baris ini**, teks acak panjang | Kunci penanda tangan token login. **Variabel ini dipakai kode tetapi tidak ada di `.env.example`**. Kalau kosong, token tetap dibuat dengan kunci kosong, jadi tidak aman |

Membuat nilai acak untuk `JWT_SECRET`:

```powershell
$b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)
```

Salin hasilnya ke baris `JWT_SECRET=...` di `.env`.

Biarkan `DB_HOST=localhost`, `DB_USER=postgres`, `DB_NAME=oamp`, `DB_PORT=5432`, `PORT=8080`.

Variabel lain boleh dibiarkan contoh dulu. Akibatnya: `AI_*` (analisis AI), `MIDTRANS_*` (pembayaran), dan `TELEGRAM_*` (notifikasi) belum berfungsi,
tetapi login wajah, registrasi, dan hasil tes tidak bergantung padanya.

### 3c. Jalankan backend

**Harus dari dalam folder `oamp-backend`**, karena folder `migrations` dibaca lewat path relatif:

```powershell
cd D:\TABDT-main\oamp-backend
go run ./cmd/api
```

Pertama kali akan mengunduh pustaka (beberapa menit). Berhasil jika muncul baris seperti:

```
Schema migrations applied successfully
Database Connected and Migrated successfully
Server starting on :8080
```

Biarkan jendela ini terbuka (tutup dengan Ctrl+C). Peringatan `Migration init failed (skipping)` berarti kamu menjalankan dari folder yang salah.

Tes dari jendela PowerShell lain:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health
```

Harus menampilkan `status: success` dan `database: connected`.

**Hentikan server tiruan lebih dulu** (`face_service.mock_backend`) kalau masih jalan, karena sama-sama memakai port 8080.

### 3d. Buat akun admin

```powershell
cd D:\TABDT-main\oamp-backend
go run ./cmd/createadmin
```

Hasilnya akun `admin` dengan password `admin123` (nilai ini tertulis tetap di kodenya). **Ganti passwordnya segera** setelah login pertama di frontend
(menu profil), atau lewat API `PUT /api/v1/profile/password`.

### 3e. Buat sekolah

Backend **tidak punya fitur membuat sekolah**, baik di API maupun frontend (halaman Schools hanya membaca). Migrasi hanya mengisi kode untuk dua
sekolah tertentu kalau barisnya sudah ada, dan database baru tidak punya baris itu. Jadi tambahkan lewat SQL:

```powershell
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d oamp -c "INSERT INTO schools (name, code) VALUES ('Sekolah Uji', 'SU');"
& "C:\Program Files\PostgreSQL\17\bin\psql.exe" -U postgres -d oamp -c "SELECT id, name, code FROM schools;"
```

(Dengan Docker: `docker exec -it oamp-db psql -U postgres -d oamp -c "..."`.)

`code` wajib unik dan maksimal 10 karakter. Catat `id` sekolahnya (biasanya 1).
Catatan: untuk sekolah dengan `id = 2`, UID dibuat dua digit (`budi01`); sekolah lain `budi1`.

### 3f. Buat akun guru untuk kiosk

Endpoint pendaftaran akun terbuka untuk umum. Ganti `school_id` dan password:

```powershell
$body = @{ name="Kiosk Wajah"; username="kiosk"; password="GantiPasswordIni1"; role="guru"; school_id=1 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/registerParticipant -ContentType 'application/json' -Body $body
```

Berhasil jika mengembalikan `token` dan `user` dengan `role: guru`. Password minimal 6 karakter. Akun ini yang dipakai `FACE_USER` / `FACE_PASS`.

Cek login:

```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/login -ContentType 'application/json' -Body '{"username":"kiosk","password":"GantiPasswordIni1"}'
$login.user
```

---

### 3g. Dua sekolah: pilihan sekolah di form registrasi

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

---

## 4. Frontend (opsional)

```powershell
cd D:\TABDT-main\oamp-frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Buka `http://localhost:5173`, lalu login di `/login` dengan `admin` atau `kiosk`.

`.env` frontend:

| Variabel | Isi |
|---|---|
| `VITE_API_URL` | `http://localhost:8080/api/v1` (sudah benar kalau backend di komputer yang sama) |
| `VITE_ADMIN_PIN` | PIN mode admin di tampilan web. Default contoh `7890`, ganti |
| `VITE_MIDTRANS_CLIENT_KEY` | Hanya untuk pembayaran. Boleh dibiarkan |

Halaman `/schools` dan `/users` hanya untuk role admin. Halaman `/pendaftaran` dan `/admin` untuk role guru.

---

## 5. Sambungkan game desktop dan face_service

Di `.env` **proyek OAMP desktop** (`D:\oamp-2026-rewrite\.env`):

```
API_SERVER_URL=http://127.0.0.1:8080
FACE_USER=kiosk
FACE_PASS=GantiPasswordIni1
```

Tanpa garis miring di akhir URL. `main.py` dan `face_service` membaca file yang sama.

Periksa semuanya:

```powershell
cd D:\oamp-2026-rewrite
.\face_venv\Scripts\Activate.ps1
python -m face_service --check
```

Semua baris harus `[OK]`, termasuk "server menjawab" dan "login sebagai 'kiosk' berhasil".

---

## 6. Urutan menjalankan sehari-hari

| # | Apa | Perintah |
|---|---|---|
| 1 | PostgreSQL | Berjalan otomatis sebagai layanan Windows (Docker: `docker start oamp-db`) |
| 2 | Backend | `cd D:\TABDT-main\oamp-backend` lalu `go run ./cmd/api` |
| 3 | Frontend (opsional) | `cd D:\TABDT-main\oamp-frontend` lalu `npm run dev` |
| 4 | face_service | `cd D:\oamp-2026-rewrite` lalu `.\run_face.bat` (RSID Viewer harus tertutup) |
| 5 | Game | `.\oamp_venv\Scripts\Activate.ps1` lalu `python main.py` |

Matikan dengan urutan terbalik. Untuk memakai backend tanpa `go run` terus-menerus, build sekali: `go build -o bin\server.exe .\cmd\api`
lalu jalankan `bin\server.exe` dari folder `oamp-backend` (folder `migrations` tetap harus ada di sana).

### Uji alur lengkap pertama kali

1. Anak duduk di depan F455. Karena wajahnya belum terdaftar, jendela registrasi muncul. Isi nama panggilan, kelas, dan jenis kelamin (boleh Lewati).
2. Backend membuat peserta dan UID (misalnya `budi1`, usia diperkirakan dari kelas), kamera merekam wajah, lalu game mengisi data sendiri dan memulai tes setelah hitung mundur 3 detik (detail di `PANDUAN_PLUGIN.md`).
3. Cek datanya di frontend (halaman Participants), atau:
   ```powershell
   Invoke-RestMethod http://127.0.0.1:8080/api/v1/participants/uid/budi1
   ```
4. Selesaikan satu tes. Hasilnya dikirim ke `POST /api/v1/game/submit` dan muncul di leaderboard.

---

## 7. Hal yang perlu diwaspadai

- **Wajah di kamera harus punya pasangan di database.** Wajah "elio" yang kamu daftarkan lewat RSID Viewer tidak punya peserta di database baru,
  jadi game menjawab "UID tidak ditemukan". Hapus wajah uji dari kamera (perintah di `PANDUAN_PLUGIN.md` bagian 5) lalu daftar ulang lewat jendela registrasi.
- **Peserta di server tiruan tidak ikut pindah.** `mock_db.json` hanya untuk uji. Setelah pindah ke backend asli, wajah lama di kamera menjadi yatim.
- **Keamanan, ini temuan dari kode:**
  - `POST /auth/registerParticipant` terbuka untuk siapa saja, jadi siapa pun yang bisa menjangkau server bisa membuat akun guru. Jangan buka ke internet tanpa penjagaan.
  - `DELETE /participants/:id` tidak memakai login dan ikut menghapus hasil tes.
  - Password admin awal `admin123` tertulis di kode.
  - `CORS_ORIGINS=*` hanya cocok untuk uji lokal.
- **Analisis AI per peserta** hanya berjalan untuk peserta premium (`is_premium`), dan butuh `AI_*` terisi. Itu fitur terpisah dari login wajah.
- **Rate limit** 10 permintaan per detik per IP. Cukup untuk satu kiosk.

---

## 8. Masalah umum

| Gejala | Penyebab / solusi |
|---|---|
| `Database connection failed` | PostgreSQL belum jalan, atau `DB_*` di `.env` backend salah. Password dengan karakter khusus juga bisa merusak URL migrasi |
| `AutoMigrate failed: constraint "uni_participants_uid" ... does not exist` | Migrasi SQL membuat constraint bernama `participants_uid_key`, sedangkan GORM mencari nama `uni_participants_uid`. Jalankan sekali: `psql -U postgres -d oamp -c "ALTER TABLE participants DROP CONSTRAINT participants_uid_key;"` lalu `go run ./cmd/api` lagi. **Jangan** memakai `DISABLE_AUTO_MIGRATE=true`: kolom `participants.school_id` hanya dibuat oleh AutoMigrate, tanpanya pendaftaran peserta gagal |
| Registrasi: "login gagal: FACE_USER / FACE_PASS di .env salah" | `face_service` sekarang memakai nilai `.env` (sama seperti game) walau terminal masih menyimpan variabel lama, dan mencetak peringatan `[face_service] FACE_USER di terminal berbeda dari .env`. Kalau tetap gagal, akunnya yang bermasalah: coba login manual `Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/login -ContentType 'application/json' -Body '{"username":"kiosk","password":"PASSWORDMU"}'`. Tanpa `token` berarti username/password di `.env` tidak cocok dengan akun di database (atau backend belum jalan). Setelah mengubah `.env`, **restart `run_face.bat`** karena nilainya hanya dibaca saat start |
| `Migration init failed (skipping)` | `go run` dijalankan bukan dari folder `oamp-backend` |
| `go: ... requires go >= 1.26` | Pasang Go yang lebih baru |
| "Username atau password salah" | Akun belum dibuat (langkah 3f) atau password beda |
| `Sekolah tidak ditemukan` saat membuat akun guru | Belum ada baris di tabel `schools` (langkah 3e), atau `school_id` salah |
| Jendela registrasi: "School is required for automatic UID generation" | `FACE_USER` adalah admin atau guru tanpa sekolah. Pakai guru yang punya sekolah |
| Jendela registrasi: "login gagal ... FACE_USER / FACE_PASS ... salah" | Akun di `.env` game tidak cocok dengan akun di database |
| Jendela registrasi: "Server OAMP tidak aktif ..." | Backend belum jalan atau port/URL beda |
| Game: "UID '...' tidak ditemukan" | UID itu tidak ada di tabel `participants` (lihat bagian 7) |
| Frontend tidak bisa login / jaringan error | Backend belum jalan, atau `VITE_API_URL` salah. Restart `npm run dev` setelah mengubah `.env` |
| Port 8080 sudah dipakai | Matikan server tiruan atau ubah `PORT` di `.env` backend (lalu ubah `API_SERVER_URL` dan `VITE_API_URL`) |

---

## 9. Opsional: catatan face_links di server

Folder `backend_patch/` menambah tabel `face_links` (siapa saja yang wajahnya sudah ada di kamera). Tidak wajib. Nama fungsi yang dipakainya
(`config.DB`, `response.OK`, `middleware.AuthRequired`, dan seterusnya) sudah dicocokkan dengan backend-mu dan semuanya ada, tetapi kodenya belum dikompilasi.
Pasang nanti setelah semua di atas jalan. Langkahnya ada di `backend_patch/PATCH.md`.

---

## 10. Yang sudah dan belum diverifikasi

**Sudah dibaca dan dicocokkan ke kode:** endpoint login, pendaftaran akun, pendaftaran peserta (UID otomatis dan syarat sekolah),
`GET /participants/uid/:uid` (format respons yang dipakai game dan face_service), migrasi, program `createadmin`, variabel `.env`, rute frontend.

**Belum dijalankan:** backend, PostgreSQL, dan frontend belum pernah dijalankan di sini (tidak ada Go atau PostgreSQL di lingkungan pembuatan). Perintahnya
disusun dari kode dan dokumentasi bawaan. Kalau ada langkah yang gagal, kirim pesan errornya lengkap dengan perintah yang kamu jalankan.
