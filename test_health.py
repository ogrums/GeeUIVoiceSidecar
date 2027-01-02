"""GET /health : activé par défaut avec cosyvoice_enabled (évite le choix CosyVoice quand il est coupé)."""

import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import urlopen

import emo_server as server


class HealthTest(unittest.TestCase):
    def setUp(self):
        self.saved = {
            k: os.environ.get(k)
            for k in ("SIDECAR_HEALTH_ENABLED", "COSYVOICE_HOST", "POCKET_TTS_URL", "TTS_ENGINE", "TTS_FORMAT")
        }
        for k in self.saved:
            os.environ.pop(k, None)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def get(self, path):
        try:
            with urlopen(self.url + path, timeout=5) as response:
                return response.status, json.loads(response.read().decode())
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def test_enabled_by_default_with_cosyvoice_false(self):
        self.assertEqual(server.env("SIDECAR_HEALTH_ENABLED"), "1")
        code, body = self.get("/health")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["service"], "geeuivoice-sidecar")
        self.assertFalse(body["cosyvoice_enabled"])
        self.assertFalse(body["pocket_tts_enabled"])
        self.assertEqual(body["tts_engine"], "auto")
        self.assertEqual(body["tts_format"], "auto")
        text = json.dumps(body).lower()
        for word in ("key", "token", "secret", "password"):
            self.assertNotIn(word, text)

    def test_cosyvoice_enabled_reflects_config(self):
        os.environ["COSYVOICE_HOST"] = "http://nimbus:50000"
        os.environ["POCKET_TTS_URL"] = "http://nimbus:49112"
        os.environ["TTS_ENGINE"] = "kokoro"
        os.environ["TTS_FORMAT"] = "pcm"
        code, body = self.get("/health")
        self.assertEqual(code, 200)
        self.assertTrue(body["cosyvoice_enabled"])
        self.assertTrue(body["pocket_tts_enabled"])
        self.assertEqual(body["tts_engine"], "kokoro")
        self.assertEqual(body["tts_format"], "pcm")

    def test_explicit_off_answers_404(self):
        os.environ["SIDECAR_HEALTH_ENABLED"] = "0"
        self.assertEqual(self.get("/health"), (404, {"error": "not found"}))

    def test_other_routes_unchanged(self):
        self.assertEqual(self.get("/v1/emotion/status")[0], 200)
        self.assertEqual(self.get("/inconnu")[0], 404)


if __name__ == "__main__":
    unittest.main()
