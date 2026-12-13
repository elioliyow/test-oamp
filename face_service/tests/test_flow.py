"""Uji alur end-to-end TANPA kamera dan TANPA backend asli (FakeDevice + mock backend).
Jalankan dari folder proyek:  python -m unittest face_service.tests.test_flow -v
"""
import enum
import importlib
import json
import os
import sys
import tempfile
import types
import time
import unittest
import urllib.request
from pathlib import Path

from face_service.backend import BackendClient
from face_service.config import Config
from face_service.core import FaceCore, RegistrationError, age_from_grade, validate_nick
from face_service.backend import BackendError
from face_service.device import DeviceError, FakeDevice, RsidDevice
from face_service.local_api import LocalApi
from face_service.schools import SchoolDirectory
from face_service.mock_backend import MockBackend
from face_service.tts import Speaker


def wait_for(cond, timeout=4.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.02)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self.mb = MockBackend().start()
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config()
        self.cfg.backend_url = self.mb.url
        self.cfg.backend_user, self.cfg.backend_pass = "guru", "guru123"
        self.cfg.cache_path = Path(self.tmp.name) / "cache.json"
        self.cfg.absence_seconds = 0.6
        self.cfg.register_cooldown = 0.4
        self.cfg.unknown_window = 3.0
        self.dev = FakeDevice(enroll_delay=0.02)
        self.speaker = Speaker("none")
        self.core = FaceCore(self.cfg, self.dev, BackendClient(self.cfg), self.speaker)
        self.core.start()
        self.assertTrue(wait_for(lambda: self.core.status()["state"] == "idle"))

    def tearDown(self):
        self.core.stop()
        self.mb.stop()
        self.tmp.cleanup()


class TestRegistration(Base):
    def test_happy_path(self):
        progress = []
        res = self.core.register("  elio  ", "6B", progress=lambda s, m: progress.append(s))
        self.assertEqual(res["uid"], "elio1")
        self.assertEqual(res["nick"], "Elio")
        self.assertIn("elio1", self.dev.users)                       # wajah ada di kamera
        self.assertEqual(self.mb.state.participants["elio1"]["grade"], "6B")   # peserta ada di server
        self.assertEqual(progress[-1], "done")
        self.assertEqual(self.core.last_event["uid"], "elio1")       # event login terbit
        self.assertTrue(any("Elio" in t for t in self.speaker.spoken))
        self.assertEqual(self.core.state, "idle")

    def test_second_child_same_name_gets_new_uid(self):
        self.core.register("Elio", "6B")
        res = self.core.register("Elio", "5A")
        self.assertEqual(res["uid"], "elio2")

    def test_rollback_when_enroll_fails(self):
        self.dev.fail_enroll = "SomeError"
        with self.assertRaises(RegistrationError):
            self.core.register("Dita", "4C")
        self.assertEqual(self.mb.state.participants, {})             # peserta dihapus lagi
        self.assertEqual(self.dev.users, set())

    def test_rollback_on_duplicate_face(self):
        self.dev.fail_enroll = "duplicate"
        with self.assertRaises(RegistrationError) as cm:
            self.core.register("Dita", "4C")
        self.assertEqual(cm.exception.phrase, "duplicate")
        self.assertEqual(self.mb.state.participants, {})

    def test_loop_resumes_after_registration(self):
        self.core.register("Rafi", "3A")
        self.assertTrue(wait_for(lambda: self.core.status()["state"] == "idle"))
        before = self.core.seq
        time.sleep(self.cfg.absence_seconds + 0.2)
        self.dev.inject("match", "rafi1")
        self.assertTrue(wait_for(lambda: self.core.seq > before))

    def test_backend_down(self):
        self.mb.stop()
        with self.assertRaises(RegistrationError) as cm:
            self.core.register("Kiki", "2B")
        self.assertEqual(cm.exception.phrase, "backend_fail")
        self.assertEqual(self.core.state, "idle")

    def test_face_links_optional(self):
        self.cfg.use_face_links = True
        self.core.register("Nina", "1A")
        self.assertIn("nina1", self.mb.state.face_links)

    def test_validation(self):
        for bad in ("", "a", "x" * 30, "<script>", "el!o"):
            with self.assertRaises(ValueError):
                validate_nick(bad, self.cfg)
        with self.assertRaises(ValueError):
            self.core.register("Elio", "99Z")


class TestRecognition(Base):
    def _seed(self):
        self.core.register("Elio", "6B")
        time.sleep(self.cfg.absence_seconds + 0.2)
        return self.core.seq

    def test_known_child_triggers_login_event_and_greeting(self):
        seq0 = self._seed()
        self.speaker.spoken.clear()
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq0 + 1))
        self.assertEqual(self.core.last_event["uid"], "elio1")
        self.assertEqual(self.core.last_event["nick"], "Elio")
        self.assertTrue(wait_for(lambda: any("Elio" in t for t in self.speaker.spoken)))

    def test_same_child_still_sitting_is_not_greeted_again(self):
        seq0 = self._seed()
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq0 + 1))
        for _ in range(5):
            self.dev.inject("match", "elio1")
            time.sleep(0.05)
        time.sleep(0.2)
        self.assertEqual(self.core.seq, seq0 + 1)

    def test_returns_after_absence(self):
        seq0 = self._seed()
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq0 + 1))
        time.sleep(self.cfg.absence_seconds + 0.2)
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq0 + 2))

    def test_no_login_while_playing(self):
        seq0 = self._seed()
        self.core.set_playing(True)
        self.dev.inject("match", "elio1")
        time.sleep(0.3)
        self.assertEqual(self.core.seq, seq0)
        self.core.set_playing(False)

    def test_unknown_face_offers_registration_once(self):
        for _ in range(3):
            self.dev.inject("unknown")
        self.assertTrue(wait_for(lambda: not self.core.ui_events.empty()))
        self.assertEqual(self.core.ui_events.get_nowait()[0], "unknown_face")
        for _ in range(3):                     # masih cooldown -> tidak menawarkan lagi
            self.dev.inject("unknown")
        time.sleep(0.2)
        self.assertTrue(self.core.ui_events.empty())

    def test_backend_down_falls_back_to_cache(self):
        seq0 = self._seed()
        self.mb.stop()
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq0 + 1))
        self.assertEqual(self.core.last_event["nick"], "Elio")


class TestPluginBridge(Base):
    def test_plugin_poll_uid_through_local_api(self):
        api = LocalApi(self.core, "127.0.0.1", 0, debug_device=self.dev)
        api.start()
        try:
            import plugins.face_id as fid
            importlib.reload(fid)
            fid._BASE = f"http://127.0.0.1:{api.port}"
            fid._POLL_EVERY = 0.05
            self.assertIsNone(fid.poll_uid())             # belum ada event
            self.core.register("Elio", "6B")              # menerbitkan event
            got = None
            for _ in range(60):
                got = fid.poll_uid()
                if got:
                    break
                time.sleep(0.05)
            self.assertEqual(got, "elio1")
            self.assertIsNone(fid.poll_uid())             # sekali pakai
            # plugin memberi tahu "sedang main"
            fid.FaceIdPlugin().handle("level_start", {})
            self.assertTrue(self.core.status()["playing"])
            fid.FaceIdPlugin().handle("test_finished", {})
            self.assertFalse(self.core.status()["playing"])
            st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{api.port}/status").read())
            self.assertEqual(st["state"], "idle")
        finally:
            api.stop()



# ---------------------------------------------------------------------------
# RsidDevice diuji terhadap rsid_py tiruan yang bentuk API-nya SAMA dengan hasil
# help(rsid_py.FaceAuthenticator) dari build 0.25.0 milik pengguna.
def make_fake_rsid_py(log):
    class AuthenticateStatus(enum.Enum):
        Success = 0
        Forbidden = 1
        NoFaceDetected = 2
        SpoofDetected = 3

    class EnrollStatus(enum.Enum):
        Success = 0
        DuplicateFaceprints = 1

    class FaceAuthenticator:
        def __init__(self, *args):
            log["ctor_args"] = args
            self.users = ["elio"]

        def connect(self, port):
            log["port"] = port

        def disconnect(self):
            log["disconnected"] = True

        def authenticate_loop(self, on_result=None, on_hint=None, on_faces=None):
            on_hint(AuthenticateStatus.NoFaceDetected)
            on_result(AuthenticateStatus.Success, "elio")
            on_result(AuthenticateStatus.Forbidden, "")
            on_result(AuthenticateStatus.SpoofDetected, "")
            on_result(AuthenticateStatus.NoFaceDetected, "")

        def enroll(self, on_result=None, on_progress=None, on_hint=None, on_faces=None, *, user_id):
            on_progress("Center")
            self.users.append(user_id)
            on_result(EnrollStatus.Success)

        def cancel(self):
            log["cancelled"] = True

        def query_user_ids(self):
            return list(self.users)

        def remove_user(self, user_id):
            self.users.remove(user_id)

    m = types.ModuleType("rsid_py")
    m.AuthenticateStatus, m.EnrollStatus, m.FaceAuthenticator = AuthenticateStatus, EnrollStatus, FaceAuthenticator
    m.discover_devices = lambda: ["\\\\.\\COM10"]
    return m


class TestRsidDeviceApi(unittest.TestCase):
    def setUp(self):
        self.log = {}
        self._old = sys.modules.get("rsid_py", "absent")
        sys.modules["rsid_py"] = make_fake_rsid_py(self.log)
        self._env = os.environ.pop("FACE_COM", None)

    def tearDown(self):
        if self._old == "absent":
            sys.modules.pop("rsid_py", None)
        else:
            sys.modules["rsid_py"] = self._old
        os.environ.pop("FACE_COM", None)
        if self._env is not None:
            os.environ["FACE_COM"] = self._env

    def test_connect_uses_port_string_without_serialconfig(self):
        d = RsidDevice()
        d.open()
        self.assertEqual(self.log["port"], "\\\\.\\COM10")
        self.assertEqual(self.log["ctor_args"], ())
        self.assertTrue(d.is_open)
        d.close()
        self.assertTrue(self.log["disconnected"])
        self.assertFalse(d.is_open)

    def test_face_com_override_is_normalized(self):
        os.environ["FACE_COM"] = "com12"
        d = RsidDevice()
        d.open()
        self.assertEqual(self.log["port"], "\\\\.\\COM12")

    def test_auth_loop_maps_statuses(self):
        d = RsidDevice()
        d.open()
        got = []
        d.run_auth_loop(lambda kind, uid: got.append((kind, uid)))
        self.assertEqual(got, [("match", "elio"), ("unknown", None), ("spoof", None), ("other", None)])

    def test_unknown_status_names_configurable(self):
        os.environ["FACE_UNKNOWN_STATUSES"] = "NoFaceDetected"
        try:
            d = RsidDevice()
        finally:
            del os.environ["FACE_UNKNOWN_STATUSES"]
        d.open()
        got = []
        d.run_auth_loop(lambda kind, uid: got.append(kind))
        self.assertEqual(got, ["match", "other", "spoof", "unknown"])

    def test_enroll_and_query_and_remove(self):
        d = RsidDevice()
        d.open()
        ok, detail = d.enroll("budi1")
        self.assertTrue(ok, detail)
        self.assertIn("budi1", d.query_user_ids())
        d.remove_user("budi1")
        self.assertNotIn("budi1", d.query_user_ids())

    def test_missing_module_gives_actionable_message(self):
        sys.modules["rsid_py"] = None          # memicu ImportError
        with self.assertRaises(DeviceError) as cm:
            RsidDevice().open()
        self.assertIn("rsid_py", str(cm.exception))
        self.assertIn(".pyd", str(cm.exception))


class TestBackendMessages(unittest.TestCase):
    def test_connection_refused_message_is_actionable(self):
        cfg = Config()
        cfg.backend_url, cfg.backend_user, cfg.backend_pass = "http://127.0.0.1:1", "guru", "guru123"
        with self.assertRaises(BackendError) as cm:
            BackendClient(cfg, timeout=1.0).register_participant("Budi", "4A")
        self.assertIn("tidak aktif", str(cm.exception))
        self.assertIn("API_SERVER_URL", str(cm.exception))

    def test_wrong_password_message(self):
        mb = MockBackend().start()
        try:
            cfg = Config()
            cfg.backend_url, cfg.backend_user, cfg.backend_pass = mb.url, "guru", "salah"
            with self.assertRaises(BackendError) as cm:
                BackendClient(cfg).register_participant("Budi", "4A")
            msg = str(cm.exception)
            self.assertIn("FACE_PASS", msg)
            self.assertIn("'guru'", msg)               # user yang dicoba terlihat
            self.assertIn(mb.url, msg)                  # server yang menjawab terlihat
            self.assertIn("401", msg)
        finally:
            mb.stop()


class TestMockPersistence(unittest.TestCase):
    def test_participants_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "db.json"
            cfg = Config()
            cfg.backend_user, cfg.backend_pass = "guru", "guru123"
            mb = MockBackend(db_path=db).start()
            cfg.backend_url = mb.url
            made = BackendClient(cfg).register_participant("Sari", "5A")
            mb.stop()
            mb2 = MockBackend(db_path=db).start()
            try:
                cfg.backend_url = mb2.url
                got = BackendClient(cfg).get_participant(made["uid"])
                self.assertEqual(got["name"], "Sari")
                again = BackendClient(cfg).register_participant("Sari", "5A")
                self.assertNotEqual(again["uid"], made["uid"])      # id tidak dipakai ulang
            finally:
                mb2.stop()


class TestAgeAndGender(Base):
    def test_age_from_grade(self):
        self.assertEqual(age_from_grade("4A"), 10)
        self.assertEqual(age_from_grade("1D"), 7)
        self.assertEqual(age_from_grade("6B", base=6), 12)
        self.assertEqual(age_from_grade("5", base=5), 10)
        self.assertIsNone(age_from_grade("TK"))
        self.assertIsNone(age_from_grade("4A", base=0))     # 0 = jangan isi usia
        self.assertIsNone(age_from_grade(None))

    def test_registration_stores_age_from_grade_and_gender(self):
        res = self.core.register("Budi", "4A", gender="male")
        p = self.mb.state.participants[res["uid"]]
        self.assertEqual((p["age"], p["gender"]), (10, "male"))
        self.assertEqual((res["age"], res["gender"]), (10, "male"))

    def test_gender_is_optional_and_invalid_value_ignored(self):
        r1 = self.core.register("Sari", "3B")
        self.assertEqual(self.mb.state.participants[r1["uid"]]["gender"], "")
        r2 = self.core.register("Tono", "3B", gender="lainnya")
        self.assertEqual(self.mb.state.participants[r2["uid"]]["gender"], "")

    def test_age_base_zero_leaves_age_empty(self):
        self.cfg.age_base = 0
        res = self.core.register("Dewi", "4A")
        self.assertEqual(self.mb.state.participants[res["uid"]]["age"], 0)

    def test_game_lookup_returns_age_and_gender(self):
        res = self.core.register("Rani", "5C", gender="female")
        got = BackendClient(self.cfg).get_participant(res["uid"])
        self.assertEqual((got["name"], got["age"], got["gender"]), ("Rani", 11, "female"))


class TestPluginOnline(unittest.TestCase):
    def test_online_false_when_disabled_and_start_event(self):
        import plugins.face_id as fid
        os.environ["FACE_ID"] = "off"
        try:
            self.assertFalse(fid.online())
        finally:
            del os.environ["FACE_ID"]
        posted = []
        orig = fid._http
        fid._http = lambda method, path, body=None, timeout=0.6: posted.append((path, body)) or {}
        try:
            fid.FaceIdPlugin().handle("face_start", {})
            fid.FaceIdPlugin().handle("test_finished", {})
        finally:
            fid._http = orig
        self.assertEqual(posted, [("/state", {"playing": True}), ("/state", {"playing": False})])


class TestFaceServiceRestart(Base):
    """Regresi: setelah face_service dinyalakan ulang, game tetap menerima login wajah."""

    def _poll_until(self, fid, tries=40):
        for _ in range(tries):
            try:
                fid._poll_once()
            except Exception:
                pass
            got = fid.poll_uid()
            if got:
                return got
            time.sleep(0.02)
        return None

    def test_login_still_delivered_after_face_service_restart(self):
        import plugins.face_id as fid
        importlib.reload(fid)
        api1 = LocalApi(self.core, "127.0.0.1", 0, debug_device=self.dev)
        api1.start()
        try:
            fid._BASE = f"http://127.0.0.1:{api1.port}"
            for name in ("Aa", "Bb", "Cc"):                       # nomor seq game naik ke 3
                self.core.register(name, "4A")
                self.assertIsNotNone(self._poll_until(fid))
            self.assertEqual(fid._after, 3)
        finally:
            api1.stop()

        # face_service "dimatikan lalu dinyalakan lagi": core baru, nomor seq mulai dari 0
        dev2 = FakeDevice(enroll_delay=0.02)
        core2 = FaceCore(self.cfg, dev2, BackendClient(self.cfg), self.speaker)
        core2.start()
        api2 = LocalApi(core2, "127.0.0.1", 0, debug_device=dev2)
        api2.start()
        try:
            self.assertTrue(wait_for(lambda: core2.status()["state"] == "idle"))
            self.assertNotEqual(core2.boot, self.core.boot)
            fid._BASE = f"http://127.0.0.1:{api2.port}"
            res = core2.register("Dd", "4A")
            self.assertEqual(core2.last_event["seq"], 1)           # <= 3: dulu ini dibuang diam-diam
            self.assertEqual(self._poll_until(fid), res["uid"])
        finally:
            api2.stop()
            core2.stop()

    def test_old_face_service_without_boot_still_recovers_via_seq(self):
        import plugins.face_id as fid
        importlib.reload(fid)
        fid._after = 5
        answers = [{"seq": 1, "event": None},
                   {"seq": 1, "event": {"seq": 1, "uid": "x1", "nick": "X", "ts": time.time()}}]
        fid._http = lambda *a, **k: answers.pop(0)
        fid._poll_once()                        # seq 1 < 5 -> terdeteksi restart, reset
        self.assertEqual(fid._after, 0)
        fid._poll_once()
        self.assertEqual(fid.poll_uid(), "x1")


class TestRearmAfterPlaying(Base):
    """Regresi: setelah main lalu kembali ke layar input, anak yang masih di depan kamera harus dikenali lagi."""

    def _seed_and_arrive(self):
        self.core.register("Elio", "6B")
        time.sleep(self.cfg.absence_seconds + 0.2)
        seq0 = self.core.seq
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq0 + 1))
        return seq0 + 1

    def test_without_rearm_child_who_stays_is_not_detected_again(self):
        seq = self._seed_and_arrive()
        self.core.set_playing(True)
        for _ in range(4):                       # anak terlihat terus selama main
            self.dev.inject("match", "elio1")
            time.sleep(0.05)
        self.core.set_playing(False)             # perilaku lama: hanya status main dimatikan
        self.dev.inject("match", "elio1")
        time.sleep(0.3)
        self.assertEqual(self.core.seq, seq)     # <- inilah keluhan: tidak dikenali lagi

    def test_rearm_detects_child_again_after_short_delay(self):
        seq = self._seed_and_arrive()
        self.core.set_playing(True)
        for _ in range(4):
            self.dev.inject("match", "elio1")
            time.sleep(0.05)
        self.cfg.rearm_delay = 0.4
        self.core.set_playing(False, rearm=True)
        self.dev.inject("match", "elio1")        # masih dalam jeda: diabaikan
        time.sleep(0.15)
        self.assertEqual(self.core.seq, seq)
        time.sleep(0.4)
        self.dev.inject("match", "elio1")        # jeda selesai: kedatangan baru
        self.assertTrue(wait_for(lambda: self.core.seq == seq + 1))
        self.assertEqual(self.core.last_event["uid"], "elio1")

    def test_rearm_clears_stuck_playing_flag(self):
        seq = self._seed_and_arrive()
        self.core.set_playing(True)              # game ditutup di tengah tes: test_finished tidak pernah datang
        self.assertTrue(self.core.status()["playing"])
        self.cfg.rearm_delay = 0.1
        self.core.set_playing(False, rearm=True)
        self.assertFalse(self.core.status()["playing"])
        time.sleep(0.2)
        self.dev.inject("match", "elio1")
        self.assertTrue(wait_for(lambda: self.core.seq == seq + 1))

    def test_plugin_face_wait_posts_rearm(self):
        import plugins.face_id as fid
        posted = []
        orig = fid._http
        fid._http = lambda method, path, body=None, timeout=0.6: posted.append((path, body)) or {}
        try:
            fid.FaceIdPlugin().handle("face_wait", {})
        finally:
            fid._http = orig
        self.assertEqual(posted, [("/state", {"playing": False, "rearm": True})])

    def test_rearm_works_through_local_api(self):
        api = LocalApi(self.core, "127.0.0.1", 0, debug_device=self.dev)
        api.start()
        try:
            self.core.set_playing(True)
            req = urllib.request.Request(f"http://127.0.0.1:{api.port}/state", method="POST",
                                         data=json.dumps({"playing": False, "rearm": True}).encode(),
                                         headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req).read()
            self.assertFalse(self.core.status()["playing"])
            self.assertGreater(self.core._arrival_not_before, 0)
        finally:
            api.stop()


class TestEnvPrecedence(unittest.TestCase):
    def test_env_file_wins_over_stale_terminal_variables(self):
        from face_service.config import load_env_file
        with tempfile.TemporaryDirectory() as tmp:
            env = Path(tmp) / ".env"
            env.write_text("FACE_USER=kiosk\nFACE_PASS=rahasia\nFACE_TEST_ONLY=1\n", encoding="utf-8")
            old = {k: os.environ.get(k) for k in ("FACE_USER", "FACE_PASS", "FACE_TEST_ONLY")}
            os.environ["FACE_USER"], os.environ["FACE_PASS"] = "guru", "guru123"   # sisa sesi lama
            os.environ.pop("FACE_TEST_ONLY", None)
            try:
                overridden = load_env_file(env)
                self.assertEqual(sorted(overridden), ["FACE_PASS", "FACE_USER"])
                self.assertEqual((os.environ["FACE_USER"], os.environ["FACE_PASS"]), ("kiosk", "rahasia"))
                self.assertEqual(os.environ["FACE_TEST_ONLY"], "1")
            finally:
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_missing_env_file_is_harmless(self):
        from face_service.config import load_env_file
        self.assertEqual(load_env_file(Path("/nonexistent/.env")), [])


class TestSchoolChoice(unittest.TestCase):
    """Dua sekolah = dua akun guru. Sekolah peserta ditentukan akun yang mendaftarkannya (seperti backend asli)."""

    def setUp(self):
        accounts = {
            "kiosk_uswah": {"password": "pw1", "school_id": 1, "school_name": "SDIT Al Uswah Surabaya"},
            "kiosk_menur": {"password": "pw2", "school_id": 2, "school_name": "SDN Menur Pumpungan IV"},
        }
        self.mb = MockBackend(accounts=accounts).start()
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = Config()
        self.cfg.backend_url = self.mb.url
        self.cfg.backend_user, self.cfg.backend_pass = "kiosk_uswah", "pw1"
        self.cfg.extra_accounts = [("kiosk_menur", "pw2")]
        self.cfg.cache_path = Path(self.tmp.name) / "cache.json"
        self.cfg.absence_seconds, self.cfg.register_cooldown = 0.6, 0.2
        self.dev = FakeDevice(enroll_delay=0.02)
        self.core = FaceCore(self.cfg, self.dev, BackendClient(self.cfg), Speaker("none"))
        self.core.schools = SchoolDirectory(self.cfg)
        self.core.schools.refresh()
        self.core.start()
        self.assertTrue(wait_for(lambda: self.core.status()["state"] == "idle"))

    def tearDown(self):
        self.core.stop()
        self.mb.stop()
        self.tmp.cleanup()

    def test_choices_come_from_server_login(self):
        self.assertEqual([c["name"] for c in self.core.school_choices()],
                         ["SDIT Al Uswah Surabaya", "SDN Menur Pumpungan IV"])
        self.assertEqual({c["id"] for c in self.core.school_choices()}, {1, 2})

    def test_registered_under_the_chosen_school(self):
        r1 = self.core.register("Budi", "4A", school_id=1)
        time.sleep(self.cfg.register_cooldown + 0.1)
        r2 = self.core.register("Sari", "4B", school_id=2)
        parts = self.mb.state.participants
        self.assertEqual(parts[r1["uid"]]["school_id"], 1)
        self.assertEqual(parts[r2["uid"]]["school_id"], 2)
        self.assertEqual(r1["uid"], "budi1")           # sekolah biasa: nomor biasa
        self.assertEqual(r2["uid"], "sari01")          # sekolah id 2: dua digit, seperti backend asli

    def test_no_school_given_uses_main_account(self):
        r = self.core.register("Dewi", "4A")
        self.assertEqual(self.mb.state.participants[r["uid"]]["school_id"], 1)

    def test_unknown_school_is_rejected_before_touching_anything(self):
        with self.assertRaises(RegistrationError) as cm:
            self.core.register("Tono", "4A", school_id=99)
        self.assertIn("FACE_USER_n", str(cm.exception))
        self.assertEqual(self.mb.state.participants, {})
        self.assertEqual(self.dev.users, set())

    def test_rollback_on_school_two_leaves_nothing_behind(self):
        self.dev.fail_enroll = "SomeError"
        with self.assertRaises(RegistrationError):
            self.core.register("Rina", "4A", school_id=2)
        self.assertEqual(self.mb.state.participants, {})
        self.assertEqual(self.dev.users, set())

    def test_bad_password_and_admin_account_are_reported_not_fatal(self):
        cfg = Config()
        cfg.backend_url = self.mb.url
        cfg.backend_user, cfg.backend_pass = "kiosk_uswah", "pw1"
        cfg.extra_accounts = [("kiosk_menur", "SALAH"), ("tidak_ada", "x")]
        sd = SchoolDirectory(cfg)
        sd.refresh()
        self.assertEqual([c["id"] for c in sd.choices()], [1])           # akun yang benar tetap jalan
        self.assertEqual(len(sd.errors), 2)
        self.assertTrue(any("kiosk_menur" in e and "401" in e for e in sd.errors))

    def test_account_without_school_is_skipped(self):
        self.mb.state.accounts["kiosk_menur"]["school_id"] = None
        sd = SchoolDirectory(self.cfg)
        sd.refresh()
        self.assertEqual([c["id"] for c in sd.choices()], [1])
        self.assertTrue(any("tidak punya sekolah" in e for e in sd.errors))

    def test_two_accounts_for_same_school_do_not_duplicate_choice(self):
        self.mb.state.accounts["kiosk_menur"]["school_id"] = 1
        self.mb.state.accounts["kiosk_menur"]["school_name"] = "SDIT Al Uswah Surabaya"
        sd = SchoolDirectory(self.cfg)
        sd.refresh()
        self.assertEqual(len(sd.choices()), 1)
        self.assertTrue(any("sama" in e for e in sd.errors))

    def test_refresh_async_bumps_version(self):
        sd = SchoolDirectory(self.cfg)
        v0 = sd.version
        sd.refresh_async()
        self.assertTrue(wait_for(lambda: sd.version > v0))
        v1 = sd.version
        sd.refresh_async(max_age=60)                       # baru saja di-refresh: dilewati
        time.sleep(0.2)
        self.assertEqual(sd.version, v1)


class TestConfigAccounts(unittest.TestCase):
    def test_extra_accounts_read_from_env(self):
        keys = ["FACE_USER", "FACE_PASS", "FACE_USER_2", "FACE_PASS_2", "FACE_USER_3", "FACE_PASS_3"]
        old = {k: os.environ.get(k) for k in keys}
        try:
            os.environ.update({"FACE_USER": "a", "FACE_PASS": "pa", "FACE_USER_2": "b", "FACE_PASS_2": "pb"})
            os.environ.pop("FACE_USER_3", None)
            os.environ.pop("FACE_PASS_3", None)
            c = Config.load()
            self.assertEqual(c.accounts(), [("a", "pa"), ("b", "pb")])
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_no_account_means_empty_list(self):
        c = Config()
        self.assertEqual(c.accounts(), [])


class _Box:
    def __init__(self):
        self.visible = False

    def pack(self, **kw):
        self.visible = True

    def pack_forget(self):
        self.visible = False


class _Menu:
    def __init__(self):
        self.values, self.value = ["-"], "-"

    def configure(self, **kw):
        self.values = kw.get("values", self.values)

    def set(self, v):
        self.value = v

    def get(self):
        return self.value


class _Hint:
    text = ""

    def configure(self, **kw):
        self.text = kw.get("text", self.text)


class TestSchoolBoxInForm(unittest.TestCase):
    """Logika kotak 'Sekolah mana?' di jendela registrasi (tanpa menampilkan jendela)."""

    @classmethod
    def setUpClass(cls):
        try:
            import customtkinter  # noqa: F401
            cls._stubbed = False
        except ImportError:
            stub = types.ModuleType("customtkinter")
            stub.CTk = type("CTk", (), {})
            sys.modules["customtkinter"] = stub
            cls._stubbed = True
        sys.modules.pop("face_service.ui", None)
        from face_service.ui import RegisterWindow
        cls.RW = RegisterWindow

    @classmethod
    def tearDownClass(cls):
        sys.modules.pop("face_service.ui", None)
        if cls._stubbed:
            sys.modules.pop("customtkinter", None)

    def make(self, choices, errors=()):
        me = types.SimpleNamespace()
        me.core = types.SimpleNamespace(
            school_choices=lambda: choices,
            schools=types.SimpleNamespace(errors=list(errors)))
        me.school_box, me.school, me.school_hint = _Box(), _Menu(), _Hint()
        me.name_title = object()
        me._school_ids, me._school_visible = {}, False
        return me

    def apply(self, me):
        self.RW._apply_school_choices(me)

    def test_two_schools_show_the_box(self):
        me = self.make([{"id": 1, "name": "SDIT Al Uswah Surabaya"}, {"id": 2, "name": "SDN Menur Pumpungan IV"}])
        self.apply(me)
        self.assertTrue(me.school_box.visible)
        self.assertEqual(me.school.values, ["SDIT Al Uswah Surabaya", "SDN Menur Pumpungan IV"])
        self.assertEqual(me.school.value, "SDIT Al Uswah Surabaya")
        self.assertEqual(me._school_ids["SDN Menur Pumpungan IV"], 2)

    def test_one_school_hides_box_but_still_sends_that_school(self):
        me = self.make([{"id": 2, "name": "SDN Menur Pumpungan IV"}], errors=["kiosk: gagal"])
        self.apply(me)
        self.assertFalse(me.school_box.visible)
        self.assertEqual(list(me._school_ids.values()), [2])         # akun utama mungkin gagal, jadi tetap pakai ini
        self.assertIn("--check", me.school_hint.text)

    def test_no_schools_keeps_old_behaviour(self):
        me = self.make([])
        self.apply(me)
        self.assertFalse(me.school_box.visible)
        self.assertEqual(me._school_ids, {})

    def test_selection_survives_refresh_and_duplicate_names_are_disambiguated(self):
        two = [{"id": 1, "name": "A"}, {"id": 2, "name": "B"}]
        me = self.make(two)
        self.apply(me)
        me.school.set("B")
        self.apply(me)
        self.assertEqual(me.school.value, "B")
        me2 = self.make([{"id": 1, "name": "Sama"}, {"id": 2, "name": "Sama"}])
        self.apply(me2)
        self.assertEqual(sorted(me2._school_ids), ["Sama", "Sama (2)"])

    def test_box_hides_again_when_choices_drop_to_none(self):
        me = self.make([{"id": 1, "name": "A"}, {"id": 2, "name": "B"}])
        self.apply(me)
        me.core.school_choices = lambda: []
        self.apply(me)
        self.assertFalse(me.school_box.visible)


if __name__ == "__main__":
    unittest.main()
