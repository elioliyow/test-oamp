# Patch backend (OPSIONAL, belum dikompilasi)

**Kamu tidak membutuhkan patch ini untuk registrasi dan login wajah.** `face_service` hanya memakai endpoint yang sudah
ada di oamp-backend:

| Endpoint | Dipakai untuk |
|---|---|
| `POST /api/v1/auth/login` | login akun guru (`FACE_USER` / `FACE_PASS`) |
| `POST /api/v1/participants` | membuat peserta baru, backend yang menerbitkan UID |
| `GET  /api/v1/participants/uid/:uid` | mengambil nama dari UID (juga dipakai `main.py` untuk verifikasi) |
| `DELETE /api/v1/participants/:id` | rollback kalau pendaftaran wajah gagal |

Patch ini hanya menambah tabel kecil `face_links` supaya **server tahu UID mana yang wajahnya sudah ada di kamera**
(berguna untuk rekonsiliasi kamera ↔ database, dan jika persetujuan orang tua ditarik). Isinya hanya UID, label perangkat,
dan waktu. Data wajah (faceprint) tidak pernah dikirim ke server.

Pasang patch ini **nanti**, setelah login dan registrasi wajah sudah jalan dengan `FACE_USE_FACE_LINKS=false` (default).

## Jujur soal status

- Kode Go di folder ini **belum pernah dikompilasi** (tidak ada Go di lingkungan pembuatan). Sudah dicocokkan dengan source oamp-backend asli (TABDT-main):
  semua yang dipakainya ada (`config.DB`, `model.Participant`, `response.Error/FormatBindError/CreatedWithMessage/OK/OKWithMessage`,
  `middleware.AuthRequired`), migrasi terakhir adalah `000004` sehingga `000005` adalah nomor berikutnya, dan route berada di grup `/api/v1`.
  Tetap jalankan `go build ./...` sebelum dipakai.
- Nilai `device_serial` yang dikirim `face_service` sekarang adalah **port kamera** (misalnya `\\.\COM10`), karena
  `rsid_py` build 0.25.0 tidak memberi nomor seri. Kolomnya `VARCHAR(64)`, cukup.

## Pasang

1. Salin tiga file ke repo `oamp-backend/` (path sama):
   - `migrations/000005_face_links.up.sql` dan `.down.sql` (ganti angka 000005 jika migrasi terakhirmu sudah lebih besar; kalau kamu menambah file perbaikan constraint `participants_uid_key` sendiri, beri nomor 000005 dan ubah patch ini menjadi 000006)
   - `internal/model/face_link.go`
   - `internal/controller/face_link.go`

   Tabel dibuat dengan `CREATE TABLE IF NOT EXISTS`, jadi aman walau AutoMigrate (langkah 3) juga membuatnya.
   `.down.sql` hanya untuk membatalkan (menghapus tabel `face_links`).

2. `internal/route/route.go`, di dalam grup `api := r.Group("/api/v1")`, dekat blok Participant:
```go
		// Face links (kamera F455)
		api.POST("/face-links", middleware.AuthRequired(), controller.CreateFaceLink)
		api.GET("/face-links", middleware.AuthRequired(), controller.GetFaceLinks)
		api.DELETE("/face-links/:uid", middleware.AuthRequired(), controller.DeleteFaceLink)
```

3. `internal/config/database.go`, tambahkan `&model.FaceLink{}` ke panggilan AutoMigrate **kedua** (yang berisi `Participant`, `GameSession`,
   `Room`, `PlayerState`, `GameResult`):
```go
		if err := db.AutoMigrate(
			&model.Participant{},
			&model.GameSession{},
			&model.Room{},
			&model.PlayerState{},
			&model.GameResult{},
			&model.FaceLink{},
		); err != nil {
```

4. Kompilasi dan uji di folder oamp-backend:
```powershell
go build ./...
go test ./...
```
   Restart backend. Tabel `face_links` harus muncul di database (`\dt` di psql).

5. Uji endpoint dari PowerShell (ganti user/password dengan akun guru-mu):
```powershell
$login = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/api/v1/auth/login `
  -ContentType 'application/json' -Body '{"username":"guru","password":"guru123"}'
$h = @{ Authorization = "Bearer $($login.token)" }
Invoke-RestMethod -Uri http://127.0.0.1:8080/api/v1/face-links -Headers $h      # awalnya kosong
```

6. Di `.env` komputer kiosk: `FACE_USE_FACE_LINKS=true`, lalu restart `face_service`.
   Kalau pencatatan face link gagal, pendaftaran wajah **tetap berhasil** (hanya muncul peringatan di log).

## Catatan keamanan backend

`DELETE /api/v1/participants/:id` di backend **tidak memakai autentikasi** dan ikut menghapus hasil tes peserta. Registrasi
memakainya untuk rollback. Sebaiknya route itu diberi `middleware.AuthRequired()`; `face_service` sudah mengirim token,
jadi tetap berfungsi.
