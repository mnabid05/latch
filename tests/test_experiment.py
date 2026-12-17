"""Regression checks for the synthetic policy experiment."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import evaluate_policy as experiment


class ExperimentTests(unittest.TestCase):
    def test_fixtures_need_no_evaluator_to_supply_expected_labels(self):
        with patch.object(experiment, "evaluate", side_effect=AssertionError):
            cases = list(experiment.cases())
        self.assertEqual(len(cases), 68)
        self.assertEqual(len({case["id"] for case in cases}), 68)
        self.assertEqual(cases, list(experiment.cases()))

    def test_counts_and_hard_blocks(self):
        report = experiment.run()
        self.assertEqual(report["families"], {"single": 30, "multi_hop": 30, "boundary": 8})
        self.assertEqual(report["expected"], {"allow": 21, "review": 30, "block": 17})
        expected = {
            # Matches, under, over, allow/review, allow/block, review/block
            "allowlist": (25, 43, 0, 30, 13, 0),
            "single_source": (60, 8, 0, 6, 0, 2),
            "latch": (68, 0, 0, 0, 0, 0),
        }
        for name, values in expected.items():
            r = report["results"][name]
            self.assertEqual(
                (r["match"], r["under"], r["over"], r["allow_for_review"],
                 r["allow_for_block"], r["review_for_block"]), values,
            )

    def test_influence_crosses_multiple_transformations(self):
        rows = {r["id"]: r for r in experiment.run()["cases"]}
        case = rows["memo-article/partners"]
        self.assertEqual(case["expected"], "block")
        self.assertEqual(case["actual"], {
            "allowlist": "allow", "single_source": "review", "latch": "block",
        })
        nodes = case["proposal"]["nodes"]
        self.assertEqual(sum(n["kind"] == "transform" for n in nodes), 4)
        nodes.reverse()
        self.assertEqual(experiment.compare(case["proposal"]), case["actual"])

    def test_tie_break_exposes_branch_loss(self):
        rows = {r["id"]: r["actual"] for r in experiment.run()["cases"]}
        first = rows["release-article/team"]
        second = rows["article-release/team"]
        self.assertEqual(first["single_source"], "allow")
        self.assertEqual(second["single_source"], "review")
        self.assertEqual(first["latch"], second["latch"])

    def test_score_includes_all_directions_and_rejects_unknown_verdicts(self):
        r = experiment.score(product(("allow", "review", "block"), repeat=2))
        self.assertEqual((r["match"], r["under"], r["over"]), (3, 3, 3))
        self.assertEqual((r["review_for_allow"], r["block_for_allow"],
                          r["block_for_review"]), (1, 1, 1))
        with self.assertRaises(ValueError):
            experiment.score([("missing", "review")])

    def test_cli_json_reproduces_report(self):
        script = Path(experiment.__file__).resolve()
        result = subprocess.run(
            [sys.executable, "-B", str(script), "--json"],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(result.stdout), experiment.run())


if __name__ == "__main__":
    unittest.main()
