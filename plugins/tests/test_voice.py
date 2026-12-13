"""
Uji plugin voice (TANPA speaker, TANPA pyttsx3).
Jalankan dari folder proyek:  python -m unittest plugins.tests.test_voice -v
"""
import importlib.util
import json
import os
import tempfile
import unittest
import wave
from pathlib import Path

from plugins.voice import VisitStore, VoicePlugin

DAY = 86400.0


def make_wav(path, seconds=0.05, rate=22050):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))


class FakeSynth:
    def __init__(self, base, fail=False):
        self.base, self.fail, self.texts = base, fail, []

    def synthesize(self, text, timeout=0):
        self.texts.append(text)
        if self.fail:
            return None
        p = self.base / f"tts_{len(self.texts)}.wav"
        make_wav(p)
        return p


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class VoiceBase(unittest.TestCase):
    def setUp(self):
        os.environ.pop("VOICE_PLUGIN", None)
        os.environ.pop("VOICE_MODE", None)
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        for name in ("keren_banget", "ayo_semangat"):
            make_wav(self.base / "AUDIO" / f"{name}.wav")
        self.played = []
        self.clock = Clock()
        self.cfg = json.loads((Path(importlib.util.find_spec("plugins.voice").origin).parent / "voice.json").read_text(encoding="utf-8"))
        self.cfg["min_gap_seconds"] = 0

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, **kw):
        kw.setdefault("synth", FakeSynth(self.base))
        return VoicePlugin(self.base, cfg=self.cfg, player=self.played.append, clock=self.clock, **kw)

    def login(self, vp, uid="elio1", nick="Elio"):
        vp.handle("participant_verified", {"uid": uid, "nick": nick})


class TestGreetings(VoiceBase):
    def test_first_visit_then_returning_then_absence(self):
        vp = self.make()
        self.login(vp)
        self.assertIn("selamat datang", vp.synth.texts[-1].lower())
        self.assertIn("Elio", vp.synth.texts[-1])

        self.clock.t += 1 * DAY                              # belum lama
        self.login(vp)
        self.assertNotIn("lama", vp.synth.texts[-1])

        self.clock.t += 8 * DAY                              # lama tidak datang
        self.login(vp)
        self.assertIn("lama", vp.synth.texts[-1])
        self.assertEqual(len(self.played), 3)

    def test_threshold_is_configurable(self):
        self.cfg["absence_days"] = 2
        vp = self.make()
        self.login(vp)
        self.clock.t += 3 * DAY
        self.login(vp)
        self.assertIn("lama", vp.synth.texts[-1])

    def test_each_child_has_own_history(self):
        vp = self.make()
        self.login(vp, "a1", "Ani")
        self.clock.t += 10 * DAY
        self.login(vp, "b1", "Budi")                         # Budi baru, bukan "lama tidak main"
        self.assertIn("selamat datang", vp.synth.texts[-1].lower())

    def test_history_survives_restart(self):
        vp = self.make()
        self.login(vp)
        vp2 = self.make()                                    # proses baru, file yang sama
        self.clock.t += 9 * DAY
        self.login(vp2)
        self.assertIn("lama", vp2.synth.texts[-1])

    def test_no_nick_falls_back_to_wav(self):
        vp = self.make()
        vp.handle("participant_verified", {"uid": "x1", "nick": ""})
        self.assertEqual(self.played[-1].name, "keren_banget.wav")


class TestSwitches(VoiceBase):
    def test_mode_wav_uses_existing_files_only(self):
        self.cfg["mode"] = "wav"
        vp = self.make(synth=None)
        self.login(vp)
        self.assertEqual([p.name for p in self.played], ["keren_banget.wav"])
        self.clock.t += 1 * DAY
        self.login(vp)
        self.assertEqual(self.played[-1].name, "ayo_semangat.wav")

    def test_mode_off_is_silent_but_still_remembers(self):
        self.cfg["mode"] = "off"
        vp = self.make()
        self.login(vp)
        self.assertEqual(self.played, [])
        self.assertIsNotNone(vp.store.get("elio1"))          # tetap tercatat

    def test_env_master_switch(self):
        os.environ["VOICE_PLUGIN"] = "off"
        vp = self.make()
        self.login(vp)
        self.assertEqual(self.played, [])

    def test_env_mode_override(self):
        os.environ["VOICE_MODE"] = "wav"
        vp = self.make(synth=None)
        self.login(vp)
        self.assertEqual(self.played[-1].name, "keren_banget.wav")

    def test_single_category_can_be_disabled(self):
        self.cfg["events"]["absence"] = False
        vp = self.make()
        self.login(vp)
        self.clock.t += 10 * DAY
        n = len(self.played)
        self.login(vp)
        self.assertEqual(len(self.played), n)                # absence dimatikan -> diam

    def test_finish_is_off_by_default_and_can_be_enabled(self):
        vp = self.make()
        vp.handle("test_finished", {"uid": "elio1", "nick": "Elio"})
        self.assertEqual(self.played, [])
        self.assertEqual(vp.store.get("elio1")["plays"], 1)
        self.cfg["events"]["finish"] = True
        vp2 = self.make()
        vp2.handle("test_finished", {"uid": "elio1", "nick": "Elio"})
        self.assertIn("hebat", vp2.synth.texts[-1])


class TestRobustness(VoiceBase):
    def test_tts_failure_falls_back_to_wav(self):
        vp = self.make(synth=FakeSynth(self.base, fail=True))
        self.login(vp)
        self.assertEqual(self.played[-1].name, "keren_banget.wav")

    def test_missing_wav_and_tts_is_silent_not_crash(self):
        (self.base / "AUDIO" / "keren_banget.wav").unlink()
        vp = self.make(synth=FakeSynth(self.base, fail=True))
        self.login(vp)
        self.assertEqual(self.played, [])

    def test_player_exception_is_swallowed(self):
        def boom(_):
            raise RuntimeError("tidak ada perangkat audio")
        vp = VoicePlugin(self.base, cfg=self.cfg, synth=FakeSynth(self.base), player=boom, clock=self.clock)
        self.login(vp)                                       # tidak boleh melempar

    def test_min_gap_prevents_double_greeting(self):
        self.cfg["min_gap_seconds"] = 60
        vp = self.make()
        self.login(vp)
        self.login(vp)
        self.assertEqual(len(self.played), 1)

    def test_corrupt_memory_file_is_ignored(self):
        data = self.base / "plugins" / "data"
        data.mkdir(parents=True)
        (data / "visits.json").write_text("{bukan json", encoding="utf-8")
        vp = self.make()
        self.login(vp)
        self.assertEqual(len(self.played), 1)


@unittest.skipUnless(importlib.util.find_spec("core") and importlib.util.find_spec("soundfile"),
                     "hanya jalan di dalam folder proyek OAMP dengan soundfile terpasang")
class TestGameAudioIntegration(VoiceBase):
    def test_default_player_goes_through_game_audio_lock(self):
        import core.audio as game_audio
        calls = []
        original = game_audio._play_audio_data
        game_audio._play_audio_data = lambda data, sr: calls.append((len(data), sr))
        try:
            vp = VoicePlugin(self.base, cfg=self.cfg, synth=FakeSynth(self.base), clock=self.clock)   # player bawaan
            self.login(vp)
        finally:
            game_audio._play_audio_data = original
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], 22050)


if __name__ == "__main__":
    unittest.main()
