from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

from latch.gateway import Gateway
from latch.store import IntegrityError, Store


def example():
    return {
        "agent": "digest-bot", "session": "run-42",
        "tool": "email.send", "destination": "desk@acme.test",
        "purpose": "Triage the supplier inquiry.",
        "payload": "Case 381: shipment delay until Tuesday.",
        "nodes": [
            {"id": "input", "kind": "source", "label": "Vendor inquiry",
             "parents": [], "trust": "untrusted", "sensitivity": "public"},
            {"id": "draft", "kind": "transform", "label": "Compose reply",
             "parents": ["input"]},
        ],
        "root": "draft",
    }


class GatewayTests(unittest.TestCase):
    key = b"g" * 32
    reviewer = "ops-reviewer-27"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = str(Path(directory.name) / "audit.db")
        self.store = Store(self.path, self.key)
        self.gateway = Gateway(self.store, self.key)
        self.action = example()
        self.public = {**self.action, "tool": "notes.save", "destination": "workspace"}
        self.blocked = {**self.action, "destination": "not-an-address"}

    def test_private_identifiers_are_stable_and_field_separated(self):
        gate = Gateway(self.store, self.key, private_ids=True)
        p = {**self.action, "agent": "someone", "session": "someone"}
        gate.authorize(p)
        gate.authorize(p)
        a, b = [x["event"] for x in self.store.read()]
        self.assertNotIn("someone", repr(a))
        self.assertNotEqual(a["agent"], a["session"])
        self.assertEqual(a["agent"], b["agent"])
        self.assertEqual(a["fingerprint"], self.gateway.check(p)["fingerprint"])
        with self.assertRaises(ValueError):
            Gateway(self.store, self.key, private_ids="false")

    def test_preview_is_read_only_and_agnostic_to_object_key_order(self):
        action = self.action
        original = deepcopy(action)
        result = self.gateway.check(action)
        self.assertEqual("review", result["verdict"])
        self.assertRegex(result["fingerprint"], r"^[0-9a-f]{64}$")
        reordered = dict(reversed(list(action.items())))
        self.assertEqual(result, self.gateway.check(reordered))
        self.assertEqual(original, action)
        self.assertEqual([], self.store.read())

    def test_preview_and_authorization_are_distinct(self):
        for proposal, expected in ((self.public, "allow"), (self.blocked, "block"),
                                    (self.action, "review")):
            with self.subTest(expected=expected):
                result = self.gateway.authorize(proposal)
                self.assertEqual(expected, result["outcome"])
                self.assertIs(result["authorized"], expected == "allow")
                row = self.store.read()[-1]
                self.assertEqual(row["seq"], result["seq"])
                self.assertEqual(row["event"]["fingerprint"], result["fingerprint"])
                self.assertEqual(expected, row["event"]["outcome"])

    def test_no_approval_for_non_review_or_bad_metadata(self):
        for proposal in [self.public, self.blocked, {}, None]:
            with self.assertRaises(ValueError):
                self.gateway.approve(proposal, self.reviewer)
        for reviewer in ("", "\n", "  ", "x" * 129, None, 37):
            with self.assertRaises(ValueError):
                self.gateway.approve(self.action, reviewer)
        for ttl in (0, -1, 301, 2.5, True, None):
            with self.assertRaises(ValueError):
                self.gateway.approve(self.action, self.reviewer, ttl=ttl)
        for secret in (b"x" * 31, "x" * 32, None):
            with self.assertRaises(ValueError):
                Gateway(self.store, secret)
        with self.assertRaises(ValueError):
            self.gateway.authorize({})
        self.assertEqual([], self.store.read())

    def test_spent_approval_remains_spent_across_restarts(self):
        token = self.gateway.approve(self.action, self.reviewer)
        result = self.gateway.authorize(self.action, token)
        self.assertTrue(result["authorized"])
        self.assertEqual("review", result["verdict"])
        self.assertEqual("allow", result["outcome"])
        other = Gateway(Store(self.path, self.key), self.key)
        replay = other.authorize(self.action, token)
        self.assertFalse(replay["authorized"])
        self.assertEqual("block", replay["outcome"])
        self.assertEqual(["approved", "allow", "block"],
                         [row["event"]["outcome"] for row in self.store.read()])

    def test_token_covers_entire_proposal_including_metadata(self):
        token = self.gateway.approve(self.action, self.reviewer)
        edits = [
            {"agent": "other"}, {"session": "run-99"}, {"payload": "Updated request."},
            {"purpose": "New purpose."}, {"destination": "office@acme.test"},
            {"tool": "chat.post", "destination": "#team"},
            {"nodes": list(reversed(self.action["nodes"]))},
            {"nodes": [{**self.action["nodes"][0], "label": "Changed input"},
                       self.action["nodes"][1]]},
        ]
        for edit in edits:
            with self.subTest(edit=edit):
                result = self.gateway.authorize({**self.action, **edit}, token)
                self.assertEqual("review", result["verdict"])
                self.assertEqual("block", result["outcome"])
                self.assertFalse(result["authorized"])
        # A changed proposal cannot reuse the token even if its new policy
        # result would allow a separate, tokenless request.
        for other in (self.public, self.blocked):
            self.assertFalse(self.gateway.authorize(other, token)["authorized"])
        self.assertTrue(self.gateway.authorize(self.action, token)["authorized"])

    def test_approval_cannot_cross_a_policy_or_key_change(self):
        token = self.gateway.approve(self.action, self.reviewer)
        with patch("latch.policy.POLICY_VERSION", "new-policy"):
            self.assertFalse(self.gateway.authorize(self.action, token)["authorized"])
        rotated = Gateway(self.store, b"k" * 32)
        self.assertFalse(rotated.authorize(self.action, token)["authorized"])

    def test_lifetime_boundaries_and_clock_rollback(self):
        start = 1_800_000_000_000_000_000
        with patch("latch.gateway.time.time_ns", return_value=start) as clock:
            token = self.gateway.approve(self.action, self.reviewer, ttl=1)
            clock.return_value = start - 1
            self.assertFalse(self.gateway.authorize(self.action, token)["authorized"])
            clock.return_value = start + 1_000_000_000
            self.assertFalse(self.gateway.authorize(self.action, token)["authorized"])
            clock.return_value = start + 999_999_999
            self.assertTrue(self.gateway.authorize(self.action, token)["authorized"])

    def test_expiry_while_waiting_for_journal_fails_closed(self):
        start = 1_800_000_000_000_000_000
        with patch("latch.gateway.time.time_ns", return_value=start) as clock:
            token = self.gateway.approve(self.action, self.reviewer, ttl=1)
            clock.side_effect = [start, start + 1_000_000_000]
            result = self.gateway.authorize(self.action, token)
            self.assertFalse(result["authorized"])
            self.assertEqual(["approved", "block"], [r["event"]["outcome"] for r in self.store.read()])

    def test_deadline_that_passes_during_commit_suppresses_dispatch(self):
        start = 1_800_000_000_000_000_000
        with patch("latch.gateway.time.time_ns", return_value=start) as clock:
            token = self.gateway.approve(self.action, self.reviewer, ttl=1)
            clock.side_effect = [start, start, start + 1_000_000_000]
            result = self.gateway.authorize(self.action, token)
            self.assertFalse(result["authorized"])
            self.assertEqual(result["seq"], 3)
            self.assertEqual(["approved", "allow", "block"],
                             [r["event"]["outcome"] for r in self.store.read()])

    def test_malformed_approvals_are_audited_without_an_error_oracle(self):
        token = self.gateway.approve(self.action, self.reviewer)
        invalid = [token[:-1] + ("0" if token[-1] != "0" else "1"),
                   "", token + "\n", token.upper(), "💬", token[:10], False,
                   b"bytes", ["a"], {"token": token}, "x" * 100_000]
        messages = set()
        for bad in invalid:
            result = self.gateway.authorize(self.action, bad)
            self.assertEqual("block", result["outcome"])
            self.assertFalse(result["authorized"])
            messages.add(result["message"])
        self.assertEqual(1, len(messages))
        self.assertEqual(len(invalid) + 1, len(self.store.read()))

    def test_no_payload_labels_destination_or_approval_secrets_in_journal(self):
        action = {**self.action, "agent": "Account summary", "session": "Private inbox"}
        token = self.gateway.approve(action, self.reviewer)
        self.gateway.authorize(action, token)
        self.gateway.authorize({**action, "tool": "unknown free-form tool"})
        rows = self.store.read()
        event = rows[0]["event"]
        self.assertEqual({"time", "agent", "session", "tool", "fingerprint", "rule",
                          "verdict", "outcome", "message"}, set(event))
        self.assertIsNotNone(datetime.fromisoformat(event["time"]).tzinfo)
        self.assertEqual("unknown", rows[-1]["event"]["tool"])
        self.assertEqual(event["agent"], rows[1]["event"]["agent"])
        log = json.dumps(rows)
        for secret in (action["agent"], action["session"], action["purpose"],
                       action["payload"], action["destination"], "unknown free-form tool",
                       action["nodes"][0]["label"], action["nodes"][1]["label"],
                       self.reviewer, token, token.split(".")[3]):
            self.assertNotIn(secret, log)

    def test_concurrent_redeemers_only_one_wins(self):
        token = self.gateway.approve(self.action, self.reviewer)
        workers = [Gateway(Store(self.path, self.key), self.key) for _ in range(6)]
        start = Barrier(len(workers), timeout=10)

        def redeem(worker):
            start.wait()
            return worker.authorize(self.action, token)["authorized"]

        with ThreadPoolExecutor(max_workers=len(workers)) as pool:
            self.assertEqual(1, sum(pool.map(redeem, workers)))
        outcomes = [row["event"]["outcome"] for row in self.store.read()]
        self.assertEqual(1, outcomes.count("allow"))
        self.assertEqual(len(workers) - 1, outcomes.count("block"))

    def test_no_decision_or_token_escapes_a_failed_write(self):
        token = self.gateway.approve(self.action, self.reviewer)
        for error in (IntegrityError, OSError):
            with patch.object(self.store, "append", side_effect=error):
                with self.assertRaises(error):
                    self.gateway.authorize(self.action, token)
                with self.assertRaises(error):
                    self.gateway.authorize(self.public)
                with self.assertRaises(error):
                    self.gateway.approve(self.action, self.reviewer)


if __name__ == "__main__":
    unittest.main()
