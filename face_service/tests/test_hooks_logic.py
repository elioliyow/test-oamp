"""
Menguji LOGIKA hook login-wajah di InputScreen (plugins/install_hooks.py) dengan widget tiruan.
Yang diuji: alur data (verifikasi UID, pengisian STATE dan form, hitung mundur, mulai otomatis, batal).
Yang TIDAK diuji: tampilan Tkinter sungguhan (tata letak/warna).
"""
import os
import types
import unittest

from plugins import install_hooks as ih


class W:
    """Widget tiruan."""
    def __init__(self, master=None, **kw):
        self.master, self.kw, self.visible, self.text = master, dict(kw), True, ""

    def grid(self, *a, **k):
        self.visible = True

    def grid_remove(self):
        self.visible = False

    def grid_columnconfigure(self, *a, **k):
        pass

    def configure(self, **k):
        self.kw.update(k)

    def insert(self, i, t):
        self.text += t

    def delete(self, a, b):
        self.text = ""

    def get(self):
        return self.text

    def set(self, v):
        self.text = v


class CTK:
    CTkFrame = CTkLabel = CTkButton = staticmethod(lambda master=None, **kw: W(master, **kw))


class CLR:
    MUTED, SUCCESS, DANGER, TEXT, SUBTLE_BORDER = "muted", "ok", "bad", "text", "border"


class FONT:
    P = "Segoe UI"


class STATE:
    current_participant_uid, nick_name, age_range_code, gender_code, current_mode = "", "", 0, "", "training"

    @classmethod
    def reset_participant(cls):
        cls.current_participant_uid, cls.nick_name, cls.age_range_code, cls.gender_code = "", "", 0, ""


def _hook(name_part):
    return next(h for h in ih.HOOKS if h["file"] == "ui/input_screen.py" and name_part in h["name"])


def build_screen_class(env):
    methods = "\n".join(("    " + l) if l else "" for l in _hook("login wajah otomatis")["block"])
    on_start = "\n".join("        " + l for l in _hook("_on_start")["block"])
    src = (f"class Screen:\n{methods}\n"
           f"    def _on_start(self):\n{on_start}\n        self.normal_start = True\n")
    env["Screen"] = None
    exec(src, env)
    return env["Screen"]


class TestFaceLoginLogic(unittest.TestCase):
    def setUp(self):
        STATE.reset_participant()
        STATE.current_mode = "training"
        self.emitted, self.verify_calls = [], []
        self.poll_queue, self.online = [], True
        env = {
            "customtkinter": CTK, "CLR": CLR, "FONT": FONT, "STATE": STATE,
            "verify_participant": lambda uid, callback: self.verify_calls.append((uid, callback)),
            "_plugin_poll_face_uid": lambda: self.poll_queue.pop(0) if self.poll_queue else None,
            "_plugin_face_online": lambda: self.online,
            "_plugin_emit": lambda ev, **k: self.emitted.append((ev, k)),
        }
        Screen = build_screen_class(env)
        s = Screen()
        s._face_uid, s._face_banner, s._face_idle_text = "", None, None
        s._cek_in_progress, s.destroyed, s.normal_start, s.cek_uid_called = False, False, False, False
        s.scheduled = []
        s.after = lambda ms, fn: s.scheduled.append((ms, fn))
        s.destroy = lambda: setattr(s, "destroyed", True)
        card = W()
        s._name_entry, s._age_entry, s._gender_entry = W(card), W(card), W(card)
        s._gender_entry.set("Pilih jenis kelamin")
        s._uid_entry = W()
        s._cek_uid = lambda: setattr(s, "cek_uid_called", True)
        self.s = s
        self._old_secs = os.environ.pop("FACE_AUTOSTART_SECONDS", None)

    def tearDown(self):
        os.environ.pop("FACE_AUTOSTART_SECONDS", None)
        if self._old_secs is not None:
            os.environ["FACE_AUTOSTART_SECONDS"] = self._old_secs

    def run_ms(self, ms):
        """Jalankan semua callback terjadwal dengan jeda == ms (mensimulasikan waktu berjalan)."""
        todo = [x for x in self.s.scheduled if x[0] == ms]
        self.s.scheduled = [x for x in self.s.scheduled if x[0] != ms]
        for _, fn in todo:
            fn()
        return len(todo)

    def login(self, data=None, ok=True):
        self.poll_queue.append("budi1")
        self.s._face_poll()
        self.assertEqual(self.verify_calls[-1][0], "budi1")
        self.verify_calls[-1][1](ok, data if data is not None else
                                 {"data": {"name": "Budi", "age": 10, "gender": "male"}})
        self.run_ms(0)

    def banner(self):
        return self.s._face_banner.kw["text"]

    def test_full_flow_autostarts_after_countdown(self):
        self.login()
        self.assertEqual(STATE.current_participant_uid, "budi1")
        self.assertEqual((STATE.nick_name, STATE.age_range_code, STATE.gender_code), ("Budi", 10, "male"))
        self.assertEqual(self.s._name_entry.text, "Budi")
        self.assertEqual(self.s._age_entry.text, "10")
        self.assertEqual(self.s._gender_entry.text, "Laki-laki")
        self.assertIn("Halo, Budi", self.banner())
        self.assertIn("3", self.banner())
        for _ in range(3):
            self.assertFalse(self.s.destroyed)
            self.run_ms(1000)
        self.assertTrue(self.s.destroyed)
        self.assertFalse(self.s.normal_start)                      # form manual dilewati
        self.assertEqual(STATE.current_participant_uid, "budi1")   # UID tetap terbawa ke game
        self.assertEqual(self.emitted, [("face_start", {"uid": "budi1", "nick": "Budi"})])

    def test_unknown_uid_shows_error_and_does_not_login(self):
        self.login(data={}, ok=False)
        self.assertEqual(STATE.current_participant_uid, "")
        self.assertEqual(self.s._face_uid, "")
        self.assertEqual(self.s._face_banner.kw["text_color"], CLR.DANGER)
        self.assertIn("tidak ada di server", self.banner())
        self.assertFalse(self.s.scheduled and any(ms == 1000 for ms, _ in self.s.scheduled))

    def test_cancel_stops_countdown_and_clears_state(self):
        self.login()
        self.s._face_cancel_login()
        self.assertEqual(STATE.current_participant_uid, "")
        self.assertEqual(self.s._name_entry.text, "")
        self.run_ms(1000)
        self.assertFalse(self.s.destroyed)

    def test_competition_uses_builtin_uid_flow_without_autostart(self):
        STATE.current_mode = "competition"
        self.login()
        self.assertTrue(self.s.cek_uid_called)
        self.assertEqual(self.s._uid_entry.text, "budi1")
        self.assertEqual(self.run_ms(1000), 0)
        self.assertFalse(self.s.destroyed)

    def test_autostart_disabled_waits_for_button(self):
        os.environ["FACE_AUTOSTART_SECONDS"] = "0"
        self.login()
        self.assertEqual(self.run_ms(1000), 0)
        self.assertIn("Tekan tombol Mulai", self.banner())
        self.s._on_start()                      # tombol ditekan
        self.assertTrue(self.s.destroyed)
        self.assertFalse(self.s.normal_start)

    def test_state_reset_elsewhere_returns_to_waiting(self):
        self.login()
        STATE.reset_participant()               # mis. mode diganti di layar
        self.s._face_poll()
        self.assertEqual(self.s._face_uid, "")

    def test_offline_banner_and_online_banner(self):
        self.online = False
        self.s._face_poll()
        self.assertIn("belum jalan", self.banner())
        self.online = True
        self.s._face_poll()
        self.assertIn("duduk di depan kamera", self.banner())

    def test_missing_age_is_flagged_but_still_starts(self):
        self.login(data={"data": {"name": "Sari", "age": 0}})
        self.assertIn("usia belum tercatat", self.banner())
        for _ in range(3):
            self.run_ms(1000)
        self.assertTrue(self.s.destroyed)

    def test_normal_start_unchanged_without_face_login(self):
        self.s._on_start()
        self.assertTrue(self.s.normal_start)
        self.assertFalse(self.s.destroyed)

    def test_poll_does_not_stack_logins(self):
        self.poll_queue.extend(["a1", "b1"])
        self.s._face_poll()
        self.assertEqual(len(self.verify_calls), 1)
        self.s._face_poll()                     # verifikasi pertama belum selesai
        self.assertEqual(len(self.verify_calls), 1)


class TestStartupHook(unittest.TestCase):
    def test_input_screen_announces_it_is_waiting(self):
        blk = "\n".join(_hook("mulai polling wajah")["block"])
        self.assertIn("_plugin_emit('face_wait')", blk)
        self.assertLess(blk.index("face_wait"), blk.index("_face_poll"))


if __name__ == "__main__":
    unittest.main()
