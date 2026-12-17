import tempfile
from pathlib import Path
import unittest
from dataclasses import replace
from unittest.mock import patch

from latch.broker import Run, Source
from latch.gateway import Gateway
from latch.store import Store


class BrokerTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.db = Store(Path(d.name) / "sample.db", b"k"*32)
        self.gateway = Gateway(self.db, b"k"*32)
        self.run1 = Run(self.gateway, agent="Scout", session="one", purpose="Prepare report")
        self.plan = Source("plan.v1", "Launch", "trusted", "internal", "Plan text")
        self.vendor = Source("web.v1", "Vendor", "untrusted", "public", "Vendor text")
        self.msg = {"tool":"chat.post", "destination":"#partners", "payload":"Report"}

    def test_host_controls_context(self):
        with self.assertRaises(ValueError):
            self.run1.submit(self.msg)
        self.assertEqual(self.run1.observe(self.plan), "Plan text")
        for name in ("nodes", "trust", "sensitivity", "agent", "purpose", "root", "session"):
            with self.assertRaises(ValueError):
                self.run1.submit({**self.msg, name:"public"})
        self.assertEqual(self.db.read(), [])

    def test_influence_cannot_be_erased(self):
        self.run1.observe(self.plan)
        self.assertEqual(self.run1.submit(self.msg)["outcome"], "review")
        self.run1.observe(self.vendor)
        self.run1.observe(self.plan)
        proposal = self.run1.review_copy(self.msg)
        proposal["nodes"][1]["trust"] = "trusted"
        proposal["nodes"].clear()
        self.assertEqual(self.run1.submit(self.msg)["rule"], "FLOW-01")
        self.assertFalse(self.run1.outbox)

    def test_new_source_invalidates_token_even_if_policy_is_unchanged(self):
        self.run1.observe(self.vendor)
        team = {**self.msg, "destination":"#team"}
        token = self.gateway.approve(self.run1.review_copy(team), "operator")
        self.run1.observe(self.plan)
        d = self.run1.submit(team, token)
        self.assertEqual((d["verdict"], d["outcome"]), ("review", "block"))
        self.assertFalse(self.run1.outbox)

    def test_frozen_delivery(self):
        self.run1.observe(self.vendor)
        token = self.gateway.approve(self.run1.review_copy(self.msg), "operator")
        accepted = self.run1.submit(self.msg, token)
        self.assertTrue(accepted["authorized"])
        self.assertFalse(self.run1.submit(self.msg, token)["authorized"])
        self.msg["payload"] = "Modified"
        self.assertEqual(len(self.run1.outbox), 1)
        self.assertEqual(self.run1.outbox[0].payload, "Report")
        self.assertEqual(self.run1.outbox[0].audit_seq, accepted["seq"])

    def test_catalog_validation(self):
        self.run1.observe(self.plan)
        for s in [replace(self.plan, text="Other"), replace(self.plan, trust="untrusted"),
                  replace(self.vendor, version_id="context"), replace(self.vendor, trust="unknown")]:
            with self.assertRaises(ValueError):
                self.run1.observe(s)

    def test_storage_outage_stops_mock_delivery(self):
        self.run1.observe(self.plan)
        with patch.object(self.db, "append", side_effect=OSError):
            with self.assertRaises(OSError):
                self.run1.submit({**self.msg, "destination":"#team"})
        self.assertFalse(self.run1.outbox)

    def test_handoff_preserves_influence_but_isolates_subsequent_reads(self):
        self.run1.observe(self.plan)
        self.run1.submit({**self.msg, "destination": "#team"})
        child = self.run1.handoff(agent="Digest", session="two", purpose="Summarize")
        self.assertFalse(child.outbox)
        child.observe(self.vendor)
        grandchild = child.handoff(agent="Relay", session="three", purpose="Publish")
        with self.assertRaises(ValueError):
            grandchild.handoff(agent="Scout", session="one", purpose="Publish")
        self.assertEqual(grandchild.submit(self.msg)["rule"], "FLOW-01")
        self.assertEqual(self.run1.submit(self.msg)["outcome"], "review")

    def test_handoff_cannot_inherit_a_parent_approval(self):
        self.run1.observe(self.plan)
        grant = self.gateway.approve(self.run1.review_copy(self.msg), "operator")
        child = self.run1.handoff(agent="Scout", session="two", purpose="Prepare report")
        self.assertFalse(child.submit(self.msg, grant)["authorized"])
        self.assertTrue(self.run1.submit(self.msg, grant)["authorized"])

    def test_handoff_rejects_missing_context_and_reused_sessions(self):
        with self.assertRaises(ValueError):
            self.run1.handoff(agent="Draft", session="two", purpose="Draft")
        self.run1.observe(self.plan)
        with self.assertRaises(ValueError):
            self.run1.handoff(agent="Draft", session="one", purpose="Draft")

    def test_delegated_route_permissions_can_only_shrink(self):
        team = frozenset({("chat.post", "#team")})
        scoped = Run(self.gateway, agent="Scout", session="s", purpose="Report", routes=team)
        scoped.observe(self.plan)
        inherited = scoped.handoff(agent="Relay", session="child", purpose="Report")
        with self.assertRaises(PermissionError):
            inherited.submit(self.msg)
        self.assertTrue(inherited.submit({**self.msg, "destination": "#team"})["authorized"])
        with self.assertRaises(PermissionError):
            scoped.handoff(agent="Relay", session="admin", purpose="Report",
                           routes=team | {("chat.post", "#partners")})
        offline = inherited.handoff(agent="Draft", session="dry", purpose="Draft", routes=frozenset())
        with self.assertRaises(PermissionError):
            offline.review_copy({**self.msg, "destination": "#team"})

    def test_route_scope_is_immutable_and_cannot_relax_base_policy(self):
        with self.assertRaises(ValueError):
            Run(self.gateway, agent="A", session="B", purpose="C", routes={"chat.post"})
        scoped = Run(self.gateway, agent="A", session="B", purpose="C",
                     routes=frozenset({("chat.post", "#partners")}))
        scoped.observe(self.vendor)
        scoped.observe(self.plan)
        self.assertEqual(scoped.submit(self.msg)["outcome"], "block")
