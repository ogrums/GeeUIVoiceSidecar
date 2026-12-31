"""GET /health : désactivé par défaut (404 comme avant), 200 seulement si SIDECAR_HEALTH_ENABLED est activé."""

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
        self.saved = os.environ.get("SIDECAR_HEALTH_ENABLED")
        os.environ.pop("SIDECAR_HEALTH_ENABLED", None)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        if self.saved is None:
            os.environ.pop("SIDECAR_HEALTH_ENABLED", None)
        else:
            os.environ["SIDECAR_HEALTH_ENABLED"] = self.saved

    def get(self, path):
        try:
            with urlopen(self.url + path, timeout=5) as response:
                return response.status, json.loads(response.read().decode())
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode())

    def test_disabled_by_default_answers_404(self):
        self.assertEqual(server.env("SIDECAR_HEALTH_ENABLED"), "0")
        self.assertEqual(self.get("/health"), (404, {"error": "not found"}))

    def test_explicit_off_answers_404(self):
        os.environ["SIDECAR_HEALTH_ENABLED"] = "0"
        self.assertEqual(self.get("/health")[0], 404)

    def test_enabled_answers_200_without_secret(self):
        os.environ["SIDECAR_HEALTH_ENABLED"] = "1"
        code, body = self.get("/health")
        self.assertEqual(code, 200)
        self.assertEqual(body, {"status": "ok", "service": "geeuivoice-sidecar"})
        text = json.dumps(body).lower()
        for word in ("key", "token", "secret", "password"):
            self.assertNotIn(word, text)

    def test_other_routes_unchanged(self):
        self.assertEqual(self.get("/v1/emotion/status")[0], 200)
        self.assertEqual(self.get("/inconnu")[0], 404)


if __name__ == "__main__":
    unittest.main()
