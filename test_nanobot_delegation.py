"""Délégation rapide -> lourd : [delegate], faux appels d'outil, flux, anti-boucle."""

import json
import os
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen

import emo_server as server

FAKE_CALL = '[call:web_search{query:<|"|>météo demain<|"|>}]'


class ScriptedNanobot:
    """nanobot factice : répond selon le preset courant et le texte reçu."""

    def __init__(self):
        self.requests = []
        self.model = "rapide"
        self.replies = {}  # (model, stream) -> str or list of pieces
        self.delays = {}
        self._httpd = None
        self.url = None

    def start(self):
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                owner.handle(self, body)

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        host, port = self._httpd.server_address
        self.url = f"http://127.0.0.1:{port}"
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        return self

    def stop(self):
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()

    def texts(self):
        return [json.loads(r)["messages"][0]["content"] for r in self.requests]

    def handle(self, handler, body):
        self.requests.append(body)
        data = json.loads(body.decode())
        text = data["messages"][0]["content"]
        stream = bool(data.get("stream"))
        if text.startswith("/model "):
            self.model = text.split(" ", 1)[1].strip()
            raw = json.dumps({"choices": [{"message": {"content": "ok"}}]}).encode()
            handler.send_response(200)
            handler.send_header("Content-Type", "application/json")
            handler.send_header("Content-Length", str(len(raw)))
            handler.end_headers()
            handler.wfile.write(raw)
            return
        if "résultats de recherche web" in text.lower():
            reply = self.replies.get("followup", "[neutral] Réponse avec les résultats.")
        else:
            reply = self.replies.get((self.model, stream), self.replies.get(self.model, "[happy] Salut"))
        if stream:
            pieces = reply if isinstance(reply, list) else [reply]
            handler.send_response(200)
            handler.send_header("Content-Type", "text/event-stream")
            handler.end_headers()
            for piece in pieces:
                event = {"id": "1", "choices": [{"delta": {"content": piece}}]}
                handler.wfile.write(("data: " + json.dumps(event, ensure_ascii=False) + "\n\n").encode())
                handler.wfile.flush()
                time.sleep(self.delays.get(self.model, 0))
            handler.wfile.write(b"data: [DONE]\n\n")
            return
        raw = json.dumps(
            {"id": "chat", "choices": [{"message": {"role": "assistant", "content": reply}}]},
            ensure_ascii=False,
        ).encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)


class Harness:
    def __init__(self, extra=None):
        self.extra = extra or {}
        self.nanobot = ScriptedNanobot().start()
        self.lemonade = None
        self._old = {}
        self._httpd = None

    def __enter__(self):
        mapping = {
            "NANOBOT_URL": self.nanobot.url + "/v1",
            "NANOBOT_API_KEY": "",
            "NANOBOT_SESSION": "rux",
            "NANOBOT_FAST": "rapide",
            "NANOBOT_HEAVY": "lourd",
            "NANOBOT_DELEGATE_ON_TAG": None,
            "LEMONADE_HOST": "http://127.0.0.1:9",
            **self.extra,
        }
        for key, value in mapping.items():
            self._old[key] = os.environ.get(key)
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        server.mood.update({"emotion": "neutral", "intensity": 0.0})
        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        host, port = self._httpd.server_address
        self.base = f"http://127.0.0.1:{port}"
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc):
        self._httpd.shutdown()
        self._httpd.server_close()
        self.nanobot.stop()
        for key, value in self._old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def chat(self, text, stream=False, timeout=8):
        payload = {"stream": stream, "messages": [{"role": "user", "content": text}]}
        req = Request(
            self.base + "/v1/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=timeout) as response:
            return response.status, response.read()

    def wait_restore(self):
        deadline = time.time() + 3
        while time.time() < deadline:
            if self.nanobot.texts() and self.nanobot.texts()[-1] == "/model rapide":
                return
            time.sleep(0.02)


def sse_text(body):
    text, _ = server._sse_text(body)
    return text


def json_text(body):
    return json.loads(body)["choices"][0]["message"]["content"]


class HelperTests(unittest.TestCase):
    def test_detects_delegate_tags(self):
        for text in ("[delegate]", "[Delegate: météo]", "[ask_heavy]", "Je ne sais pas. [ASK_HEAVY]"):
            self.assertEqual("tag", server.delegation_reason(text), text)

    def test_detects_fake_tool_calls(self):
        for text in (FAKE_CALL, "[web_search: météo Paris]", "[tool_code]print(1)[/tool_code]", "[WEB_SEARCH]"):
            self.assertEqual("fake_tool", server.delegation_reason(text), text)

    def test_normal_tags_are_not_delegation(self):
        for text in ("[happy] Salut !", "[move:left] Je tourne.", "Il fait beau.", "[neutral] Oui."):
            self.assertIsNone(server.delegation_reason(text), text)

    def test_strip_residual_delegate(self):
        self.assertEqual("[happy] Voici.", server.strip_delegation_markup("[delegate] [happy] Voici."))
        self.assertEqual("[happy] Salut", server.strip_delegation_markup("[happy] Salut"))

    def test_weather_keywords_are_heavy(self):
        for text in (
            "Quel temps fait-il à Paris ?",
            "Quelle température fait-il ?",
            "Quel temps fera-t-il demain ?",
            "Est-ce qu'il pleut ?",
            "Il y a de la pluie demain ?",
        ):
            self.assertTrue(server.is_heavy(text), text)
        self.assertFalse(server.is_heavy("salut ça va"))


class DelegationTests(unittest.TestCase):
    def test_delegate_tag_non_stream(self):
        with Harness() as h:
            h.nanobot.replies["rapide"] = "[delegate]"
            h.nanobot.replies["lourd"] = "[happy] À Paris il fait 9 degrés."
            status, body = h.chat("Tu connais la capitale du Pérou")
            self.assertEqual(200, status)
            self.assertEqual("[happy] À Paris il fait 9 degrés.", json_text(body))
            h.wait_restore()
            self.assertEqual(
                ["Tu connais la capitale du Pérou", "/model lourd", "Tu connais la capitale du Pérou", "/model rapide"],
                h.nanobot.texts(),
            )

    def test_fake_tool_call_non_stream(self):
        with Harness() as h:
            h.nanobot.replies["rapide"] = "Je vais chercher ça tout de suite " + FAKE_CALL
            h.nanobot.replies["followup"] = "[neutral] Demain, pluie et 8 degrés."
            original = server.duckduckgo_search
            server.duckduckgo_search = lambda query, max_results=5, timeout=30: "1. prévision"
            try:
                _, body = h.chat("bonjour")
            finally:
                server.duckduckgo_search = original
            self.assertNotIn("[call:", body.decode())
            self.assertNotIn("web_search", json_text(body).lower())
            self.assertIn("Demain, pluie", json_text(body))
            time.sleep(0.1)
            self.assertNotIn("/model lourd", h.nanobot.texts())

    def test_normal_reply_does_not_escalate(self):
        with Harness() as h:
            h.nanobot.replies["rapide"] = "[happy] Bonjour John !"
            _, body = h.chat("bonjour")
            self.assertEqual("[happy] Bonjour John !", json_text(body))
            time.sleep(0.1)
            self.assertEqual(["bonjour"], h.nanobot.texts())

    def test_no_loop_when_heavy_also_delegates(self):
        with Harness() as h:
            h.nanobot.replies["rapide"] = "[ask_heavy]"
            h.nanobot.replies["lourd"] = "[delegate] [happy] Je ne trouve pas."
            _, body = h.chat("raconte")
            reply = json_text(body)
            self.assertNotIn("delegate", reply.lower())
            self.assertIn("Je ne trouve pas.", reply)
            h.wait_restore()
            self.assertEqual(1, h.nanobot.texts().count("/model lourd"))
            self.assertEqual(2, h.nanobot.texts().count("raconte"))

    def test_disabled_flag_keeps_fast_reply(self):
        with Harness({"NANOBOT_DELEGATE_ON_TAG": "0"}) as h:
            h.nanobot.replies["rapide"] = "[delegate]"
            h.nanobot.replies["lourd"] = "lourd"
            _, body = h.chat("bonjour")
            self.assertEqual("[delegate]", json_text(body))
            time.sleep(0.1)
            self.assertNotIn("/model lourd", h.nanobot.texts())

    def test_stream_delegate_not_leaked(self):
        with Harness() as h:
            h.nanobot.replies[("rapide", True)] = ["[del", "egate]"]
            h.nanobot.replies[("lourd", True)] = ["[happy] ", "Il fait 10 degrés."]
            _, body = h.chat("une question", stream=True)
            text = sse_text(body)
            self.assertNotIn("delegate", text.lower())
            self.assertIn("Il fait 10 degrés.", text)
            self.assertIn(b"data: [DONE]", body)
            h.wait_restore()
            self.assertIn("/model lourd", h.nanobot.texts())

    def test_stream_fake_call_split_across_chunks(self):
        with Harness() as h:
            h.nanobot.replies[("rapide", True)] = ["[call:", "web_search{query:météo}]"]
            h.nanobot.replies["followup"] = "[neutral] Ciel couvert."
            original = server.duckduckgo_search
            server.duckduckgo_search = lambda query, max_results=5, timeout=30: "1. prévision"
            try:
                _, body = h.chat("cherche", stream=True)
            finally:
                server.duckduckgo_search = original
            text = sse_text(body)
            self.assertNotIn("[call:", text)
            self.assertNotIn("web_search", text.lower())
            self.assertIn("Ciel couvert.", text)
            time.sleep(0.1)
            self.assertEqual(0, h.nanobot.texts().count("/model lourd"))

    def test_stream_normal_reply_passthrough(self):
        with Harness() as h:
            h.nanobot.replies[("rapide", True)] = ["[happy] ", "Salut"]
            _, body = h.chat("salut", stream=True)
            self.assertEqual("[happy] Salut", sse_text(body))
            self.assertIn(b"data: [DONE]", body)
            time.sleep(0.1)
            self.assertNotIn("/model lourd", h.nanobot.texts())

    def test_stream_emotion_tag_is_not_held_as_delegation(self):
        with Harness() as h:
            h.nanobot.replies[("rapide", True)] = ["[happy] ", "Tout va bien."]
            _, body = h.chat("ça va ?", stream=True)
            self.assertIn("[happy]", sse_text(body))
            self.assertNotIn("/model lourd", h.nanobot.texts())

    def test_heavy_keyword_weather_goes_direct(self):
        with Harness() as h:
            h.nanobot.replies["lourd"] = "[neutral] À Paris, 9 degrés."
            _, body = h.chat("Quel temps fait-il à Paris ?")
            self.assertIn("9 degrés", json_text(body))
            h.wait_restore()
            texts = h.nanobot.texts()
            self.assertEqual("/model lourd", texts[0])
            self.assertEqual(1, texts.count("/model lourd"))

    def test_residual_delegate_stripped_from_heavy_route(self):
        with Harness() as h:
            h.nanobot.replies["lourd"] = "[delegate] [happy] Réponse lourde."
            _, body = h.chat("explique la gravité")
            self.assertNotIn("delegate", json_text(body).lower())
            self.assertIn("Réponse lourde.", json_text(body))


if __name__ == "__main__":
    unittest.main()
