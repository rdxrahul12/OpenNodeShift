# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Optional Postgres persistence tests.

These tests run only when ONDS_TEST_DATABASE_URL, ONDS_DATABASE_URL or
DATABASE_URL is set and psycopg is installed. They are skipped otherwise so
the default suite stays runnable without a database.
"""

from __future__ import annotations

import base64
import os
import sys
import uuid
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "services", "detect"))
sys.path.insert(0, os.path.join(ROOT, "services", "gateway"))

DB_URL = (
    os.environ.get("ONDS_TEST_DATABASE_URL")
    or os.environ.get("ONDS_DATABASE_URL")
    or os.environ.get("DATABASE_URL")
)

TEST_KEY = base64.urlsafe_b64encode(b"t" * 32).decode("ascii")
OTHER_KEY = base64.urlsafe_b64encode(b"o" * 32).decode("ascii")

try:
    import psycopg  # noqa: F401

    _PSYCOPG = True
except Exception:  # pragma: no cover
    _PSYCOPG = False

try:
    import cryptography  # noqa: F401

    _CRYPTO = True
except Exception:  # pragma: no cover
    _CRYPTO = False


@unittest.skipUnless(_CRYPTO, "cryptography not installed")
class MapEncryptionUnitTests(unittest.TestCase):
    def test_round_trip_and_wrong_key(self):
        from onds_detect.engine import (
            _load_map_key,
            decrypt_map_payload,
            encrypt_map_payload,
        )

        key = _load_map_key(TEST_KEY)
        other = _load_map_key(OTHER_KEY)
        token = encrypt_map_payload('{"value":"Sarah Malik"}', key, "ws", "conv")
        self.assertNotIn("Sarah", token)
        self.assertEqual(
            decrypt_map_payload(token, key, "ws", "conv"),
            '{"value":"Sarah Malik"}',
        )
        with self.assertRaises(Exception):
            decrypt_map_payload(token, other, "ws", "conv")
        with self.assertRaises(Exception):
            decrypt_map_payload(token, key, "ws", "other-conv")

    def test_bad_key_rejected(self):
        from onds_detect.engine import _load_map_key

        with self.assertRaises(RuntimeError):
            _load_map_key("not-base64!!")
        with self.assertRaises(RuntimeError):
            _load_map_key(base64.urlsafe_b64encode(b"short").decode())


@unittest.skipUnless(DB_URL and _PSYCOPG and _CRYPTO, "Postgres not available")
class PostgresDetectionMapTests(unittest.TestCase):
    def test_map_persists_across_store_instances(self):
        from onds_detect.engine import PostgresMapStore, mask_text, restore_text

        conv = "pgtest-" + uuid.uuid4().hex
        store = PostgresMapStore(DB_URL, key=TEST_KEY)
        res = mask_text(store, "ws", conv, "Email Sarah Malik.")
        self.assertEqual(res.masked_text, "Email <PERSON_1>.")

        store2 = PostgresMapStore(DB_URL, key=TEST_KEY)
        out = restore_text(store2, "ws", conv, "<PERSON_1>", res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Sarah Malik")

    def test_stored_rows_are_encrypted_and_not_plain_pii(self):
        from onds_detect.engine import PostgresMapStore, mask_text

        conv = "pgtest-" + uuid.uuid4().hex
        store = PostgresMapStore(DB_URL, key=TEST_KEY)
        res = mask_text(
            store, "ws", conv, "Email Sarah Malik at sarah.malik@example.com."
        )
        self.assertIn("<PERSON_1>", res.masked_text)
        self.assertIn("<EMAIL_ADDRESS_1>", res.masked_text)

        with store._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT data, ciphertext FROM {store.table} "
                    "WHERE workspace_id = %s AND conversation_id = %s",
                    ("ws", conv),
                )
                row = cur.fetchone()
        self.assertIsNotNone(row)
        data, ciphertext = row
        self.assertIsNone(data)
        self.assertTrue(ciphertext)
        self.assertNotIn("Sarah", ciphertext)
        self.assertNotIn("sarah.malik@example.com", ciphertext)
        self.assertNotIn("example.com", ciphertext)

        # Wrong key must fail to decrypt, not return plaintext.
        wrong = PostgresMapStore(DB_URL, key=OTHER_KEY)
        with self.assertRaises(Exception):
            wrong._load("ws", conv)

    def test_missing_or_bad_key_fails_closed(self):
        from onds_detect.engine import PostgresMapStore

        with self.assertRaises(RuntimeError):
            PostgresMapStore(DB_URL, key="not-base64!!")
        with self.assertRaises(RuntimeError):
            PostgresMapStore(DB_URL, key=base64.urlsafe_b64encode(b"short").decode())


@unittest.skipUnless(DB_URL and _PSYCOPG, "Postgres not available")


@unittest.skipUnless(DB_URL and _PSYCOPG, "Postgres not available")
class PostgresAuditAndUsageTests(unittest.TestCase):
    def test_audit_and_usage_rows_persist(self):
        from onds_gateway.audit import AuditLog, UsageMeter

        audit = AuditLog(database_url=DB_URL)
        row = {
            "request_id": "req-" + uuid.uuid4().hex,
            "actor": "key_test",
            "workspace_id": "ws_test",
            "conversation_id": "conv-" + uuid.uuid4().hex,
            "path": "/v1/chat/completions",
            "model_requested": "auto",
            "model_used": "opend-echo",
            "status": 200,
            "decision": "allowed",
            "reason_code": None,
            "latency_ms": 12.5,
            "entity_counts": {"PERSON": 1},
            "entity_total": 1,
            "usage": {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
            "masked_request_sha256": "abc",
            "warnings": [],
        }
        audit.write(row)
        rows = audit.read_rows()
        self.assertTrue(any(r.get("request_id") == row["request_id"] for r in rows))

        meter = UsageMeter(DB_URL)
        meter.write(row)
        usage_rows = meter.read_rows()
        self.assertTrue(any(r.get("request_id") == row["request_id"] for r in usage_rows))
        match = next(r for r in usage_rows if r.get("request_id") == row["request_id"])
        self.assertEqual(match.get("input_tokens"), 3)
        self.assertEqual(match.get("output_tokens"), 4)
        self.assertEqual(match.get("total_tokens"), 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
