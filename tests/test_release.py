"""Exercise the public commands as fresh processes with no live configuration."""

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def cli(self, *args, expected=0):
        env = {k: v for k, v in os.environ.items() if not k.startswith("LATCH_")}
        proc = subprocess.run([sys.executable, "-B", "-m", "latch", *args],
                              cwd=ROOT, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(expected, proc.returncode, proc.stderr)
        return json.loads(proc.stdout)

    def test_distributed_suite_matches_every_rule(self):
        report = self.cli("suite", "examples/suite.json", "--require-all")
        self.assertEqual(report["missing"], [])
        self.assertEqual(report["failed"], 0)

    def test_rules_list_follows_policy_priority(self):
        from latch.policy import POLICY_VERSION, RULES
        self.assertEqual(self.cli("rules"), {"policy_version": POLICY_VERSION, "rules": RULES})

    def test_explanation_and_export_replay_end_to_end(self):
        example = ROOT / "examples" / "block.json"
        result = self.cli("check", str(example), "--explain", expected=4)
        paths = {item["id"]: item for item in result["paths"]}
        self.assertTrue(paths["web"]["untrusted"])
        self.assertEqual(paths["web"]["path"], ["web", "summary", "draft"])
        self.assertTrue(paths["plan"]["sets_sensitivity"])
        record = {"time": "2026-01-01T00:00:00Z", "proposal": json.loads(example.read_text()),
                  "rule": result["rule"], "verdict": result["verdict"]}
        with TemporaryDirectory() as folder:
            f = Path(folder) / "export.json"
            f.write_text(json.dumps([record]))
            self.assertEqual(self.cli("replay", f)["changes"], [])
            record["verdict"] = "allow"
            f.write_text(json.dumps([record]))
            drift = self.cli("replay", f, expected=7)
            self.assertEqual(drift["changes"][0]["current"], ["FLOW-01", "block"])

    def test_reference_host_limits_delegation_and_aliases_both_ids(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from reference_run import delegation
        from unittest.mock import patch
        from latch.store import Store

        key = b"r" * 32
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), \
                patch("reference_run.secrets.token_bytes", return_value=key):
            delegation(folder)
            store = Store(Path(folder) / "family.sqlite3", key, initialize=False)
            row, = store.read()
            self.assertEqual(row["event"]["outcome"], "allow")
            for field in ("agent", "session"):
                self.assertRegex(row["event"][field], "^id-[a-f0-9]{24}$")
