from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Barrier
import unittest

from latch.gateway import Gateway
from latch.store import Store
from tests.test_gateway import example


class RevocationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(Path(tmp.name) / "audit.db", b"x" * 32)
        self.gate = Gateway(self.store, b"x" * 32)
        self.p = example()
        self.token = self.gate.approve(self.p, "reviewer")

    def test_revoke_exactly_one_grant(self):
        second = self.gate.approve(self.p, "reviewer")
        self.assertTrue(self.gate.revoke(self.p, self.token, "supervisor")["revoked"])
        self.assertFalse(self.gate.revoke(self.p, self.token, "supervisor")["revoked"])
        self.assertFalse(self.gate.authorize(self.p, self.token)["authorized"])
        self.assertTrue(self.gate.authorize(self.p, second)["authorized"])
        self.assertNotIn("supervisor", str(self.store.read()))

    def test_wrong_context_cannot_consume_token(self):
        edited = {**self.p, "payload": "changed"}
        self.assertFalse(self.gate.revoke(edited, self.token, "ops")["revoked"])
        with self.assertRaises(ValueError):
            self.gate.revoke(self.p, self.token, "")
        self.assertTrue(self.gate.authorize(self.p, self.token)["authorized"])

    def test_cancel_and_redeem_have_exactly_one_winner(self):
        barrier = Barrier(2, timeout=5)
        def race(cancel):
            barrier.wait()
            if cancel:
                return self.gate.revoke(self.p, self.token, "ops")["revoked"]
            return self.gate.authorize(self.p, self.token)["authorized"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(1, sum(pool.map(race, [True, False])))
        self.assertTrue(self.store.verify())
