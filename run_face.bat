@echo off
setlocal
rem ============================================================
rem  Menjalankan face_service (login + registrasi wajah F455)
rem  Pemakaian:   run_face.bat            (jalan normal)
rem               run_face.bat --check    (periksa kamera, rsid_py, .env, server)
rem               run_face.bat -v         (log detail dari kamera)
rem  Tutup RSID Viewer dulu: port kamera hanya bisa dipakai satu program.
rem ============================================================
cd /d "%~dp0"

if not exist "face_venv\Scripts\activate.bat" goto :novenv
call "face_venv\Scripts\activate.bat"

if exist "rsid.dll" goto :dll_ok
if exist "face_service\vendor\rsid.dll" goto :dll_ok
echo [PERINGATAN] rsid.dll tidak ada di folder proyek. Kamera tidak akan terbaca.
echo              Salin dari D:\rsid_0.25.0\build\bin\Release
:dll_ok

if exist "rsid_py.cp312-win_amd64.pyd" goto :pyd_ok
if exist "face_service\vendor\rsid_py.cp312-win_amd64.pyd" goto :pyd_ok
echo [PERINGATAN] rsid_py.cp312-win_amd64.pyd tidak ada di folder proyek.
echo              Salin dari D:\rsid_0.25.0\build\lib\Release
:pyd_ok

python -m face_service %*
set RC=%ERRORLEVEL%
if not "%RC%"=="0" (
  echo.
  echo face_service berhenti dengan kode %RC%. Coba:  run_face.bat --check
  pause
)
endlocal & exit /b %RC%

:novenv
echo [ERROR] face_venv belum dibuat. Jalankan sekali:
echo     py -3.12 -m venv face_venv
echo     face_venv\Scripts\python -m pip install -r requirements_face.txt
pause
endlocal & exit /b 1
