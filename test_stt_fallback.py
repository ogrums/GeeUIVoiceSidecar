"""STT : modèle principal imposé (EMO_STT_FORCE_MODEL) et secours (EMO_STT_FALLBACK_URL)."""

import io
import json
import os
import struct
import threading
import time
import unittest
import wave
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen

import emo_server as server
from test_speech import Fake

BOUNDARY = "b0undary"


def wav(seconds=1.5, amplitude=3000):
    raw = io.BytesIO()
    with wave.open(raw, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16000)
        stream.writeframes(struct.pack("<h", amplitude) * int(seconds * 16000))
    return raw.getvalue()


def multipart(audio, model=None, language="fr"):
    parts = b""
    for name, value in (("model", model), ("language", language)):
        if value is not None:
            parts += ('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (BOUNDARY, name, value)).encode()
    parts += ('--%s\r\nContent-Disposition: form-data; name="file"; filename="t.wav"\r\n'
              'Content-Type: audio/wav\r\n\r\n' % BOUNDARY).encode() + audio + b"\r\n"
    return parts + ("--%s--\r\n" % BOUNDARY).encode()


def model_of(body):
    start = body.index(b'name="model"\r\n\r\n') + len(b'name="model"\r\n\r\n')
    return body[start:body.index(b"\r\n", start)].decode()


def reply_text(text, extra=None):
    payload = json.dumps({"text": text, **(extra or {})}).encode()
    return lambda path, body: (200, "application/json", payload)


class FormFieldTests(unittest.TestCase):
    ctype = "multipart/form-data; boundary=" + BOUNDARY

    def test_existing_model_is_replaced_and_audio_untouched(self):
        audio = wav(0.2) + b'\r\nname="model"\r\n\r\npiege'
        body = multipart(audio, model="Whisper-Small")
        out = server._set_form_field(body, self.ctype, "model", "whisper-v3-turbo-FLM")
        self.assertEqual("whisper-v3-turbo-FLM", model_of(out))
        self.assertEqual(1, out.count(b'name="model"\r\n\r\nwhisper-v3-turbo-FLM'))
        self.assertIn(audio, out)
        self.assertIn(b'name="language"\r\n\r\nfr', out)

    def test_missing_model_is_added(self):
        out = server._set_form_field(multipart(wav(0.2)), self.ctype, "model", "x")
        self.assertEqual("x", model_of(out))

    def test_blank_value_or_bad_content_type_changes_nothing(self):
        body = multipart(wav(0.2), model="a")
        self.assertEqual(body, server._set_form_field(body, self.ctype, "model", ""))
        self.assertEqual(body, server._set_form_field(body, "multipart/form-data", "model", "b"))


class SttTests(unittest.TestCase):
    def setUp(self):
        self.old = dict(os.environ)
        self.fakes = []
        self.logs = []
        self.httpd = None

    def tearDown(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
        for fake in self.fakes:
            fake.close()
        os.environ.clear()
        os.environ.update(self.old)

    def fake(self, reply):
        fake = Fake(reply)
        self.fakes.append(fake)
        return fake

    def start(self, primary, fallback=None, **env):
        self.primary = self.fake(primary)
        self.fallback = self.fake(fallback) if fallback else None
        os.environ.update({
            "LEMONADE_HOST": self.primary.url + "/api/v1",
            "EMO_STT_MODEL": "whisper-v3-turbo-FLM",
            "EMO_STT_PROMPT": "",
            "EMO_STT_FORCE_MODEL": "1",
            "EMO_STT_TIMEOUT_S": "2",
            "EMO_STT_FALLBACK_URL": (self.fallback.url + "/v1/audio/transcriptions") if self.fallback else "",
            "EMO_AUDIO_ONNX": "",
            "EMO_AUDIO_CMD": "",
            **env,
        })
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.emo = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def transcribe(self, model="Whisper-Small", audio=None):
        body = multipart(audio if audio is not None else wav(), model=model)
        request = Request(self.emo + "/v1/audio/transcriptions", data=body, method="POST",
                          headers={"Content-Type": "multipart/form-data; boundary=" + BOUNDARY})
        try:
            with urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except Exception as exc:
            if hasattr(exc, "code"):
                return exc.code, json.loads(exc.read() or b"{}")
            raise

    def test_force_model_replaces_the_robot_model(self):
        self.start(reply_text(" Retiens mon visage.\n", {"model": "whisper-v3:turbo"}))
        status, payload = self.transcribe(model="Whisper-Small")
        self.assertEqual(200, status)
        self.assertEqual("Retiens mon visage.", payload["text"])
        self.assertEqual("whisper-v3:turbo", payload["model"])
        self.assertEqual("/api/v1/audio/transcriptions", self.primary.posts[0][0])
        self.assertEqual("whisper-v3-turbo-FLM", model_of(self.primary.posts[0][1]))

    def test_force_off_keeps_the_request_model(self):
        self.start(reply_text("ok"), EMO_STT_FORCE_MODEL="0")
        self.transcribe(model="Whisper-Small")
        self.assertEqual("Whisper-Small", model_of(self.primary.posts[0][1]))

    def test_model_is_added_when_missing_in_both_modes(self):
        for force in ("1", "0"):
            self.tearDown()
            self.setUp()
            self.start(reply_text("ok"), EMO_STT_FORCE_MODEL=force)
            self.transcribe(model=None)
            self.assertEqual("whisper-v3-turbo-FLM", model_of(self.primary.posts[0][1]))

    def test_primary_ok_never_calls_the_fallback(self):
        self.start(reply_text("bonjour"), reply_text("secours"))
        status, payload = self.transcribe()
        self.assertEqual("bonjour", payload["text"])
        self.assertEqual([], self.fallback.posts)

    def test_response_format_is_unchanged_with_fallback(self):
        def boom(path, body):
            return 500, "application/json", b'{"error":"boom"}'
        self.start(boom, reply_text(" Retiens mon visage. "))
        status, payload = self.transcribe()
        self.assertEqual(200, status)
        self.assertEqual("Retiens mon visage.", payload["text"])
        for key in ("emotion", "emotion_confidence", "emotion_source", "emotion_raw", "emotion_raw_confidence"):
            self.assertIn(key, payload)

    def test_http_error_goes_to_fallback(self):
        def boom(path, body):
            return 503, "application/json", b'{"error":"loading"}'
        self.start(boom, reply_text("secours ok"))
        status, payload = self.transcribe()
        self.assertEqual((200, "secours ok"), (status, payload["text"]))
        self.assertEqual("/v1/audio/transcriptions", self.fallback.posts[0][0])

    def test_unreachable_primary_goes_to_fallback(self):
        self.start(reply_text("x"), reply_text("secours ok"), LEMONADE_HOST="http://127.0.0.1:9/api/v1")
        self.assertEqual("secours ok", self.transcribe()[1]["text"])

    def test_timeout_goes_to_fallback(self):
        def slow(path, body):
            time.sleep(1.0)
            return 200, "application/json", b'{"text":"trop tard"}'
        self.start(slow, reply_text("secours ok"), EMO_STT_TIMEOUT_S="0.2")
        started = time.time()
        status, payload = self.transcribe()
        self.assertEqual("secours ok", payload["text"])
        self.assertLess(time.time() - started, 0.95)

    def test_abnormal_empty_text_goes_to_fallback(self):
        self.start(reply_text(""), reply_text("secours ok"))
        self.assertEqual("secours ok", self.transcribe(audio=wav(1.5, 3000))[1]["text"])

    def test_empty_text_on_silence_or_short_clip_is_normal(self):
        self.start(reply_text(""), reply_text("secours"))
        self.assertEqual("", self.transcribe(audio=wav(1.5, 0))[1]["text"])
        self.assertEqual("", self.transcribe(audio=wav(0.3, 3000))[1]["text"])
        self.assertEqual([], self.fallback.posts)

    def test_empty_fallback_keeps_the_primary_answer(self):
        self.start(reply_text(""), reply_text(""))
        self.assertEqual("", self.transcribe()[1]["text"])
        self.assertEqual(1, len(self.fallback.posts))

    def test_primary_error_and_bad_fallback_returns_the_primary_error(self):
        def boom(path, body):
            return 500, "application/json", b'{"error":"boom"}'
        self.start(boom, boom)
        status, payload = self.transcribe()
        self.assertEqual((500, "boom"), (status, payload["error"]))

    def test_everything_down_returns_502(self):
        self.start(reply_text("x"), reply_text("x"), LEMONADE_HOST="http://127.0.0.1:9/api/v1",
                   EMO_STT_FALLBACK_URL="http://127.0.0.1:9/v1/audio/transcriptions")
        self.assertEqual(502, self.transcribe()[0])

    def test_without_fallback_url_there_is_no_fallback_and_no_short_timeout(self):
        def slow(path, body):
            time.sleep(0.5)
            return 200, "application/json", b'{"text":"lent mais bon"}'
        self.start(slow, None, EMO_STT_TIMEOUT_S="0.1")
        self.assertEqual("lent mais bon", self.transcribe()[1]["text"])

    def test_without_fallback_url_http_error_is_passed_through(self):
        def boom(path, body):
            return 500, "application/json", b'{"error":"boom"}'
        self.start(boom)
        self.assertEqual(500, self.transcribe()[0])

    def test_fallback_model_override(self):
        def boom(path, body):
            return 500, "application/json", b"{}"
        self.start(boom, reply_text("ok"), EMO_STT_FALLBACK_MODEL="parakeet")
        self.transcribe()
        self.assertEqual("parakeet", model_of(self.fallback.posts[0][1]))

    def test_log_names_the_engine_and_latency(self):
        def boom(path, body):
            return 500, "application/json", b"{}"
        self.start(boom, reply_text("ok"))
        cfg = server.config()
        lines = []
        out = server.transcribe_with_fallback(cfg, multipart(wav()), "multipart/form-data; boundary=" + BOUNDARY,
                                              wav(), log=lines.append)
        self.assertEqual("secours", out[3])
        self.assertTrue(any("principal KO" in l for l in lines))
        self.assertTrue(any("engine=secours latence=" in l for l in lines))
        self.start(reply_text("ok"))
        lines.clear()
        out = server.transcribe_with_fallback(server.config(), multipart(wav()),
                                              "multipart/form-data; boundary=" + BOUNDARY, wav(), log=lines.append)
        self.assertEqual("principal", out[3])
        self.assertTrue(any("engine=principal model=whisper-v3-turbo-FLM latence=" in l for l in lines))


if __name__ == "__main__":
    unittest.main()

