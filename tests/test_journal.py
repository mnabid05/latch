import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from latch.store import IntegrityError, Store


class JournalTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / "test #?.db"
        self.store = Store(self.path, b"k" * 32)

    def test_ambiguous_locations_and_escaped_names(self):
        for value in ("   ", "file:temp?mode=memory", "FILE:temp", b"journal"):
            with self.assertRaises(ValueError):
                Store(value, b"k" * 32)
        self.store.append({"ok": True})
        audit = Store(self.path, b"k" * 32, initialize=False)
        self.assertEqual(self.store.read(), audit.read())

    def test_location_survives_working_directory_change(self):
        old = os.getcwd()
        try:
            os.chdir(self.path.parent)
            store = Store(self.path.name, b"k" * 32)
            os.chdir(old)
            store.append({"ok": True})
        finally:
            os.chdir(old)
        self.assertEqual(len(self.store.read()), 1)

    def test_after_insert_changes_cancel_authorization(self):
        for sql in ("DELETE FROM latch_audit_v1", "UPDATE latch_audit_v1 SET body = '{}'"):
            with self.store._transaction(write=True) as db:
                db.execute("CREATE TRIGGER change AFTER INSERT ON latch_audit_v1 "
                           f"BEGIN {sql}; END")
            with self.assertRaises(IntegrityError):
                self.store.append({"id": 123}, nonce="once")
            self.assertEqual(self.store.read(), [])
            with self.store._transaction(write=True) as db:
                db.execute("DROP TRIGGER change")
        self.assertEqual(self.store.append({}, nonce="once")["seq"], 1)

    def test_bad_writes_never_spend_grants(self):
        for event in ({"large": "x"*65536}, {"bad": object()}):
            with self.assertRaises(ValueError):
                self.store.append(event, nonce="once")
        for invalid in ((True, 2), (1, 0), (1,), (0, float("inf"))):
            with self.assertRaises(ValueError):
                self.store.append({}, nonce="once", valid_ns=invalid)
        self.assertEqual(self.store.append({}, nonce="once")["seq"], 1)

    def test_head_validates_the_suffix_even_after_matching_checkpoint(self):
        self.assertEqual(self.store.head()["seq"], 0)
        self.store.append({})
        first = self.store.head()
        self.store.append({})
        self.assertEqual(self.store.head(first)["seq"], 2)
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE latch_audit_v1 SET body='changed' WHERE seq=2")
        db.close()
        with self.assertRaises(IntegrityError):
            self.store.head(first)

    def test_head_rejects_coercion_and_extra_fields(self):
        self.store.append({})
        for changes in ({"seq": True}, {"seq": 1.0}, {"extra": 1}, {"seq": 0}):
            with self.assertRaises(ValueError):
                self.store.head({**self.store.head(), **changes})

    def test_streaming_report_does_not_use_snapshot_reader(self):
        self.store.append({"rule": "DLP-01", "outcome": "block"})
        self.store.append({"rule": "sensitive", "outcome": "confidential"})
        self.store.read = lambda: self.fail("materialized journal")
        self.assertEqual(self.store.report(), {
            "events": 2, "verdict_outcomes": {"other/block": 1, "other/other": 1},
            "by_rule": {"DLP-01": 1, "other": 1},
            "by_outcome": {"block": 1, "other": 1}})

    def test_report_distinguishes_review_events_from_redemptions(self):
        for status in ("approved", "allow", "block"):
            self.store.append({"outcome": status, "verdict": "review"})
        self.assertEqual(self.store.report()["verdict_outcomes"],
                         {"review/allow": 1, "review/approved": 1, "review/block": 1})

    def test_window_still_verifies_unseen_records(self):
        for _ in range(4):
            self.store.append({})
        self.assertEqual(self.store.read(after=1, limit=2), self.store.read()[1:3])
        for limit in (-1, True, 5001):
            with self.assertRaises(ValueError):
                self.store.read(limit=limit)
        with self.store._transaction(write=True) as db:
            db.execute("DELETE FROM latch_audit_v1 WHERE seq = 3")
        with self.assertRaises(IntegrityError):
            self.store.read(limit=1)
