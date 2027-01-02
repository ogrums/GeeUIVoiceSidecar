"""Interception d'un web_search écrit en texte, rapide ou lourd, JSON ou flux."""

import json
import time
import unittest

import emo_server as server
from test_nanobot_delegation import Harness, json_text, sse_text


WRITTEN = '[happy] Je vais chercher la météo pour Paris demain. [web_search] "météo Paris demain"'


class QueryTests(unittest.TestCase):
    def test_extracts_known_forms(self):
        self.assertEqual(
            "météo Paris demain",
            server.extract_web_search_query(WRITTEN, "question"),
        )
        self.assertEqual(
            "météo demain",
            server.extract_web_search_query('[call:web_search{query:<|"|>météo demain<|"|>}]', "question"),
        )
        self.assertEqual(
            "météo Paris",
            server.extract_web_search_query("[web_search: météo Paris]", "question"),
        )
        self.assertEqual("question", server.extract_web_search_query("[WEB_SEARCH]", "question"))
        self.assertFalse(server.written_web_search("[happy] Demain il fera beau."))
        self.assertEqual("tag", server.delegation_reason("[delegate]"))
        self.assertEqual("tag", server.delegation_reason("[ask_heavy]"))


class InterceptTests(unittest.TestCase):
    def test_heavy_written_search_is_answered_from_results(self):
        seen = []
        original = server.duckduckgo_search

        def fake(query, max_results=5, timeout=30):
            seen.append(query)
            return "1. Paris demain : 8 degrés, pluie."

        server.duckduckgo_search = fake
        try:
            with Harness() as h:
                h.nanobot.replies["lourd"] = WRITTEN
                h.nanobot.replies["followup"] = "[neutral] Demain à Paris, 8 degrés et de la pluie."
                _, body = h.chat("Donne moi la météo de paris demain")
                reply = json_text(body)
                self.assertEqual(["météo Paris demain"], seen)
                self.assertNotIn("web_search", reply.lower())
                self.assertIn("8 degrés", reply)
                h.wait_restore()
                texts = h.nanobot.texts()
                self.assertTrue(any("résultats de recherche web" in t for t in texts))
                self.assertEqual(1, texts.count("/model lourd"))
        finally:
            server.duckduckgo_search = original

    def test_second_written_search_uses_fallback(self):
        original = server.duckduckgo_search
        server.duckduckgo_search = lambda query, max_results=5, timeout=30: "1. rien"
        try:
            with Harness() as h:
                h.nanobot.replies["lourd"] = WRITTEN
                h.nanobot.replies["followup"] = WRITTEN
                _, body = h.chat("Donne moi la météo de paris demain")
                self.assertEqual(server.DELEGATE_FALLBACK_TEXT, json_text(body))
                followups = [t for t in h.nanobot.texts() if "résultats de recherche web" in t]
                self.assertEqual(1, len(followups))
        finally:
            server.duckduckgo_search = original

    def test_real_answer_without_written_search_is_untouched(self):
        called = []
        original = server.duckduckgo_search
        server.duckduckgo_search = lambda *a, **k: called.append(a) or "no"
        try:
            with Harness() as h:
                h.nanobot.replies["lourd"] = "[neutral] Demain, éclaircies et 9 degrés."
                _, body = h.chat("Donne moi la météo de paris demain")
                self.assertIn("éclaircies", json_text(body))
                self.assertEqual([], called)
        finally:
            server.duckduckgo_search = original

    def test_delegate_tag_still_escalates(self):
        with Harness() as h:
            h.nanobot.replies["rapide"] = "[delegate]"
            h.nanobot.replies["lourd"] = "[happy] Réponse du lourd."
            _, body = h.chat("une question simple")
            self.assertIn("Réponse du lourd.", json_text(body))
            h.wait_restore()
            self.assertIn("/model lourd", h.nanobot.texts())

    def test_stream_heavy_written_search(self):
        original = server.duckduckgo_search
        server.duckduckgo_search = lambda query, max_results=5, timeout=30: "1. résultat"
        try:
            with Harness() as h:
                h.nanobot.replies[("lourd", True)] = ["[happy] Je vais chercher. ", '[web_search] "actu robot"']
                h.nanobot.replies["followup"] = "[neutral] Voici l'actualité."
                _, body = h.chat("Donne moi la météo de paris demain", stream=True)
                text = sse_text(body)
                self.assertNotIn("web_search", text.lower())
                self.assertIn("actualité", text)
                self.assertIn(b"data: [DONE]", body)
        finally:
            server.duckduckgo_search = original


if __name__ == "__main__":
    unittest.main()
