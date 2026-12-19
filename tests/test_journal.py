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
