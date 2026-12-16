# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Detection tests derived from research/specs/anonymization.md §5 (MVP: rules).

Run: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "services", "detect"))

from onds_detect.engine import MapStore, mask_text, restore_text  # noqa: E402


def do_mask(text, store=None, conv="c1", options=None):
    store = store or MapStore()
    return store, mask_text(store, "ws", conv, text, options)


class RuleTests(unittest.TestCase):
    def test_t01_demo_sample(self):
        store, res = do_mask(
            "Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about the contract renewal."
        )
        self.assertEqual(
            res.masked_text,
            "Draft a reply to <PERSON_1> (<EMAIL_ADDRESS_1>) at <ORGANIZATION_1> about the contract renewal.",
        )
        out = restore_text(store, "ws", "c1", "Dear <PERSON_1> at <ORGANIZATION_1>, mail <EMAIL_ADDRESS_1>.")
        self.assertEqual(
            out["restored_text"],
            "Dear Sarah Malik at Acme Holdings, mail sarah.malik@acme-holdings.com.",
        )

    def test_t02_person(self):
        _, res = do_mask("Email Fatima Al Mansoori about the renewal.")
        self.assertEqual(res.masked_text, "Email <PERSON_1> about the renewal.")

    def test_t03_email(self):
        _, res = do_mask("Contact fatima.almansoori@example.ae today.")
        self.assertEqual(res.masked_text, "Contact <EMAIL_ADDRESS_1> today.")
        self.assertEqual(res.counts_by_type.get("EMAIL_ADDRESS"), 1)

    def test_t04_phone(self):
        store, res = do_mask("Call +971 50 123 4567 now.")
        self.assertEqual(res.masked_text, "Call <PHONE_NUMBER_1> now.")
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Call +971 50 123 4567 now.")

    def test_t05_emirates_id_fails_luhn_but_masked(self):
        store, res = do_mask("Emirates ID 784-1988-1234567-1 on file.")
        self.assertEqual(res.masked_text, "Emirates ID <EMIRATES_ID_1> on file.")
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Emirates ID 784-1988-1234567-1 on file.")

    def test_t06_iban_with_spaces(self):
        store, res = do_mask("Pay to AE07 0331 2345 6789 0123 456.")
        self.assertEqual(res.masked_text, "Pay to <IBAN_1>.")
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Pay to AE07 0331 2345 6789 0123 456.")

    def test_t07_card_luhn(self):
        _, res = do_mask("Card 4111 1111 1111 1111 expires soon.")
        self.assertEqual(res.masked_text, "Card <CARD_1> expires soon.")

    def test_t08_trn_context(self):
        _, res = do_mask("Our TRN is 100123456700003.")
        self.assertEqual(res.masked_text, "Our TRN is <TRN_1>.")

    def test_t09_health_context(self):
        _, res = do_mask("The patient has Asthma.")
        self.assertEqual(res.masked_text, "The patient has <HEALTH_1>.")

    def test_t10_api_key(self):
        _, res = do_mask("Use api_key=EXAMPLE-7f3a9c2e1b in the call.")
        self.assertEqual(res.masked_text, "Use <API_KEY_1> in the call.")

    def test_t11_ip(self):
        _, res = do_mask("Server 192.0.2.10 is down.")
        self.assertEqual(res.masked_text, "Server <IP_1> is down.")

    def test_t12_confidential_marker(self):
        _, res = do_mask("CONFIDENTIAL. Do not forward.")
        self.assertEqual(res.masked_text, "<CONFIDENTIAL_1>")

    def test_t13_arabic_name(self):
        store, res = do_mask("أرسل العقد إلى سارة مالك قبل يوم الخميس.")
        self.assertEqual(res.masked_text, "أرسل العقد إلى <PERSON_1> قبل يوم الخميس.")
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "أرسل العقد إلى سارة مالك قبل يوم الخميس.")

    def test_t14_arabic_indic_digits(self):
        store, res = do_mask("الهوية ٧٨٤-١٩٨٨-١٢٣٤٥٦٧-١")
        self.assertEqual(res.masked_text, "الهوية <EMIRATES_ID_1>")
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "الهوية ٧٨٤-١٩٨٨-١٢٣٤٥٦٧-١")

    def test_t18_literal_placeholder_collision(self):
        store, res = do_mask(
            "Keep the literal text <PERSON_1> in the template. Then email Sarah Malik."
        )
        self.assertEqual(
            res.masked_text,
            "Keep the literal text <LITERAL_1> in the template. Then email <PERSON_1>.",
        )
        out = restore_text(store, "ws", "c1", "Text <LITERAL_1> and <PERSON_1>.", res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Text <PERSON_1> and Sarah Malik.")

    def test_t22_custom_entities(self):
        opts = {
            "custom_entities": [
                {"name": "Employee ID", "kind": "regex", "pattern": r"EMP-\d{5}"},
                {"name": "Project codename", "kind": "keyword", "values": ["Falcon-X"]},
            ]
        }
        store = MapStore()
        res = mask_text(store, "ws", "c1", "Employee ID EMP-10231 on Project Falcon-X.", opts)
        self.assertEqual(
            res.masked_text,
            "Employee ID <CUSTOM_EMPLOYEE_ID_1> on Project <CUSTOM_PROJECT_CODENAME_1>.",
        )
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Employee ID EMP-10231 on Project Falcon-X.")

    def test_t27_email_no_nested_person(self):
        _, res = do_mask("Email sarah.malik@acme-holdings.com now.")
        self.assertEqual(res.masked_text, "Email <EMAIL_ADDRESS_1> now.")
        self.assertEqual(res.counts_by_type, {"EMAIL_ADDRESS": 1})

    def test_amount_currency_symbols(self):
        cases = [
            ("Pay $12,500.00 now.", "Pay <AMOUNT_1> now."),
            ("Cost is $100.", "Cost is <AMOUNT_1>."),
            ("Total US$250 due.", "Total <AMOUNT_1> due."),
            ("Fee of \u20ac50 applies.", "Fee of <AMOUNT_1> applies."),
            ("Budget \u00a32000 approved.", "Budget <AMOUNT_1> approved."),
            ("Price \u00a5500 only.", "Price <AMOUNT_1> only."),
            ("Charge \u20b9100 today.", "Charge <AMOUNT_1> today."),
            ("Cost 100 AED total.", "Cost <AMOUNT_1> total."),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                _, res = do_mask(text)
                self.assertEqual(res.masked_text, expected)

    def test_amount_restore_keeps_symbol(self):
        store, res = do_mask("Pay \u20ac50 now.")
        out = restore_text(store, "ws", "c1", res.masked_text, res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Pay \u20ac50 now.")


class ConsistencyAndRestoreTests(unittest.TestCase):
    def test_t15_short_name_reuses_placeholder(self):
        store = MapStore()
        r1 = mask_text(store, "ws", "c1", "Email Sarah Malik at Acme Holdings.")
        self.assertEqual(r1.masked_text, "Email <PERSON_1> at <ORGANIZATION_1>.")
        r4 = mask_text(store, "ws", "c1", "Review Sarah's contract.")
        self.assertEqual(r4.masked_text, "Review <PERSON_1>'s contract.")
        r9 = mask_text(store, "ws", "c1", "Call Sarah.")
        self.assertEqual(r9.masked_text, "Call <PERSON_1>.")
        out = restore_text(store, "ws", "c1", "<PERSON_1>'s contract is ready.", r9.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Sarah Malik's contract is ready.")

    def test_t16_second_person_gets_next_number(self):
        store = MapStore()
        mask_text(store, "ws", "c1", "Email Sarah Malik at Acme Holdings.")
        r2 = mask_text(store, "ws", "c1", "Our client Nadia asked about pricing.")
        self.assertEqual(r2.masked_text, "Our client <PERSON_2> asked about pricing.")
        r6 = mask_text(store, "ws", "c1", "Send Nadia the quote.")
        self.assertEqual(r6.masked_text, "Send <PERSON_2> the quote.")

    def test_t19_unknown_placeholder_left_alone(self):
        store = MapStore()
        res = mask_text(store, "ws", "c1", "Email Sarah Malik.")
        out = restore_text(store, "ws", "c1", "Dear <PERSON_1>, ref <PERSON_7>.", res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Dear Sarah Malik, ref <PERSON_7>.")
        self.assertIn("unknown_placeholder", out["warnings"])

    def test_t20_case_insensitive_type_restore(self):
        store = MapStore()
        res = mask_text(store, "ws", "c1", "Email Sarah Malik.")
        out = restore_text(store, "ws", "c1", "Dear <person_1>,", res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Dear Sarah Malik,")
    
    def test_literal_placeholder_reused_and_case_sensitive(self):
        store = MapStore()
        res = mask_text(store, "ws", "c1", "Use <PERSON_1> and <PERSON_1> and <person_1> here.")
        # Same literal is reused; a different-case literal gets its own entry.
        self.assertEqual(res.masked_text, "Use <LITERAL_1> and <LITERAL_1> and <LITERAL_2> here.")
        out = restore_text(
            store, "ws", "c1", "A <LITERAL_1> B <LITERAL_2>", res.placeholder_map_version
        )
        self.assertEqual(out["restored_text"], "A <PERSON_1> B <person_1>")
        self.assertNotIn("malformed_placeholder", out["warnings"])

    def test_malformed_placeholder_warnings(self):
        store = MapStore()
        res = mask_text(store, "ws", "c1", "Email Sarah Malik.")
        # Bare placeholder without brackets.
        out = restore_text(store, "ws", "c1", "Dear PERSON_1, hello.", res.placeholder_map_version)
        self.assertEqual(out["restored_text"], "Dear PERSON_1, hello.")
        self.assertIn("malformed_placeholder", out["warnings"])
        # Spaced brackets are also malformed.
        out2 = restore_text(store, "ws", "c1", "Dear < PERSON_1 >, hello.", res.placeholder_map_version)
        self.assertEqual(out2["restored_text"], "Dear < PERSON_1 >, hello.")
        self.assertIn("malformed_placeholder", out2["warnings"])
        # A valid placeholder restores with no malformed warning.
        out3 = restore_text(store, "ws", "c1", "Dear <PERSON_1>, hello.", res.placeholder_map_version)
        self.assertEqual(out3["restored_text"], "Dear Sarah Malik, hello.")
        self.assertNotIn("malformed_placeholder", out3["warnings"])
        # An unrelated token of an unknown type does not trigger the warning.
        out4 = restore_text(store, "ws", "c1", "Ref FOO_1 here.", res.placeholder_map_version)
        self.assertEqual(out4["restored_text"], "Ref FOO_1 here.")
        self.assertNotIn("malformed_placeholder", out4["warnings"])

    def test_t26_maps_are_scoped_per_conversation(self):
        store = MapStore()
        a = mask_text(store, "ws", "chatA", "Email Sarah Malik.")
        b = mask_text(store, "ws", "chatB", "Email Sarah Malik.")
        self.assertEqual(a.masked_text, "Email <PERSON_1>.")
        self.assertEqual(b.masked_text, "Email <PERSON_1>.")
        self.assertEqual(len(store._maps), 2)
        self.assertEqual(store._maps[("ws", "chatA")].entries["<PERSON_1>"].value, "Sarah Malik")

    def test_ephemeral_lab_map_returns_mapping_and_stores_nothing(self):
        store = MapStore()
        res = mask_text(None, "ws", "lab", "Email Sarah Malik at Acme Holdings.", ephemeral=True)
        self.assertIn("<PERSON_1>", res.mapping)
        self.assertEqual(res.mapping["<PERSON_1>"], "Sarah Malik")
        # store was not touched
        self.assertEqual(getattr(store, "_maps"), {})

    def test_version_mismatch_raises(self):
        store = MapStore()
        mask_text(store, "ws", "c1", "Email Sarah Malik.")
        with self.assertRaises(ValueError):
            restore_text(store, "ws", "c1", "<PERSON_1>", version=0)

    def test_types_disabled_skips_type(self):
        _, res = do_mask("Email Sarah Malik at sarah@example.ae.", options={"types_disabled": ["EMAIL_ADDRESS"]})
        self.assertNotIn("EMAIL_ADDRESS", res.counts_by_type)


if __name__ == "__main__":
    unittest.main(verbosity=2)
