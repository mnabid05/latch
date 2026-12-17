from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from latch.store import IntegrityError, Store


class AnchorTests(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "journal.db"
        self.key = b"x" * 32
        self.base = Store(self.path, self.key)
        self.base.append({"one": 1})
        row = self.base.append({"two": 2})
        self.anchor = {"seq": 2, "digest": row["digest"]}
        self.pinned = Store(self.path, self.key, checkpoint=self.anchor)

    def test_missing_or_divergent_prefix_stops_writes(self):
        with sqlite3.connect(self.path) as conn:
            conn.execute("DELETE FROM latch_audit_v1 WHERE seq = 2")
        conn.close()
        self.assertFalse(self.pinned.verify())
        with self.assertRaises(IntegrityError):
            self.pinned.append({"possible": "replay"})
        self.base.append({"two": 3})
        with self.assertRaises(IntegrityError):
            self.pinned.read()
        with self.assertRaises(IntegrityError):
            self.pinned.append({"bad": "branch"})

    def test_newer_rows_and_immutable_anchor(self):
        self.anchor.clear()
        self.assertEqual(3, self.pinned.append({"three": 3})["seq"])
        self.assertTrue(self.pinned.verify())

    def test_zero_and_invalid_anchor_rejected(self):
        for value in [{}, {"seq": 0, "digest": "0"*64}, {"seq": True, "digest": "a"*64}]:
            with self.assertRaises(ValueError):
                Store(self.path, self.key, checkpoint=value)
