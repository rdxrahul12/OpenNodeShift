# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Local NER tests. Skipped when spaCy or the model is not installed."""

from __future__ import annotations

import os
import sys
import threading
import unittest
import urllib.request
import json

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "services", "detect"))
sys.path.insert(0, os.path.join(ROOT, "services", "gateway"))

import app as detect_app  # noqa: E402
from onds_detect.engine import MapStore, mask_text, ner_status, restore_text  # noqa: E402

_NER = ner_status()


class NerTests(unittest.TestCase):
    @unittest.skipUnless(_NER.get("loaded"), "NER model not installed")
    def test_ner_finds_person_without_heuristic_trigger(self):
        store = MapStore()
        result = mask_text(store, "ws_ner", "conv_ner", "I met Zendaya at the office yesterday.")
        self.assertIn("<PERSON_", result.masked_text)
        self.assertNotIn("Zendaya", result.masked_text)
        detectors = [e.get("detector") for e in result.entities]
        self.assertIn("ner_person", detectors)
        restored = restore_text(store, "ws_ner", "conv_ner", result.masked_text, None)
        self.assertIn("Zendaya", restored["restored_text"])

    @unittest.skipUnless(_NER.get("loaded"), "NER model not installed")
    def test_ner_finds_organization(self):
        result = mask_text(None, "lab", "lab", "The board asked Zendaya about Falcon Bank.", ephemeral=True)
        self.assertIn("<ORGANIZATION_", result.masked_text)
        self.assertIn("<PERSON_", result.masked_text)
        self.assertNotIn("Falcon Bank", result.masked_text)

    @unittest.skipUnless(_NER.get("loaded"), "NER model not installed")
    def test_health_reports_ner_loaded(self):
        server = detect_app.make_server("127.0.0.1", 0)
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}/healthz", timeout=10) as resp:
                health = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(health["ner_loaded"])
            self.assertEqual(health["name_detector"], "spacy+heuristic")
        finally:
            server.shutdown()
            server.server_close()

    def test_heuristic_fallback_still_works(self):
        # Rules and heuristic run regardless of whether the NER model is present.
        result = mask_text(MapStore(), "ws", "conv", "Email Sarah Malik at Acme Holdings.", ephemeral=False)
        self.assertIn("<PERSON_", result.masked_text)
        self.assertIn("<ORGANIZATION_", result.masked_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
