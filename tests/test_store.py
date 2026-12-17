"""Storage, replay and integrity invariants, plus opt-in Neon integration."""

import os
import secrets
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import MagicMock, patch

from latch.store import IntegrityError, ReplayError, Store, _postgres


class JournalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "journal.sqlite"
        self.key = secrets.token_bytes(32)
        self.store = Store(self.path, self.key)

    def sql(self, command, args=()):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(command, args).fetchall()

    def test_persistent_authenticated_snapshot(self):
        self.assertTrue(self.store.verify())
        self.assertEqual(self.store.read(), [])
        event = {"tool": "x'); DROP TABLE latch_audit_v1; --", "meta": ["Ü", None]}
        one = self.store.append(event)
        event["meta"].clear()
        self.assertEqual(one["event"]["meta"], ["Ü", None])
        self.assertEqual(one["previous"], "0" * 64)
        self.assertEqual(one["seq"], 1)
        two = Store(self.path, self.key).append({"action": "test"})
        self.assertEqual(two["previous"], one["digest"])
        self.assertEqual(two["seq"], 2)
        self.assertEqual(self.store.read(), [one, two])
        self.assertTrue(self.store.verify())
        wrong = Store(self.path, secrets.token_bytes(32))
        self.assertFalse(wrong.verify())
        with self.assertRaises(IntegrityError):
            wrong.append({"action": "x"})

    def test_invalid_input_cannot_spend_nonce(self):
        for event in ([1], {"a": float("nan")}, {1: "key"}, {"a": ("tuple",)}):
            with self.assertRaises(ValueError):
                self.store.append(event, nonce="abc")
        for nonce in ("", 7, False):
            with self.assertRaises(ValueError):
                self.store.append({}, nonce=nonce)
        self.store.append({}, nonce="abc")
        self.assertEqual(len(self.store.read()), 1)

    def test_bad_configuration(self):
        with self.assertRaises(ValueError):
            Store(self.path, b"weak")
        for location in ("", ":memory:", "https://example.test/"):
            with self.assertRaises(ValueError):
                Store(location, self.key)

    def test_replay_does_not_append_across_restarts(self):
        nonce = secrets.token_hex(16)
        one = self.store.append({"action": "approved"}, nonce=nonce)
        with self.assertRaises(ReplayError):
            Store(self.path, self.key).append({"action": "different"}, nonce=nonce)
        self.assertEqual(self.store.read(), [one])
        self.assertNotIn(nonce, repr(self.sql("SELECT * FROM latch_audit_v1")))

    def test_failed_insert_rolls_back_nonce_redemption(self):
        self.sql("""
            CREATE TRIGGER abort_write BEFORE INSERT ON latch_audit_v1
            BEGIN SELECT RAISE(ABORT, 'simulated failure'); END
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.append({}, nonce="same")
        self.sql("DROP TRIGGER abort_write")
        self.assertEqual(self.store.append({}, nonce="same")["seq"], 1)

    def test_silently_ignored_insert_does_not_grant_authorization(self):
        self.sql("""
            CREATE TRIGGER skip_write BEFORE INSERT ON latch_audit_v1
            BEGIN SELECT RAISE(IGNORE); END
        """)
        with self.assertRaises(IntegrityError):
            self.store.append({}, nonce="must-commit")
        self.assertEqual(self.store.read(), [])

    def test_authenticated_columns_and_missing_middle(self):
        for i in range(3):
            self.store.append({"n": i}, nonce=str(i))
        original = self.sql("SELECT * FROM latch_audit_v1 WHERE seq = 2")[0]
        for change in [
            "SET body = '{}'", "SET digest = 'ø'", "SET previous = 'abc'",
            "SET nonce_digest = NULL", "SET seq = 4", "SET body = X'FF'",
            "SET body = CAST(X'FF' AS TEXT)", "DELETE",
        ]:
            with self.subTest(change=change):
                statement = "DELETE FROM latch_audit_v1" if change == "DELETE" else (
                    "UPDATE latch_audit_v1 " + change
                )
                self.sql(statement + " WHERE seq = 2")
                self.assertFalse(self.store.verify())
                with self.assertRaises(IntegrityError):
                    self.store.read()
                with self.assertRaises(IntegrityError):
                    self.store.append({}, nonce="1")
                self.sql("DELETE FROM latch_audit_v1 WHERE seq IN (2, 4)")
                self.sql("INSERT INTO latch_audit_v1 VALUES (?, ?, ?, ?, ?)", original)
                self.assertTrue(self.store.verify())

    def test_known_limit_valid_prefix_is_indistinguishable_from_original(self):
        first = self.store.append({"n": 1})
        self.store.append({"n": 2})
        self.sql("DELETE FROM latch_audit_v1 WHERE seq = 2")
        self.assertTrue(self.store.verify())
        self.assertEqual(self.store.read(), [first])

    def test_concurrent_first_open_and_writers(self):
        path = self.path.with_name("new.sqlite")
        ready = Barrier(8, timeout=15)

        def worker(i):
            ready.wait()
            return Store(path, self.key).append({"n": i})

        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(worker, range(8)))
        journal = Store(path, self.key)
        self.assertEqual(sorted(rows, key=lambda row: row["seq"]), journal.read())
        self.assertEqual([row["seq"] for row in journal.read()], list(range(1, 9)))

    def test_concurrent_redemption_only_one_winner(self):
        _check_race(self, self.path, self.key, 8)


def _check_race(case, location, key, count):
    stores = [Store(location, key) for _ in range(count)]
    nonce = secrets.token_hex(16)
    ready = Barrier(count, timeout=20)

    def redeem(i):
        ready.wait()
        try:
            return stores[i].append({"n": i}, nonce=nonce)
        except ReplayError:
            return None

    with ThreadPoolExecutor(max_workers=count) as pool:
        winners = [row for row in pool.map(redeem, range(count)) if row is not None]
    case.assertEqual(len(winners), 1)
    case.assertEqual(stores[0].read(), winners)
    case.assertTrue(stores[0].verify())


class PostgresConfigurationTests(unittest.TestCase):
    def test_transport_is_forced_even_for_weaker_url(self):
        driver = MagicMock()
        driver.pq.version.return_value = 160000
        driver.conninfo.conninfo_to_dict.return_value = {"host": "test.neon.tech"}
        with patch.dict(sys.modules, {"psycopg": driver}), patch.dict(
            os.environ, {"PGSSLROOTCERT": ""}
        ):
            _postgres("postgres://test.neon.tech/example?sslmode=disable")
        options = driver.connect.call_args.kwargs
        self.assertEqual(options["sslmode"], "verify-full")
        self.assertEqual(options["sslrootcert"], "system")
        self.assertEqual(options["channel_binding"], "require")
        self.assertEqual(options["gssencmode"], "disable")

    def test_old_client_and_socket_are_rejected(self):
        driver = MagicMock()
        with patch.dict(sys.modules, {"psycopg": driver}):
            driver.pq.version.return_value = 150000
            with self.assertRaises(RuntimeError):
                _postgres("postgres://test.neon.tech/example")
            driver.pq.version.return_value = 160000
            driver.conninfo.conninfo_to_dict.return_value = {"host": "/tmp"}
            with self.assertRaises(ValueError):
                _postgres("postgres:///example?host=/tmp")
            driver.connect.assert_not_called()


@unittest.skipUnless(os.getenv("LATCH_TEST_DATABASE_URL"), "No disposable PostgreSQL URL")
class NeonIntegrationTests(unittest.TestCase):
    def test_disposable_database(self):
        """Writes synthetic records to an empty disposable test database only."""
        url = os.environ["LATCH_TEST_DATABASE_URL"]
        if not url.startswith(("postgres://", "postgresql://")):
            self.fail("LATCH_TEST_DATABASE_URL must be a PostgreSQL URL")
        key = secrets.token_bytes(32)
        store = Store(url, key)
        if not store.verify() or store.read():
            self.fail("Provide an empty disposable database for this integration test")
        _check_race(self, url, key, 3)
        store.append({"action": "second"})
        self.assertEqual(len(Store(url, key).read()), 2)
        self.assertFalse(Store(url, secrets.token_bytes(32)).verify())
