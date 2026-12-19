from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from latch.broker import Limits, Run, Source
from latch.gateway import Gateway
from latch.store import Store


class FamilyTests(unittest.TestCase):
    message = {"tool": "chat.post", "destination": "#team", "payload": "Résumé"}

    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.db = Store(Path(d.name) / "journal.db", b"z"*32)
        self.gate = Gateway(self.db, b"z"*32)

    def start(self, **kw):
        root = Run(self.gate, agent="Root", session="start", purpose="Summarize", **kw)
        root.observe(Source("doc", "Source", "trusted", "internal", "Example"))
        return root

    def child(self, root, session="new", **kw):
        return root.handoff(agent="Child", session=session, purpose="Prepare", **kw)

    def test_siblings_cannot_share_session_or_approval_identity(self):
        root = self.start()
        left = self.child(root, "left")
        right = self.child(root, "right")
        self.child(left)
        for run in (root, right, left):
            with self.assertRaises(ValueError):
                self.child(run)
        # Independent roots have separate registries.
        self.child(self.start())

    def test_depth_and_total_session_caps_are_independent(self):
        root = self.start(limits=Limits(max_depth=1, max_sessions=3))
        first = self.child(root)
        with self.assertRaisesRegex(PermissionError, "depth"):
            self.child(first, "nested")
        self.child(root, "nested")
        with self.assertRaisesRegex(PermissionError, "Session"):
            self.child(root, "another")
        for kwargs in ({"max_depth": True}, {"max_sessions": 0}, {"max_depth": -1}):
            with self.assertRaises(ValueError):
                Limits(**kwargs)

    def test_denials_refund_and_successes_consume_shared_budget(self):
        root = self.start(limits=Limits(max_deliveries=1))
        other = self.child(root)
        root.submit({**self.message, "destination": "#unknown"})
        self.assertTrue(other.submit(self.message)["authorized"])
        with self.assertRaises(PermissionError):
            root.submit(self.message)
        self.assertEqual(len(self.db.read()), 2)

    def test_uncertain_commit_cannot_release_a_reserved_slot(self):
        root = self.start(limits=Limits(max_deliveries=1))
        with patch.object(self.gate, "authorize", side_effect=OSError):
            with self.assertRaises(OSError):
                root.submit(self.message)
        with self.assertRaises(PermissionError):
            root.submit(self.message)
        self.assertFalse(root.outbox)

    def test_count_utf8_bytes_across_the_family_without_partial_reservations(self):
        root = self.start(limits=Limits(max_bytes=9, max_deliveries=2))
        self.child(root).submit(self.message)  # Eight bytes, six characters.
        with self.assertRaisesRegex(PermissionError, "byte"):
            root.submit({**self.message, "payload": "λ"})
        root.submit({**self.message, "payload": "x"})
        self.assertEqual(len(self.db.read()), 2)

    def test_usage_is_detached_and_free_of_identifiers(self):
        root = self.start()
        child = self.child(root)
        snap = child.usage()
        snap.clear()
        child.submit(self.message)
        self.assertEqual(root.usage(), {"sessions": 2, "depth": 0,
                                      "deliveries_reserved": 1, "bytes_reserved": 8})
        self.assertEqual(child.usage()["depth"], 1)

    def test_stop_applies_to_all_existing_children_and_is_idempotent(self):
        root = self.start()
        child = self.child(root)
        child.submit(self.message)
        child.stop_family()
        root.stop_family()
        for run in (root, child):
            for op in (lambda: self.child(run, "newer"), lambda: run.review_copy(self.message),
                       lambda: run.submit(self.message),
                       lambda: run.observe(Source("x", "X", "trusted", "public", "X"))):
                with self.assertRaises(PermissionError):
                    op()
        self.assertEqual(len(child.outbox), 1)
        self.assertEqual(len(self.db.read()), 1)

    def test_siblings_racing_for_final_capacity_cannot_overspend(self):
        from threading import Barrier

        root = self.start(limits=Limits(max_deliveries=2, max_bytes=16))
        actors = [self.child(root, str(i)) for i in range(8)]
        start = Barrier(len(actors), timeout=10)

        def attempt(child):
            start.wait()
            try:
                return child.submit(self.message)["authorized"]
            except PermissionError:
                return False

        with ThreadPoolExecutor(len(actors)) as pool:
            self.assertEqual(sum(pool.map(attempt, actors)), 2)
        self.assertEqual(sum(len(c.outbox) for c in actors), 2)
        self.assertEqual(root.usage()["bytes_reserved"], 16)
        self.assertEqual(len(self.db.read()), 2)

    def test_duplicate_session_race_has_one_winner(self):
        root = self.start()
        actors = [self.child(root, str(i)) for i in range(8)]

        def attempt(actor):
            try:
                self.child(actor, "same")
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(len(actors)) as pool:
            self.assertEqual(sum(pool.map(attempt, actors)), 1)
        self.assertEqual(root.usage()["sessions"], 10)
