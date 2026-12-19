from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from latch.__main__ import main
from latch.policy import evaluate
from latch.replay import replay
from tests.test_gateway import example


class ReplayTests(unittest.TestCase):
    def setUp(self):
        p = example()
        d = evaluate(p)
        self.row = {"proposal": p, "time": "2026-01-01T00:00:00Z",
                    "rule": d["rule"], "verdict": d["verdict"]}

    def test_batch_drift_does_not_print_payload(self):
        rows = [self.row, {**self.row, "verdict": "allow"}]
        result = replay(rows)
        self.assertEqual(result["current"]["review"], 2)
        self.assertEqual([c["row"] for c in result["changes"]], [2])
        self.assertNotIn(self.row["proposal"]["payload"], json.dumps(result))

    def test_invalid_rows(self):
        for bad in [None, [], [self.row]*5001, [self.row, {}], [{**self.row, "rule": "garbage"}]]:
            with self.assertRaises(ValueError):
                replay(bad)

    def test_cli_status(self):
        with TemporaryDirectory() as d, redirect_stdout(StringIO()):
            f = Path(d) / "export.json"
            f.write_text(json.dumps([self.row] * 600))
            self.assertEqual(main(["replay", str(f)]), 0)
            f.write_text(json.dumps([{**self.row, "rule": "OLD-01"}]))
            self.assertEqual(main(["replay", str(f)]), 7)

    def test_replay_reports_bad_row_without_echoing_content(self):
        for timestamp in ("2026-02-30T01:01:01Z", "2026-02-01", None, "confidential"):
            with self.assertRaisesRegex(ValueError, "row 2"):
                replay([self.row, {**self.row, "time": timestamp}])
        with self.assertRaisesRegex(ValueError, "proposal at row 1"):
            replay([{**self.row, "proposal": {}}])

    def test_replay_distinguishes_relaxations_from_rule_renames(self):
        result = replay([{**self.row, "verdict": "block"},
                         {**self.row, "verdict": "allow"},
                         {**self.row, "rule": "OLD-01"}, self.row])
        self.assertEqual(result["drift"], {"tightened": 1, "relaxed": 1, "rule_only": 1})
        self.assertEqual([item["category"] for item in result["changes"]],
                         ["relaxed", "tightened", "rule_only"])

    def test_relaxation_gate(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder) / "batch.json"
            args = ["replay", str(path), "--fail-on", "relaxation"]
            for verdict, code in (("review", 0), ("allow", 0), ("block", 7)):
                path.write_text(json.dumps([{**self.row, "verdict": verdict}]))
                self.assertEqual(main(args), code)
