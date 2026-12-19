from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from latch.__main__ import main
from latch.store import Store


def proposal():
    return {
        "agent": "fixture-bot", "session": "trial-1", "tool": "chat.post",
        "destination": "#team", "purpose": "Share a delivery update.",
        "payload": "First line\n\x1b[2JSecond line \u202e.",
        "nodes": [{"id": "email", "label": "Supplier email", "kind": "source",
                   "parents": [], "trust": "untrusted", "sensitivity": "public"}],
        "root": "email",
    }


class CliTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.file = root / "action.json"
        self.db = root / "journal.sqlite3"
        self.saved = root / "checkpoint.json"
        self.action = proposal()
        self.file.write_text(json.dumps(self.action), encoding="utf-8")
        env = patch.dict(os.environ, {"LATCH_KEY_HEX": "1a" * 32, "LATCH_DB": str(self.db)})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("LATCH_DATABASE_URL", None)
        os.environ.pop("LATCH_CHECKPOINT", None)
        os.environ.pop("LATCH_PRIVATE_IDS", None)

    def cli(self, *args, data=b"", terminal=False, confirm=None):
        stdin = io.TextIOWrapper(io.BytesIO(data), encoding="utf-8")
        stdout, stderr = io.StringIO(), io.StringIO()
        stdin.isatty = lambda: terminal
        stderr.isatty = lambda: terminal
        if confirm is not None:
            stdin.readline = confirm
        with stdin, patch("sys.stdin", stdin), redirect_stdout(stdout), redirect_stderr(stderr):
            code = main([str(arg) for arg in args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_demo_is_reproducible_and_skips_persistent_configuration(self):
        del os.environ["LATCH_KEY_HEX"]
        output = self.cli("demo")
        self.assertEqual(output, self.cli("demo"))
        self.assertEqual(0, output[0])
        self.assertIn("Verified all 6", output[1])
        self.assertIn("06  BLOCK", output[1])
        self.assertFalse(self.db.exists())

    def test_check_has_no_side_effects_and_distinguishes_three_verdicts(self):
        del os.environ["LATCH_KEY_HEX"]
        for destination, expected, status in [
                ("#team", "review", 3), ("#other", "block", 4), ("workspace", "allow", 0)]:
            action = {**self.action, "destination": destination}
            if destination == "workspace":
                action["tool"] = "notes.save"
            self.file.write_text(json.dumps(action))
            code, out, _ = self.cli("check", self.file)
            self.assertEqual(status, code)
            self.assertEqual(expected, json.loads(out)["verdict"])
        self.assertFalse(self.db.exists())

    def test_rejects_ambiguous_or_oversized_input_before_storage(self):
        text = json.dumps(self.action)
        bad = [
            text.replace('"agent":', '"\\u0061gent": "alt", "agent":').encode(),
            text.replace('"parents":', '"parents": [], "parents":').encode(),
            b'{"x": NaN}', b'{"x": 1e500}', b'{"x":Infinity}', b'[]',
            b"[" * 1500 + b"]" * 1500, b"\xff", b"{}" + b" " * (256 * 1024),
        ]
        for data in bad:
            with self.subTest(size=len(data)):
                self.file.write_bytes(data)
                code, out, err = self.cli("authorize", self.file)
                self.assertEqual((2, ""), (code, out))
                self.assertNotIn("First line", err)
        self.assertFalse(self.db.exists())

    def test_persistent_commands_require_an_exact_key_and_unambiguous_backend(self):
        for secret in ["", "x" * 64, "1" * 63, "2" * 64 + "\n", "3" * 65]:
            os.environ["LATCH_KEY_HEX"] = secret
            self.assertEqual(2, self.cli("authorize", self.file)[0])
        os.environ["LATCH_KEY_HEX"] = "ab" * 32
        os.environ["LATCH_DATABASE_URL"] = "postgresql://x"
        self.assertEqual(2, self.cli("verify")[0])
        del os.environ["LATCH_DB"]
        os.environ["LATCH_DATABASE_URL"] = str(self.db)
        self.assertEqual(2, self.cli("verify")[0])
        self.assertFalse(self.db.exists())

    def test_revocation_uses_redirected_token_and_never_returns_it(self):
        status, token, _ = self.cli("approve", self.file, "--reviewer", "ops",
                                    terminal=True, data=b"APPROVE\n")
        self.assertEqual(0, status)
        args = ("revoke", self.file, "--operator", "duty-manager")
        self.assertEqual(2, self.cli(*args, terminal=True)[0])
        code, out, err = self.cli(*args, data=token.encode())
        self.assertEqual(0, code)
        self.assertTrue(json.loads(out)["revoked"])
        self.assertNotIn(token.strip(), out + err)
        self.assertEqual(4, self.cli(*args, data=token.encode())[0])
        self.assertEqual(4, self.cli("authorize", self.file, "--token-stdin",
                                     data=token.encode())[0])

    def test_pinned_cli_rejects_rolled_back_history(self):
        self.assertEqual(3, self.cli("authorize", self.file)[0])
        self.saved.write_text(self.cli("checkpoint")[1])
        os.environ["LATCH_CHECKPOINT"] = str(self.saved)
        self.assertEqual(0, self.cli("verify")[0])
        with sqlite3.connect(self.db) as db:
            db.execute("DELETE FROM latch_audit_v1")
        db.close()
        for cmd in ("authorize", "audit", "checkpoint", "verify"):
            args = [self.file] if cmd == "authorize" else []
            self.assertEqual(5, self.cli(cmd, *args)[0])
        self.assertEqual(3, self.cli("check", self.file)[0])

    def test_inspection_cannot_create_or_bootstrap_a_journal(self):
        for cmd in ("verify", "report", "checkpoint", "audit"):
            self.assertEqual(self.cli(cmd)[:2], (6, ""))
            self.assertFalse(self.db.exists())
        self.db.touch()
        self.assertEqual(self.cli("verify")[:2], (6, ""))
        self.assertEqual(self.db.stat().st_size, 0)

    def test_audit_cursor_is_exclusive(self):
        self.assertEqual(self.cli("audit", "--limit", "0")[0], 2)
        self.assertEqual(self.cli("audit", "--after", "-1")[0], 2)
        for _ in range(3):
            self.cli("authorize", self.file)
        page = json.loads(self.cli("audit", "--after", "1", "--limit", "1")[1])
        self.assertEqual([r["seq"] for r in page], [2])

    def test_check_reads_stdin_without_opening_storage_or_consuming_grants(self):
        raw = self.file.read_bytes()
        self.assertEqual(self.cli("check", "-", data=raw), self.cli("check", self.file))
        self.assertEqual(self.cli("check", "-", data=raw, terminal=True)[0], 2)
        self.assertEqual(self.cli("authorize", "-", "--token-stdin", data=raw)[0], 2)
        self.assertFalse(self.db.exists())

    def test_private_id_mode_covers_all_cli_writes(self):
        os.environ["LATCH_PRIVATE_IDS"] = "yes"
        self.assertEqual(self.cli("authorize", self.file)[0], 2)
        self.assertFalse(self.db.exists())
        os.environ["LATCH_PRIVATE_IDS"] = "1"
        _, token, _ = self.cli("approve", self.file, "--reviewer", "operator",
                               terminal=True, data=b"APPROVE\n")
        self.cli("revoke", self.file, "--operator", "operator", data=token.encode())
        self.cli("authorize", self.file)
        audit = self.cli("audit")[1]
        self.assertEqual(len(json.loads(audit)), 3)
        self.assertNotIn("fixture-bot", audit)
        self.assertNotIn("trial-1", audit)

    def test_review_shows_exact_grant_lifetime(self):
        args = ("approve", self.file, "--reviewer", "manager", "--ttl")
        for ttl in ("0", "301"):
            self.assertEqual(self.cli(*args, ttl, terminal=True)[0], 2)
        self.assertFalse(self.db.exists())
        code, token, err = self.cli(*args, "30", terminal=True, data=b"APPROVE\n")
        self.assertEqual(code, 0)
        self.assertIn("30 seconds", err)
        start, end = map(int, token.split(".")[1:3])
        self.assertEqual(end - start, 30_000_000_000)

    def test_aggregate_report_excludes_identifiers(self):
        self.cli("authorize", self.file)
        code, out, _ = self.cli("report")
        self.assertEqual(0, code)
        self.assertEqual(json.loads(out)["by_outcome"], {"review": 1})
        self.assertNotIn("fixture-bot", out)
        self.assertNotIn("trial-1", out)

    def test_operator_confirmation_cannot_be_piped_or_implied(self):
        for terminal, response, status in [(False, b"APPROVE\n", 2), (True, b"yes\n", 4),
                                           (True, b"", 4), (True, b"APPROVE!\n", 4)]:
            code, out, _ = self.cli("approve", self.file, "--reviewer", "ops",
                                    data=response, terminal=terminal)
            self.assertEqual((status, ""), (code, out))
        self.assertEqual([], json.loads(self.cli("audit")[1]))
        self.file.write_text(json.dumps({**self.action, "destination": "#unknown"}))
        code, out, _ = self.cli("approve", self.file, "--reviewer", "ops",
                                data=b"APPROVE\n", terminal=True)
        self.assertEqual((4, ""), (code, out))

    def test_review_escapes_content_and_retains_the_original_snapshot(self):
        def change_file(_):
            self.file.write_text(json.dumps({**self.action, "payload": "Substituted text."}))
            return "APPROVE\n"

        code, token, screen = self.cli("approve", self.file, "--reviewer", "ops",
                                       terminal=True, confirm=change_file)
        self.assertEqual(0, code)
        self.assertIn(json.dumps(self.action, indent=2, ensure_ascii=True), screen)
        self.assertNotIn("\x1b", screen)
        self.assertNotIn("\u202e", screen)
        self.assertNotIn(token.strip(), screen)
        self.assertRegex(token, r"^v1\.[a-f0-9.]+\n$")
        args = ("authorize", self.file, "--token-stdin")
        self.assertEqual(4, self.cli(*args, data=token.encode())[0])
        self.file.write_text(json.dumps(self.action))
        code, out, _ = self.cli(*args, data=token.encode())
        self.assertEqual(0, code)
        self.assertTrue(json.loads(out)["authorized"])
        self.assertEqual(4, self.cli(*args, data=token.encode())[0])
        journal = self.cli("audit")[1]
        self.assertNotIn(token.strip(), journal)
        self.assertNotIn("Substituted", journal)
        self.assertEqual(["approved", "block", "allow", "block"],
                         [row["event"]["outcome"] for row in json.loads(journal)])

    def test_invalid_token_input_is_never_treated_as_absent(self):
        self.file.write_text(json.dumps({**self.action, "tool": "notes.save",
                                         "destination": "workspace"}))
        self.assertEqual(0, self.cli("authorize", self.file)[0])
        for data in (b"", b"\n", b"\xff", b"x" * 300, b"two\nlines\n"):
            status, out, _ = self.cli("authorize", self.file, "--token-stdin", data=data)
            self.assertEqual(4, status)
            self.assertFalse(json.loads(out)["authorized"])

    def test_checkpoint_detects_shorter_or_divergent_valid_histories(self):
        self.assertEqual(3, self.cli("authorize", self.file)[0])
        checkpoint = json.loads(self.cli("checkpoint")[1])
        self.assertEqual(1, checkpoint["seq"])
        self.saved.write_text(json.dumps(checkpoint))
        self.assertEqual(3, self.cli("authorize", self.file)[0])
        args = ("verify", "--checkpoint", self.saved)
        code, output, _ = self.cli(*args)
        self.assertEqual(0, code)
        self.assertEqual(2, json.loads(output)["seq"])
        db = sqlite3.connect(self.db)
        with db:
            db.execute("DELETE FROM latch_audit_v1")
        db.close()
        self.assertEqual(0, self.cli("verify")[0])
        self.assertEqual(5, self.cli(*args)[0])
        self.file.write_text(json.dumps({**self.action, "destination": "#gone"}))
        self.assertEqual(4, self.cli("authorize", self.file)[0])
        self.assertEqual(0, self.cli("verify")[0])
        self.assertEqual(5, self.cli(*args)[0])

    def test_invalid_checkpoint_cannot_select_negative_or_boolean_indices(self):
        for seq in (-1, True, 2**63, "1"):
            self.saved.write_text(json.dumps({"seq": seq, "digest": "0" * 64}))
            self.assertEqual(2, self.cli("verify", "--checkpoint", self.saved)[0])
        self.assertFalse(self.db.exists())

    def test_corrupt_history_is_never_partially_printed(self):
        journal = Store(str(self.db), bytes.fromhex(os.environ["LATCH_KEY_HEX"]))
        journal.append({"test": 1})
        journal.append({"test": 2})
        db = sqlite3.connect(self.db)
        with db:
            db.execute("UPDATE latch_audit_v1 SET digest = 'changed' WHERE seq = 2")
        db.close()
        for args in [("verify",), ("audit",), ("checkpoint",), ("authorize", self.file)]:
            code, out, _ = self.cli(*args)
            self.assertEqual((5, ""), (code, out))

    def test_driver_errors_do_not_echo_secrets(self):
        del os.environ["LATCH_DB"]
        url = "postgres://example-user:example-secret@example.test/test"
        os.environ["LATCH_DATABASE_URL"] = url
        with patch("latch.__main__.Store", side_effect=RuntimeError(url)) as connect:
            code, out, err = self.cli("verify")
            connect.assert_called_once_with(url, bytes.fromhex(os.environ["LATCH_KEY_HEX"]),
                                             checkpoint=None, initialize=False)
        self.assertEqual((6, ""), (code, out))
        self.assertNotIn("example-secret", err)


if __name__ == "__main__":
    unittest.main()
