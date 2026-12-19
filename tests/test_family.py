from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from latch.broker import Run, Source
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
