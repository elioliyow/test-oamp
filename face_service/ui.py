"""
Jendela registrasi (customtkinter). Selalu terbuka sebagai jendela kecil:
  - Idle      : "Menunggu wajah..." + tombol Daftar anak baru
  - Form      : sekolah (bila ada lebih dari satu akun) + nama panggilan + kelas + jenis kelamin
  - Progres   : merekam wajah (TTS membimbing)
  - Hasil     : sukses / gagal
Logika ada di FaceCore; file ini hanya tampilan.
"""
import queue
import threading

import customtkinter as ctk

from .core import RegistrationError

BG, CARD, TEXT, MUTED = "#0f172a", "#1e293b", "#f1f5f9", "#94a3b8"
ACCENT, OK, BAD = "#38bdf8", "#22c55e", "#ef4444"


class RegisterWindow(ctk.CTk):
    def __init__(self, core, cfg):
        super().__init__()
        self.core, self.cfg = core, cfg
        self._msgs = queue.Queue()
        self._busy = False
        self._school_ids = {}           # label tampilan -> school_id
        self._school_version = -1
        self._school_visible = False

        self.title("OAMP - Registrasi Wajah")
        self.geometry("440x780+30+30")
        self.minsize(400, 740)
        self.configure(fg_color=BG)
        ctk.set_appearance_mode("dark")

        ctk.CTkLabel(self, text="Registrasi Wajah", font=("Segoe UI", 24, "bold"), text_color=TEXT).pack(pady=(22, 2))
        self.sub = ctk.CTkLabel(self, text="", font=("Segoe UI", 12), text_color=MUTED)
        self.sub.pack()

        self.body = ctk.CTkFrame(self, fg_color=CARD, corner_radius=16)
        self.body.pack(fill="both", expand=True, padx=20, pady=18)

        self._build_idle()
        self._build_form()
        self._build_progress()
        self.show("idle")
        self.after(200, self._tick)

    # ---------------------------------------------------------- frames
    def _build_idle(self):
        f = self.f_idle = ctk.CTkFrame(self.body, fg_color="transparent")
        self.idle_big = ctk.CTkLabel(f, text="Menunggu wajah...", font=("Segoe UI", 22, "bold"), text_color=TEXT)
        self.idle_big.pack(pady=(60, 8))
        self.idle_small = ctk.CTkLabel(f, text="", font=("Segoe UI", 12), text_color=MUTED, wraplength=320)
        self.idle_small.pack()
        ctk.CTkButton(f, text="Daftar anak baru", height=48, font=("Segoe UI", 16, "bold"),
                      command=lambda: self.show("form")).pack(pady=40, padx=30, fill="x")

    def _build_form(self):
        f = self.f_form = ctk.CTkFrame(self.body, fg_color="transparent")
        self.school_box = ctk.CTkFrame(f, fg_color="transparent")       # di-pack hanya bila ada pilihan sekolah
        ctk.CTkLabel(self.school_box, text="Sekolah mana?", font=("Segoe UI", 20, "bold"),
                     text_color=TEXT).pack(pady=(18, 6))
        self.school = ctk.CTkOptionMenu(self.school_box, values=["-"], height=48, font=("Segoe UI", 18),
                                        dropdown_font=("Segoe UI", 16))
        self.school.pack(padx=30, fill="x")
        self.school_hint = ctk.CTkLabel(self.school_box, text="", font=("Segoe UI", 12), text_color=MUTED,
                                        wraplength=340)
        self.school_hint.pack(pady=(4, 0))
        self.name_title = ctk.CTkLabel(f, text="Siapa namamu?", font=("Segoe UI", 20, "bold"), text_color=TEXT)
        self.name_title.pack(pady=(18, 6))
        self.nick = ctk.CTkEntry(f, height=52, font=("Segoe UI", 22), justify="center", placeholder_text="nama panggilan")
        self.nick.pack(padx=30, fill="x")
        self.nick.bind("<Return>", lambda e: self._submit())
        ctk.CTkLabel(f, text="Kelas berapa?", font=("Segoe UI", 20, "bold"), text_color=TEXT).pack(pady=(16, 6))
        self.grade = ctk.CTkOptionMenu(f, values=self.cfg.grades, height=48, font=("Segoe UI", 20),
                                       dropdown_font=("Segoe UI", 18))
        self.grade.set(self.cfg.grades[0])
        self.grade.pack(padx=30, fill="x")
        ctk.CTkLabel(f, text="Laki-laki atau perempuan?", font=("Segoe UI", 20, "bold"), text_color=TEXT).pack(pady=(16, 6))
        self.gender = ctk.CTkSegmentedButton(f, values=["Laki-laki", "Perempuan", "Lewati"], height=44,
                                             font=("Segoe UI", 18))
        self.gender.set("Lewati")
        self.gender.pack(padx=30, fill="x")
        self.form_err = ctk.CTkLabel(f, text="", font=("Segoe UI", 13), text_color=BAD, wraplength=320)
        self.form_err.pack(pady=(14, 0))
        self.btn_go = ctk.CTkButton(f, text="Daftar & rekam wajah", height=50, font=("Segoe UI", 16, "bold"),
                                    command=self._submit)
        self.btn_go.pack(pady=(16, 6), padx=30, fill="x")
        ctk.CTkButton(f, text="Batal", height=36, fg_color="transparent", border_width=1,
                      text_color=MUTED, command=self._cancel).pack(padx=30, fill="x")

    def _build_progress(self):
        f = self.f_prog = ctk.CTkFrame(self.body, fg_color="transparent")
        self.prog_big = ctk.CTkLabel(f, text="", font=("Segoe UI", 22, "bold"), text_color=TEXT, wraplength=330)
        self.prog_big.pack(pady=(70, 10))
        self.prog_small = ctk.CTkLabel(f, text="", font=("Segoe UI", 14), text_color=MUTED, wraplength=330)
        self.prog_small.pack()
        self.bar = ctk.CTkProgressBar(f, mode="indeterminate")
        self.bar.pack(pady=30, padx=40, fill="x")
        self.btn_back = ctk.CTkButton(f, text="Kembali", height=44, command=lambda: self.show("idle"))

    def show(self, name):
        for fr in (self.f_idle, self.f_form, self.f_prog):
            fr.pack_forget()
        {"idle": self.f_idle, "form": self.f_form, "prog": self.f_prog}[name].pack(fill="both", expand=True)
        if name == "form":
            if self.core.schools is not None:
                self.core.schools.refresh_async(max_age=20)
            self._apply_school_choices()
            self.form_err.configure(text="")
            self.nick.delete(0, "end")
            self.gender.set("Lewati")
            self.nick.focus_set()
            self.btn_go.configure(state="normal")
            self.deiconify()
            self.lift()
        if name == "idle":
            self.bar.stop()

    # ---------------------------------------------------------- sekolah
    def _apply_school_choices(self):
        """
        Isi pilihan sekolah dari SchoolDirectory.
        - 0 pilihan : kotak disembunyikan, pendaftaran lewat akun utama (perilaku lama)
        - 1 pilihan : kotak disembunyikan, tetapi sekolah itu tetap dipakai (akun lain mungkin gagal login)
        - 2+ pilihan: kotak "Sekolah mana?" tampil
        """
        choices = self.core.school_choices()
        errors = list(self.core.schools.errors) if self.core.schools is not None else []
        ids, labels = {}, []
        for c in choices:
            label = c["name"] if c["name"] not in ids else f'{c["name"]} ({c["id"]})'
            ids[label] = c["id"]
            labels.append(label)
        self._school_ids = ids
        if labels:
            current = self.school.get()
            self.school.configure(values=labels)
            self.school.set(current if current in ids else labels[0])
        self.school_hint.configure(
            text=("Ada akun sekolah lain yang gagal login. Cek: python -m face_service --check" if errors else ""))
        want_box = len(labels) >= 2
        if want_box and not self._school_visible:
            self.school_box.pack(before=self.name_title, fill="x")
            self._school_visible = True
        elif not want_box and self._school_visible:
            self.school_box.pack_forget()
            self._school_visible = False

    # ---------------------------------------------------------- aksi
    def _cancel(self):
        self.show("idle")

    def _submit(self):
        if self._busy:
            return
        nick, grade = self.nick.get(), self.grade.get()
        gender = {"Laki-laki": "male", "Perempuan": "female"}.get(self.gender.get())
        school_id = self._school_ids.get(self.school.get()) if self._school_ids else None
        try:
            from .core import validate_nick
            validate_nick(nick, self.cfg)
        except ValueError as e:
            self.form_err.configure(text=str(e))
            return
        self._busy = True
        self.btn_go.configure(state="disabled")
        self.show("prog")
        self.btn_back.pack_forget()
        self.prog_big.configure(text="Sebentar ya...", text_color=TEXT)
        self.prog_small.configure(text="")
        self.bar.start()

        def work():
            try:
                res = self.core.register(nick, grade, gender=gender, school_id=school_id, progress=lambda st, m: self._msgs.put(("progress", st, m)))
                self._msgs.put(("finished", True, res))
            except (RegistrationError, ValueError) as e:
                self._msgs.put(("finished", False, str(e)))
            except Exception as e:
                self._msgs.put(("finished", False, f"Error: {e}"))

        threading.Thread(target=work, daemon=True).start()

    # ---------------------------------------------------------- pompa pesan
    def _tick(self):
        try:
            while True:
                ev = self.core.ui_events.get_nowait()
                if ev[0] == "unknown_face" and not self._busy:
                    self.show("form")
        except queue.Empty:
            pass
        try:
            while True:
                m = self._msgs.get_nowait()
                if m[0] == "progress":
                    _, stage, text = m
                    self.prog_big.configure(text={"creating": "Membuat data...", "enroll": "Lihat ke kamera",
                                                  "verifying": "Memeriksa...", "done": "Selesai!",
                                                  "error": "Belum berhasil"}.get(stage, stage))
                    self.prog_small.configure(text=text)
                elif m[0] == "finished":
                    self._busy = False
                    self.bar.stop()
                    if m[1]:
                        self.prog_big.configure(text=f"Halo {m[2]['nick']}!", text_color=OK)
                        self.prog_small.configure(text=f"Kamu sudah terdaftar. UID: {m[2]['uid']}")
                        self.after(3500, lambda: self.show("idle") if not self._busy else None)
                    else:
                        self.prog_big.configure(text="Belum berhasil", text_color=BAD)
                        self.prog_small.configure(text=m[2])
                        self.btn_back.pack(pady=10, padx=40, fill="x")
        except queue.Empty:
            pass

        if self.core.schools is not None and self.core.schools.version != self._school_version:
            self._school_version = self.core.schools.version
            self._apply_school_choices()

        st = self.core.status()
        self.sub.configure(text=f"Kamera: {'terhubung' if st['device_open'] else 'belum terhubung'}   |   Peserta dikenal: {st['known_nicknames']}")
        if self.f_idle.winfo_ismapped():
            if st["state"] == "error":
                self.idle_big.configure(text="Kamera bermasalah", text_color=BAD)
                self.idle_small.configure(text=st["error"])
            else:
                self.idle_big.configure(text="Menunggu wajah...", text_color=TEXT)
                self.idle_small.configure(text="Anak yang sudah terdaftar akan masuk otomatis. Anak baru akan ditawari daftar.")
        self.after(200, self._tick)


def run_ui(core, cfg):
    app = RegisterWindow(core, cfg)
    app.mainloop()
