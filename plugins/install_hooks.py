"""
Pasang / cabut / perbarui hook plugin di kode OAMP (struktur "rewrite": ui/, core/, api/).

  python plugins/install_hooks.py             -> pasang (idempotent, otomatis bikin backup)
  python plugins/install_hooks.py --dry-run   -> tampilkan apa yang akan dipasang, tanpa menulis
  python plugins/install_hooks.py --remove    -> cabut semua hook
  python plugins/install_hooks.py --status    -> cek apakah terpasang

File yang disentuh:
  ui/game_screen.py   event suara + status "sedang main" (level_start/level_complete/test_finished/retry)
  ui/input_screen.py  login otomatis dari wajah (UID dari kamera diperlakukan seperti scan QR)

Semua baris yang ditambahkan diapit  # [PLUGINS-BEGIN] ... # [PLUGINS-END]  sehingga bisa dicabut bersih.
Backup per file: <nama>.py.bak_plugins (dibuat sekali, tidak ditimpa).

Versi lama skrip ini menarget main.py monolit (App_Input, end_test di main.py). Di struktur rewrite,
main.py hanya orkestrator, jadi hook lama tidak pernah terpasang. Skrip ini menggantikannya.
"""
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BEGIN = "# [PLUGINS-BEGIN]"
END = "# [PLUGINS-END]"
LEGACY_FILES = ["main.py"]          # hanya dibersihkan kalau ada penanda hook versi lama

CTX = "nick=STATE.nick_name, uid=STATE.current_participant_uid, mode=STATE.current_mode"

# Method-method login wajah untuk InputScreen (disisipkan dengan indent kelas).
FACE_METHODS = [
    "def _face_banner_show(self, text, color=None, cancel=False):",
    "    # teks status login wajah di dalam kartu DATA PESERTA (dibuat sekali, dipakai ulang)",
    "    try:",
    "        if getattr(self, '_face_banner', None) is None:",
    "            _card = self._name_entry.master",
    "            _fr = customtkinter.CTkFrame(_card, fg_color='transparent')",
    "            _fr.grid(row=4, column=0, columnspan=3, sticky='ew', padx=14, pady=(0, 12))",
    "            _fr.grid_columnconfigure(0, weight=1)",
    "            self._face_banner = customtkinter.CTkLabel(",
    "                _fr, text='', anchor='w', justify='left', font=(FONT.P, 14, 'bold'))",
    "            self._face_banner.grid(row=0, column=0, sticky='w')",
    "            self._face_cancel_btn = customtkinter.CTkButton(",
    "                _fr, text='Bukan saya', width=110, height=32,",
    "                command=self._face_cancel_login,",
    "                fg_color=CLR.SUBTLE_BORDER, text_color=CLR.TEXT)",
    "            self._face_cancel_btn.grid(row=0, column=1, padx=(10, 0))",
    "            self._face_cancel_btn.grid_remove()",
    "        self._face_banner.configure(text=text, text_color=color or CLR.MUTED)",
    "        if cancel:",
    "            self._face_cancel_btn.grid()",
    "        else:",
    "            self._face_cancel_btn.grid_remove()",
    "    except Exception as _e:",
    "        print(f'>>> [FACE] banner gagal: {_e}')",
    "",
    "def _face_poll(self):",
    "    # dipanggil tiap 500 ms: tampilkan status, lalu ambil UID baru dari kamera wajah (F455)",
    "    try:",
    "        if self._face_uid and STATE.current_participant_uid != self._face_uid:",
    "            self._face_uid = ''          # data peserta di-reset (mis. ganti mode): kembali menunggu",
    "        if not self._face_uid and not self._cek_in_progress:",
    "            _online = _plugin_face_online()",
    "            _txt = ('Login wajah aktif: duduk di depan kamera F455, atau isi data di atas.'",
    "                    if _online else",
    "                    'Login wajah belum aktif (face_service belum jalan). Isi data di atas.')",
    "            if _txt != self._face_idle_text:",
    "                self._face_idle_text = _txt",
    "                self._face_banner_show(_txt, CLR.MUTED)",
    "            _uid = _plugin_poll_face_uid()",
    "            if _uid:",
    "                self._face_login(_uid)",
    "    except Exception as _e:",
    "        print(f'>>> [FACE] poll gagal: {_e}')",
    "    try:",
    "        self.after(500, self._face_poll)",
    "    except Exception:",
    "        pass",
    "",
    "def _face_login(self, uid):",
    "    self._cek_in_progress = True",
    "    self._face_idle_text = None",
    "    self._face_banner_show('Wajah dikenali, mengambil data...', CLR.MUTED)",
    "    try:",
    "        verify_participant(uid, callback=lambda ok, data: self.after(",
    "            0, lambda: self._face_login_result(ok, data, uid)))",
    "    except Exception as _e:",
    "        self._cek_in_progress = False",
    "        self._face_banner_show(f'Gagal mengecek data: {_e}', CLR.DANGER)",
    "",
    "def _face_login_result(self, ok, data, uid):",
    "    self._cek_in_progress = False",
    "    if not ok:",
    "        self._face_banner_show(",
    "            f\"UID '{uid}' tidak ada di server. Hapus wajah ini dari kamera lalu daftar ulang.\", CLR.DANGER)",
    "        return",
    "    _p = data.get('data', {}) if isinstance(data, dict) else {}",
    "    _name = str(_p.get('name', '') or uid)",
    "    try:",
    "        _age = int(_p.get('age', 0) or 0)",
    "    except (TypeError, ValueError):",
    "        _age = 0",
    "    _gender = str(_p.get('gender', '') or '')",
    "    self._face_uid = uid",
    "    STATE.current_participant_uid = uid",
    "    STATE.nick_name = _name",
    "    STATE.age_range_code = _age",
    "    STATE.gender_code = _gender",
    "    try:    # isi form agar terlihat; peserta tidak perlu mengetik",
    "        self._name_entry.delete(0, 'end')",
    "        self._name_entry.insert(0, _name)",
    "        self._age_entry.delete(0, 'end')",
    "        if _age:",
    "            self._age_entry.insert(0, str(_age))",
    "        _g = {'male': 'Laki-laki', 'female': 'Perempuan'}.get(_gender)",
    "        if _g:",
    "            self._gender_entry.set(_g)",
    "    except Exception:",
    "        pass",
    "    print(f'>>> [FACE] login: {uid} -> {_name}')",
    "    if STATE.current_mode == 'competition':",
    "        self._face_banner_show(f'Halo, {_name}! Mengecek jadwal turnamen...', CLR.SUCCESS, cancel=True)",
    "        self._uid_entry.set(uid)",
    "        self._cek_uid()          # alur turnamen/duel bawaan",
    "        return",
    "    import os as _os",
    "    try:",
    "        _secs = int(_os.getenv('FACE_AUTOSTART_SECONDS', '3'))",
    "    except ValueError:",
    "        _secs = 3",
    "    if _secs > 0:",
    "        self._face_countdown(_secs)",
    "    else:",
    "        self._face_banner_show(f'Halo, {_name}! Tekan tombol Mulai.', CLR.SUCCESS, cancel=True)",
    "",
    "def _face_countdown(self, n):",
    "    if not self._face_uid:           # dibatalkan",
    "        return",
    "    if n <= 0:",
    "        self._on_start()",
    "        return",
    "    _note = '' if STATE.age_range_code >= 3 else '  (usia belum tercatat)'",
    "    self._face_banner_show(f'Halo, {STATE.nick_name}! Tes dimulai dalam {n}...{_note}', CLR.SUCCESS, cancel=True)",
    "    try:",
    "        self.after(1000, lambda: self._face_countdown(n - 1))",
    "    except Exception:",
    "        pass",
    "",
    "def _face_cancel_login(self):",
    "    # 'Bukan saya': batalkan login wajah, kembali ke mode isi manual / menunggu wajah",
    "    self._face_uid = ''",
    "    self._face_idle_text = None",
    "    STATE.reset_participant()",
    "    try:",
    "        self._name_entry.delete(0, 'end')",
    "        self._age_entry.delete(0, 'end')",
    "        self._gender_entry.set('Pilih jenis kelamin')",
    "    except Exception:",
    "        pass",
    "",
]

HOOKS = [
    # ---------------- ui/game_screen.py ----------------
    {
        "file": "ui/game_screen.py",
        "name": "game_screen: import emit",
        "anchor": "from api.client import fire_async",
        "indent": "",
        "block": [
            "try:",
            "    from plugins import emit as _plugin_emit",
            "except Exception:",
            "    def _plugin_emit(*_a, **_k):",
            "        return",
        ],
    },
    {
        "file": "ui/game_screen.py",
        "name": "_fire_event (level_start / level_complete)",
        "anchor": '"""Fire game event to API (async, best-effort)."""',
        "indent": "    ",
        "block": [f"_plugin_emit(event_type, level=level, time_sec=time_sec, {CTX})"],
    },
    {
        "file": "ui/game_screen.py",
        "name": "end_test (test_finished)",
        "anchor": "def end_test(self):",
        "indent": "        ",
        "block": [f'_plugin_emit("test_finished", times=list(self.timer_task_all), {CTX})'],
    },
    {
        "file": "ui/game_screen.py",
        "name": "_retry (retry)",
        "anchor": "def _retry(self):",
        "indent": "        ",
        "block": [f'_plugin_emit("retry", {CTX})'],
    },
    # ---------------- ui/input_screen.py ----------------
    {
        "file": "ui/input_screen.py",
        "name": "input_screen: import plugin",
        "anchor": "from api.tournament import check_active_match",
        "indent": "",
        "block": [
            "try:",
            "    from plugins import emit as _plugin_emit",
            "    from plugins.face_id import poll_uid as _plugin_poll_face_uid, online as _plugin_face_online",
            "except Exception:",
            "    def _plugin_emit(*_a, **_k):",
            "        return",
            "    def _plugin_poll_face_uid():",
            "        return None",
            "    def _plugin_face_online():",
            "        return False",
        ],
    },
    {
        "file": "ui/input_screen.py",
        "name": "InputScreen: login wajah otomatis (method _face_*)",
        "anchor": "def _cek_uid(self):",
        "where": "before",
        "indent": "    ",
        "block": FACE_METHODS,
    },
    {
        "file": "ui/input_screen.py",
        "name": "InputScreen: _on_start memakai peserta dari wajah",
        "anchor": "def _on_start(self):",
        "indent": "        ",
        "block": [
            "if getattr(self, '_face_uid', '') and STATE.current_participant_uid == self._face_uid:",
            "    # peserta sudah dikenali dari wajah: data dari server, tidak perlu isi form",
            "    try:",
            "        _plugin_emit('face_start', uid=self._face_uid, nick=STATE.nick_name)",
            "    except Exception:",
            "        pass",
            "    self.destroy()",
            "    return",
        ],
    },
    {
        "file": "ui/input_screen.py",
        "name": "InputScreen: mulai polling wajah",
        "anchor": "self.user_cancelled = False",
        "indent": "        ",
        "block": [
            "self._face_uid = ''",
            "self._face_banner = None",
            "self._face_idle_text = None",
            "_plugin_emit('face_wait')      # game menunggu login: face_service membuka deteksi lagi",
            "self.after(1500, self._face_poll)",
        ],
    },
]


# ------------------------------------------------------------------ util file
def _path(rel):
    return ROOT / rel


def _read(rel):
    raw = _path(rel).read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in raw else "\n"
    return raw.split(eol), eol


def _join(lines, eol):
    return eol.join(lines)


def installed(lines):
    return any(l.strip() == BEGIN for l in lines)


def _strip(lines):
    out, skipping = [], False
    for l in lines:
        s = l.strip()
        if s == BEGIN:
            skipping = True
            continue
        if s == END:
            skipping = False
            continue
        if not skipping:
            out.append(l)
    return out


def _files():
    seen = []
    for h in HOOKS:
        if h["file"] not in seen:
            seen.append(h["file"])
    return seen


# ------------------------------------------------------------------ perintah
def build():
    """Hitung isi baru semua file. Mengembalikan (hasil, error). Tidak menulis apa pun."""
    results = {}
    for rel in _files():
        if not _path(rel).exists():
            return None, f"{rel} tidak ditemukan di {ROOT}"
        lines, eol = _read(rel)
        if installed(lines):
            lines = _strip(lines)
        hooks = [h for h in HOOKS if h["file"] == rel]
        positions = []
        for h in hooks:
            idx = [i for i, l in enumerate(lines) if l.strip() == h["anchor"]]
            if len(idx) != 1:
                return None, (f"anchor untuk '{h['name']}' ditemukan {len(idx)}x di {rel} (harus tepat 1x). "
                              "Kode sudah berubah dari yang diharapkan, hook tidak dipasang.")
            positions.append(idx[0])
        for h, pos in sorted(zip(hooks, positions), key=lambda x: -x[1]):   # dari bawah, supaya indeks tidak bergeser
            ind = h["indent"]
            new = [ind + BEGIN] + [(ind + b) if b else "" for b in h["block"]] + [ind + END]
            at = pos if h.get("where") == "before" else pos + 1
            lines[at:at] = new
        text = _join(lines, eol)
        try:
            compile(text, rel, "exec")
        except SyntaxError as e:
            return None, f"hasil edit {rel} tidak valid (baris {e.lineno}: {e.msg}). Tidak ada file yang diubah."
        results[rel] = (text, eol)
    return results, None


def install(dry_run=False):
    results, err = build()
    if err:
        print("GAGAL:", err)
        return 1
    if dry_run:
        for rel in results:
            n = sum(1 for h in HOOKS if h["file"] == rel)
            print(f"[dry-run] {rel}: {n} hook akan dipasang")
        return 0
    for rel, (text, _eol) in results.items():
        bak = _path(rel).with_name(_path(rel).name + ".bak_plugins")
        if not bak.exists():
            shutil.copy2(_path(rel), bak)
            print(f"Backup: {bak.relative_to(ROOT)}")
        _path(rel).write_bytes(text.encode("utf-8"))
        print(f"Terpasang {sum(1 for h in HOOKS if h['file'] == rel)} hook di {rel}")
    return 0


def remove():
    did = False
    for rel in _files() + LEGACY_FILES:
        if not _path(rel).exists():
            continue
        lines, eol = _read(rel)
        if installed(lines):
            _path(rel).write_bytes(_join(_strip(lines), eol).encode("utf-8"))
            print(f"Hook dicabut dari {rel}")
            did = True
    if not did:
        print("Tidak ada hook terpasang.")
    return 0


def status():
    ok = True  # status hanya informasi; selalu exit 0
    for rel in _files():
        if not _path(rel).exists():
            print(f"{rel}: TIDAK ADA")
            ok = False
            continue
        on = installed(_read(rel)[0])
        print(f"{rel}: {'TERPASANG' if on else 'BELUM terpasang'}")
        ok = ok and on
    return 0


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else ""
    if arg == "--remove":
        sys.exit(remove())
    if arg == "--status":
        sys.exit(status())
    if arg == "--dry-run":
        sys.exit(install(dry_run=True))
    if arg:
        print(__doc__)
        sys.exit(2)
    sys.exit(install())
