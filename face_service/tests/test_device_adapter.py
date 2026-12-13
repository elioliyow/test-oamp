"""Uji RsidDevice terhadap rsid_py PALSU berbentuk versi lama dan versi baru. Tanpa kamera."""
import sys
import threading
import types
import unittest

from face_service.device import DeviceError, RsidDevice


def _enums(mod):
    class AuthenticateStatus:
        Success = "AuthenticateStatus.Success"
        Forbidden = "AuthenticateStatus.Forbidden"
        NoFaceDetected = "AuthenticateStatus.NoFaceDetected"

    class EnrollStatus:
        Success = "EnrollStatus.Success"

    mod.AuthenticateStatus, mod.EnrollStatus = AuthenticateStatus, EnrollStatus


def make_new_api(script):
    """discover_devices + FaceAuthenticator(device_type, port) + authenticate_loop."""
    m = types.ModuleType("rsid_py")
    _enums(m)
    m.__version__ = "3.6.1"

    class Dev:
        serial_port, device_type, serial_number = "COM7", "F45x", "SN123"

    m.discover_devices = lambda: [Dev()]

    class FA:
        def __init__(self, device_type, port):                 # satu argumen akan TypeError
            self.users, self._cancel = {"elio1"}, threading.Event()

        def __enter__(self): return self
        def __exit__(self, *a): return False

        def authenticate_loop(self, on_result, on_hint):
            for st, uid in script:
                on_result(st, uid)
            self._cancel.wait(2)

        def cancel(self): self._cancel.set()

        def enroll(self, user_id, on_result, on_progress, on_hint):
            on_progress("Center")
            self.users.add(user_id)
            on_result(m.EnrollStatus.Success)

        def query_user_ids(self): return sorted(self.users)
        def remove_user(self, u): self.users.discard(u)

    m.FaceAuthenticator = FA
    return m


def make_old_api(script):
    """Seperti PyPI 0.38.2: tanpa discover_devices, FaceAuthenticator(port), authenticate() sekali jalan, tanpa on_hint."""
    m = types.ModuleType("rsid_py")
    _enums(m)

    class FA:
        def __init__(self, port):                              # dua argumen akan TypeError
            self.port, self.users, self.calls = port, set(), 0

        def __enter__(self): return self
        def __exit__(self, *a): return False

        def authenticate(self, on_result, on_faces=None):      # TIDAK menerima on_hint
            self.calls += 1
            st, uid = script[(self.calls - 1) % len(script)]
            on_result(st, uid)

        def enroll(self, user_id, on_result, on_progress=None, on_faces=None):   # TIDAK menerima on_hint
            self.users.add(user_id)
            on_result(m.EnrollStatus.Success)

        def query_user_ids(self): return sorted(self.users)
        def remove_user(self, u): self.users.discard(u)

    m.FaceAuthenticator = FA
    return m


class Base(unittest.TestCase):
    def tearDown(self):
        sys.modules.pop("rsid_py", None)

    def install(self, mod):
        sys.modules["rsid_py"] = mod

    def collect(self, dev, n, timeout=3):
        got, done = [], threading.Event()

        def cb(kind, uid):
            got.append((kind, uid))
            if len(got) >= n:
                done.set()
                dev.cancel()

        t = threading.Thread(target=dev.run_auth_loop, args=(cb,), daemon=True)
        t.start()
        done.wait(timeout)
        dev.cancel()
        t.join(2)
        return got


class TestNewApi(Base):
    def test_auto_discovery_and_loop(self):
        m = make_new_api([("AuthenticateStatus.Success", "elio1"), ("AuthenticateStatus.Forbidden", None)])
        self.install(m)
        dev = RsidDevice()
        dev.open()
        self.assertTrue(dev.is_open)
        self.assertEqual((dev.port, dev.serial, dev.rsid_version), ("COM7", "SN123", "3.6.1"))
        self.assertEqual(self.collect(dev, 2), [("match", "elio1"), ("unknown", None)])

    def test_enroll_and_query(self):
        self.install(make_new_api([]))
        dev = RsidDevice()
        dev.open()
        self.assertEqual(dev.enroll("budi1"), (True, "Success"))
        self.assertIn("budi1", dev.query_user_ids())
        dev.remove_user("budi1")
        self.assertNotIn("budi1", dev.query_user_ids())


class TestOldApi(Base):
    def test_requires_manual_port(self):
        self.install(make_old_api([]))
        with self.assertRaises(DeviceError) as cm:
            RsidDevice().open()
        self.assertIn("FACE_PORT_COM", str(cm.exception))

    def test_manual_port_and_repeated_authenticate(self):
        m = make_old_api([("AuthenticateStatus.Success", "elio1"), ("AuthenticateStatus.NoFaceDetected", None)])
        self.install(m)
        dev = RsidDevice("COM9")
        dev.open()
        self.assertEqual(dev.port, "COM9")
        self.assertEqual(self.collect(dev, 3), [("match", "elio1"), ("other", None), ("match", "elio1")])

    def test_enroll_without_hint_argument(self):
        self.install(make_old_api([]))
        dev = RsidDevice("COM9")
        dev.open()
        self.assertEqual(dev.enroll("dita1", on_hint=lambda h: None), (True, "Success"))


class TestErrors(Base):
    def test_module_missing(self):
        sys.modules["rsid_py"] = None            # memicu ImportError
        with self.assertRaises(DeviceError) as cm:
            RsidDevice("COM9").open()
        self.assertIn("rsid_py", str(cm.exception))

    def test_firmware_mismatch_message(self):
        m = make_old_api([])

        class Bad:
            def __init__(self, port):
                raise RuntimeError("Connection failed / protocol version mismatch")
        m.FaceAuthenticator = Bad
        self.install(m)
        with self.assertRaises(DeviceError) as cm:
            RsidDevice("COM9").open()
        msg = str(cm.exception)
        self.assertIn("firmware", msg.lower())
        self.assertIn("FIRMWARE.md", msg)


if __name__ == "__main__":
    unittest.main()
