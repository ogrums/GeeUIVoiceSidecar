"""Tests unitaires pour mood_engine et ses endpoints HTTP dans emo_server."""

from datetime import datetime
from http.server import ThreadingHTTPServer
import json
import os
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

import emo_server
import mood_engine


class FakeClock:
    def __init__(self, ts):
        self.ts = float(ts)

    def __call__(self):
        return self.ts

    def advance(self, seconds):
        self.ts += float(seconds)


class MoodEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_path = os.path.join(self.tmp.name, "mood_state.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_circadian_targets_paris_day_vs_night(self):
        noon = datetime(2026, 12, 20, 14, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        night = datetime(2026, 12, 20, 2, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        e_day, _, c_day = mood_engine.circadian_targets(noon, "curieux_pose")
        e_night, _, c_night = mood_engine.circadian_targets(night, "curieux_pose")
        self.assertGreater(e_day, 0.6)
        self.assertLess(e_night, 0.35)
        self.assertGreater(c_day, c_night)

    def test_bounds_and_persistence(self):
        noon = datetime(2026, 12, 20, 14, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        clock = FakeClock(noon)
        eng = mood_engine.MoodEngine(state_path=self.state_path, now_fn=clock, prompt_inject=True)
        for _ in range(30):
            eng.on_interaction(person_id="john", name="John", tone="happy")
        snap = eng.snapshot()
        self.assertLessEqual(snap["energy"], 0.95)
        self.assertLessEqual(snap["valence"], 0.90)
        self.assertGreaterEqual(snap["curiosity"], 0.20)
        self.assertTrue(os.path.exists(self.state_path))

        # Rechargement depuis le disque
        eng2 = mood_engine.MoodEngine(state_path=self.state_path, now_fn=clock, prompt_inject=True)
        full = eng2.full_state()
        self.assertIn("john", full["people"])
        self.assertEqual(full["people"]["john"]["interactions_count"], 30)
        self.assertGreater(full["people"]["john"]["familiarity"], 0.5)

    def test_idle_curiosity_rises_and_decay_returns_to_equilibrium(self):
        morning = datetime(2026, 12, 20, 10, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        clock = FakeClock(morning)
        eng = mood_engine.MoodEngine(state_path=self.state_path, now_fn=clock)
        eng.on_interaction(person_id="john", name="John", tone="neutral")
        c_after_chat = eng.snapshot()["curiosity"]
        clock.advance(5 * 3600)  # 5 h sans échange en journée (15 h)
        c_after_idle = eng.snapshot()["curiosity"]
        self.assertGreater(c_after_idle, c_after_chat)
        self.assertLessEqual(c_after_idle, 0.85)

    def test_prompt_prefix_respects_flags(self):
        noon = datetime(2026, 12, 20, 14, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        clock = FakeClock(noon)
        eng = mood_engine.MoodEngine(state_path=self.state_path, now_fn=clock, prompt_inject=True)
        eng.on_interaction(person_id="john", name="John", tone="happy")
        prefix = eng.prompt_prefix("john")
        self.assertIn("humeur:", prefix)
        self.assertIn("John", prefix)

        eng_off = mood_engine.MoodEngine(state_path=self.state_path, now_fn=clock, enabled=False, prompt_inject=True)
        self.assertEqual(eng_off.prompt_prefix("john"), "")

    def test_reset_restores_equilibrium(self):
        noon = datetime(2026, 12, 20, 14, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        clock = FakeClock(noon)
        eng = mood_engine.MoodEngine(state_path=self.state_path, now_fn=clock)
        for _ in range(10):
            eng.on_interaction(person_id="john", name="John", tone="angry")
        res = eng.reset(keep_people=True)
        self.assertEqual(res["people_count"], 1)
        self.assertAlmostEqual(res["valence"], 0.66, places=2)
        res2 = eng.reset(keep_people=False)
        self.assertEqual(res2["people_count"], 0)


class MoodHttpTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prev_engine = mood_engine.engine()
        noon = datetime(2026, 12, 20, 14, 0, tzinfo=mood_engine.PARIS_TZ).timestamp()
        self.eng = mood_engine.MoodEngine(
            state_path=os.path.join(self.tmp.name, "mood.json"),
            now_fn=FakeClock(noon),
        )
        mood_engine.set_engine(self.eng)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), emo_server.Handler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        mood_engine.set_engine(self.prev_engine)
        self.tmp.cleanup()

    def _get(self, path):
        with urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())

    def _post(self, path, payload):
        req = Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode())

    def test_get_mood_and_robot_pending_and_reset(self):
        code, body = self._get("/v1/mood")
        self.assertEqual(code, 200)
        self.assertEqual(body["temperament"], "curieux_pose")
        self.assertIn("label", body)

        code, pending = self._get("/v1/robot/pending")
        self.assertEqual(code, 200)
        self.assertEqual(pending["items"], [])
        self.assertIn("mood", pending)
        for k in ("label", "energy", "valence", "curiosity"):
            self.assertIn(k, pending["mood"])

        self.eng.on_interaction(person_id="john", name="John", tone="happy")
        code, reset_body = self._post("/v1/mood/reset", {"keep_people": False})
        self.assertEqual(code, 200)
        self.assertEqual(reset_body["people_count"], 0)


if __name__ == "__main__":
    unittest.main()
