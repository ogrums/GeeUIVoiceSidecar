"""Unit tests for inline face tags, local auto-markup (Option C), protocol P2, and phoneme lipsync."""

import http.client
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

import face_lipsync
import face_tags
import robot_channel


class FaceTagsTest(unittest.TestCase):
    """Tests for parsing, validating, and auto-marking inline face tags."""

    def test_parses_all_supported_tags_and_strips_from_speech(self):
        text = (
            "[happy] Tu sais quoi ? [cheeks:on] Je vais te raconter un secret. "
            "[eye:right:close] Chut ! [wink:left] [look:left] [eyes:blink] [face:love] Super !"
        )
        res = face_tags.parse_face_tags(text, auto_markup=False)
        self.assertEqual(
            res["clean_text"],
            "Tu sais quoi ? Je vais te raconter un secret. Chut ! Super !",
        )
        self.assertEqual(len(res["cues"]), 6)
        self.assertEqual(res["cues"][0]["params"], {"blush": 0.8})
        self.assertEqual(res["cues"][1]["params"], {"eyeR": 0.0})
        self.assertEqual(res["cues"][2]["params"], {"action": "wink_left"})
        self.assertEqual(res["cues"][3]["params"], {"lookX": -0.75, "lookY": 0.0})
        self.assertEqual(res["cues"][4]["params"], {"action": "blink"})
        self.assertEqual(res["cues"][5]["code"], "h0027")

    def test_unknown_and_invalid_tags_are_ignored_and_stripped(self):
        text = "Bonjour [face:inexistant] [cheeks:5.0] [foo:bar] [eye:middle:close] ami !"
        res = face_tags.parse_face_tags(text, auto_markup=False)
        self.assertEqual(res["clean_text"], "Bonjour ami !")
        self.assertEqual(res["cues"], [])

    def test_option_c_auto_markup_adds_defaults_without_duplicating_model_tags(self):
        # Local rules add tags on "je rougis" and "Chut", without changing spoken words.
        res1 = face_tags.parse_face_tags("Oh je rougis ! Chut !", auto_markup=True)
        self.assertEqual(res1["clean_text"], "Oh je rougis ! Chut !")
        tags1 = [c["tag"] for c in res1["cues"]]
        self.assertIn("[cheeks:on]", tags1)
        self.assertIn("[eye:right:close]", tags1)

        # If the model already placed a tag right before "Chut", local rules do not duplicate it.
        res2 = face_tags.parse_face_tags("[wink:left] Chut !", auto_markup=True)
        self.assertEqual(res2["clean_text"], "Chut !")
        self.assertEqual(len(res2["cues"]), 1)
        self.assertEqual(res2["cues"][0]["params"], {"action": "wink_left"})

    def test_validate_face_params_bounds(self):
        ok = face_tags.validate_face_params({"eyeL": 0.5, "blush": 0.8, "action": "wink_left", "mouth": "round"})
        self.assertEqual(ok["eyeL"], 0.5)
        self.assertEqual(ok["action"], "wink_left")
        for bad in (
            {},
            {"eyeR": 1.5},
            {"blush": -0.2},
            {"lookX": 2.0},
            {"action": "backflip"},
            {"mouth": "triangle"},
            {"unknown": 1},
        ):
            with self.assertRaises(ValueError):
                face_tags.validate_face_params(bad)


class ProtocolP2Test(unittest.TestCase):
    """Tests for P2 extension of robot-ws expression commands."""

    def test_expression_accepts_code_params_and_hold_ms(self):
        msg = robot_channel.build_command(
            "c1",
            "expression",
            {"code": "h0020", "params": {"blush": 0.7, "eyeR": 0.0}, "hold_ms": 900},
        )
        self.assertEqual(msg["action"], "expression")
        self.assertEqual(msg["code"], "h0020")
        self.assertEqual(msg["params"], {"blush": 0.7, "eyeR": 0.0})
        self.assertEqual(msg["hold_ms"], 900)

    def test_expression_accepts_params_only_and_rejects_bad_bounds(self):
        msg = robot_channel.build_command("c2", "expression", {"params": {"action": "wink_left"}})
        self.assertNotIn("code", msg)
        self.assertEqual(msg["params"], {"action": "wink_left"})
        with self.assertRaises(robot_channel.ProtocolError):
            robot_channel.build_command("c3", "expression", {})
        with self.assertRaises(robot_channel.ProtocolError):
            robot_channel.build_command("c4", "expression", {"params": {"eyeL": 2.0}})
        with self.assertRaises(robot_channel.ProtocolError):
            robot_channel.build_command("c5", "expression", {"params": {"blush": 0.5}, "hold_ms": 20000})

    def test_tags_to_commands_relays_face_tags(self):
        cmds = robot_channel.tags_to_commands("Coucou [move:forward] [wink:left] [cheeks:0.5]")
        self.assertEqual(cmds[0], ("motor", {"cmd": "forward"}))
        self.assertEqual(cmds[1], ("expression", {"params": {"action": "wink_left"}}))
        self.assertEqual(cmds[2], ("expression", {"params": {"blush": 0.5}, "hold_ms": 1800}))


class LipsyncTest(unittest.TestCase):
    """Tests for phoneme-based mouth estimation and volume fallback."""

    def test_lipsync_default_off_falls_back_to_volume(self):
        plan = face_lipsync.build_face_plan("[cheeks:on] Bonjour le monde !", duration_ms=1500)
        self.assertEqual(plan["lipsync_mode"], "volume")
        self.assertEqual(plan["mouth"], [])
        self.assertEqual(plan["clean_text"], "Bonjour le monde !")
        self.assertEqual(len(plan["cues"]), 1)
        self.assertEqual(plan["cues"][0]["at_ms"], 0)

    def test_lipsync_phonemes_with_envelope_segments(self):
        # 10 windows of silence (400 ms), 25 windows of speech (1000 ms), 5 windows of silence.
        env = [0.01] * 10 + [0.6] * 25 + [0.01] * 5
        plan = face_lipsync.build_face_plan(
            "Il était une fois un petit robot [eye:right:close] chut.",
            envelope=env,
            window_ms=40,
            lang="fr-fr",
            auto_markup=False,
            lipsync=True,
        )
        self.assertEqual(plan["lipsync_mode"], "phonemes")
        self.assertGreater(len(plan["mouth"]), 5)
        # First viseme starts at the beginning of the spoken segment (400 ms).
        self.assertGreaterEqual(plan["mouth"][0]["at_ms"], 400)
        # Last viseme closes the mouth to silence near the end of speech (<= 1400 ms).
        self.assertEqual(plan["mouth"][-1]["shape"], "silence")
        self.assertGreaterEqual(plan["mouth"][-1]["at_ms"], 1300)
        self.assertLessEqual(plan["mouth"][-1]["at_ms"], 1400)
        # Cue before "chut" lands inside the spoken segment, well after start.
        self.assertEqual(len(plan["cues"]), 1)
        self.assertGreater(plan["cues"][0]["at_ms"], 800)
        self.assertLessEqual(plan["cues"][0]["at_ms"], 1400)

    def test_lipsync_graceful_fallback_when_phonemizer_fails(self):
        with patch.object(face_lipsync, "phonemize_words", return_value=None):
            plan = face_lipsync.build_face_plan(
                "Bonjour [wink:right] ami",
                duration_ms=1200,
                auto_markup=False,
                lipsync=True,
            )
        self.assertEqual(plan["lipsync_mode"], "volume")
        self.assertEqual(plan["mouth"], [])
        self.assertEqual(len(plan["cues"]), 1)


class FacePlanHttpTest(unittest.TestCase):
    """End-to-end HTTP test for POST /robot/face_plan."""

    def setUp(self):
        robot_channel.reset_hub()

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                robot_channel.maybe_http(self, "POST", body)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_http_face_plan_endpoint(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=3)
        payload = json.dumps({
            "text": "[happy] Tu sais quoi ? [cheeks:on] Chut !",
            "duration_ms": 2000,
            "lipsync": True,
        }).encode("utf-8")
        conn.request("POST", "/robot/face_plan", body=payload, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = json.loads(resp.read().decode("utf-8"))
        conn.close()
        self.assertEqual(resp.status, 200)
        self.assertEqual(data["clean_text"], "Tu sais quoi ? Chut !")
        self.assertEqual(data["lipsync_mode"], "phonemes")
        self.assertGreaterEqual(len(data["cues"]), 1)
        self.assertGreater(len(data["mouth"]), 3)


if __name__ == "__main__":
    unittest.main()
