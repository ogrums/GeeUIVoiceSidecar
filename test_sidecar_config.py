import json
import os
import tempfile
import unittest

import emo_server
from pathlib import Path

import sidecar_config as sc


class ConfigStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = Path(self.tmp.name) / "settings.json"
        self.saved_env = {k: os.environ.get(k) for k in list(sc.FIELD_BY_KEY) + ["SIDECAR_SETTINGS_FILE", "SIDECAR_ADMIN_KEY", "NANOBOT_API_KEY"]}
        os.environ["SIDECAR_SETTINGS_FILE"] = str(self.file)
        os.environ["NANOBOT_HEAVY_CHARS"] = "200"
        os.environ["POCKET_TTS_VOICE"] = "developpeuse-3"
        os.environ.pop("SIDECAR_ADMIN_KEY", None)
        sc._base.clear()
        sc._loaded = False

    def tearDown(self):
        for k, v in self.saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        sc._base.clear()
        sc._loaded = False
        self.tmp.cleanup()

    def test_save_persists_and_applies(self):
        sc.load_saved()
        ok, errors = sc.save({"NANOBOT_HEAVY_CHARS": "150", "POCKET_TTS_VOICE": "alba"}, [], {})
        self.assertTrue(ok, errors)
        self.assertEqual(os.environ["NANOBOT_HEAVY_CHARS"], "150")
        data = json.loads(self.file.read_text())
        self.assertEqual(data["values"]["NANOBOT_HEAVY_CHARS"], "150")
        self.assertEqual(oct(self.file.stat().st_mode & 0o777), "0o600")

    def test_reset_restores_env(self):
        sc.load_saved()
        sc.save({"POCKET_TTS_VOICE": "alba"}, [], {})
        ok, errors = sc.save({}, ["POCKET_TTS_VOICE"], {})
        self.assertTrue(ok, errors)
        self.assertEqual(os.environ["POCKET_TTS_VOICE"], "developpeuse-3")
        self.assertNotIn("POCKET_TTS_VOICE", json.loads(self.file.read_text())["values"])

    def test_reload_after_restart(self):
        sc.load_saved()
        sc.save({"NANOBOT_HEAVY_WORDS": "météo,meteo"}, [], {})
        os.environ["NANOBOT_HEAVY_WORDS"] = "depuis-env"
        sc._base.clear()
        sc._loaded = False
        applied = sc.load_saved()
        self.assertIn("NANOBOT_HEAVY_WORDS", applied)
        self.assertEqual(os.environ["NANOBOT_HEAVY_WORDS"], "météo,meteo")
        sc.save({}, ["NANOBOT_HEAVY_WORDS"], {})
        self.assertEqual(os.environ["NANOBOT_HEAVY_WORDS"], "depuis-env")

    def test_rejects_secrets_and_bad_values(self):
        sc.load_saved()
        for key in ("NANOBOT_API_KEY", "HERMES_API_KEY", "SIDECAR_ADMIN_KEY", "ROBOT_WS_TOKEN"):
            ok, errors = sc.save({key: "x"}, [], {})
            self.assertFalse(ok)
        ok, _ = sc.save({"NANOBOT_HEAVY_CHARS": "abc"}, [], {})
        self.assertFalse(ok)
        ok, _ = sc.save({"NANOBOT_URL": "http://user:pass@host:1"}, [], {})
        self.assertFalse(ok)
        ok, _ = sc.save({"LEMONADE_HOST": "ftp://x"}, [], {})
        self.assertFalse(ok)
        self.assertFalse(self.file.exists())

    def test_write_protection(self):
        host = {"Host": "192.168.2.155:13306", "Origin": "http://192.168.2.155:13306"}
        self.assertEqual(sc.write_check(host, "192.168.2.20")[0], 200)
        self.assertEqual(sc.write_check(host, "8.8.8.8")[0], 403)
        self.assertEqual(sc.write_check({"Host": "192.168.2.155:13306"}, "192.168.2.20")[0], 403)
        self.assertEqual(sc.write_check({"Host": "192.168.2.155:13306", "Origin": "http://evil.example"}, "192.168.2.20")[0], 403)
        os.environ["SIDECAR_ADMIN_KEY"] = "secret-test"
        try:
            self.assertEqual(sc.write_check(host, "192.168.2.20")[0], 401)
            self.assertEqual(sc.write_check({**host, "Authorization": "Bearer secret-test"}, "192.168.2.20")[0], 200)
        finally:
            os.environ.pop("SIDECAR_ADMIN_KEY", None)

    def test_no_secret_field(self):
        for key in sc.FIELD_BY_KEY:
            self.assertFalse(any(s in key for s in ("KEY", "TOKEN", "SECRET", "PASSWORD")), key)


    def test_tts_engine_and_format_choices(self):
        self.assertEqual(sc.validate("TTS_ENGINE", "auto"), ("auto", None))
        self.assertEqual(sc.validate("TTS_ENGINE", "KOKORO"), ("kokoro", None))
        self.assertIsNotNone(sc.validate("TTS_ENGINE", "phonon")[1])
        self.assertEqual(sc.validate("TTS_FORMAT", "pcm"), ("pcm", None))
        self.assertEqual(sc.validate("TTS_FORMAT", "mp3"), ("mp3", None))
        self.assertIsNotNone(sc.validate("TTS_FORMAT", "ogg")[1])
        fields = {f["key"]: f for f in sc.current(emo_server.DEFAULTS)}
        self.assertEqual(fields["TTS_ENGINE"]["kind"], "choice")
        self.assertEqual([c["value"] for c in fields["TTS_ENGINE"]["choices"]], ["auto", "pocket", "kokoro"])
        self.assertEqual(fields["TTS_FORMAT"]["kind"], "choice")
        self.assertEqual([c["value"] for c in fields["TTS_FORMAT"]["choices"]], ["auto", "pcm", "mp3"])
        self.assertEqual(fields["SIDECAR_HEALTH_ENABLED"]["value"], "1")

if __name__ == "__main__":
    unittest.main()
