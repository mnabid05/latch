from copy import deepcopy
import json
import unittest

from latch.suite import run_suite
from tests.test_gateway import example


def fixture():
    case = {"id": "vendor", "proposal": example(),
            "expect": {"verdict": "review", "rule": "FLOW-02"}}
    return {"version": 1, "cases": [case]}


class SuiteTests(unittest.TestCase):
    def test_rule_and_verdict_checked_without_disclosing_source_data(self):
        doc = fixture()
        original = deepcopy(doc)
        result = run_suite(doc)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(doc, original)
        for key in ("payload", "destination", "agent", "session", "purpose"):
            self.assertNotIn(example()[key], json.dumps(result))
        for patch in ({"verdict": "allow"}, {"rule": "OLD-99"}):
            doc = fixture()
            doc["cases"][0]["expect"].update(patch)
            self.assertEqual(run_suite(doc)["failed"], 1)

    def test_empty_ambiguous_or_invalid_fixtures_never_pass(self):
        case = fixture()["cases"][0]
        for cases in ([], [case, case], [None], [case]*1001,
                      [{**case, "id": "<tag>"}], [{**case, "proposal": None}],
                      [{**case, "expect": {"verdict": "allow"}}]):
            with self.assertRaises(ValueError):
                run_suite({"version": 1, "cases": cases})
        with self.assertRaises(ValueError):
            run_suite({**fixture(), "version": True})

    def test_failed_expectations_do_not_inflate_coverage(self):
        doc = fixture()
        self.assertEqual(run_suite(doc)["covered"], ["FLOW-02"])
        doc["cases"][0]["expect"]["rule"] = "FLOW-01"
        result = run_suite(doc)
        self.assertEqual(result["covered"], [])
        self.assertIn("FLOW-02", result["missing"])

    def test_command_fails_closed_on_gaps_and_bad_input(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from latch.__main__ import main

        with TemporaryDirectory() as d, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            path = Path(d) / "sample.json"
            args = ["suite", str(path)]
            path.write_text(json.dumps(fixture()))
            self.assertEqual(main(args), 0)
            self.assertEqual(main([*args, "--require-all"]), 7)
            path.write_text(json.dumps(fixture()).replace("review", "allow"))
            self.assertEqual(main(args), 7)
            path.write_text("{}")
            self.assertEqual(main(args), 2)

    def test_junit_reports_gaps_and_mismatches_as_independent_failures(self):
        from xml.etree import ElementTree
        from latch.suite import junit

        doc = fixture()
        doc["cases"][0]["expect"]["verdict"] = "allow"
        report = junit(run_suite(doc), require_all=True)
        root = ElementTree.fromstring(report)
        self.assertEqual(root.get("tests"), "2")
        self.assertEqual(root.get("failures"), "2")
        self.assertEqual(len(root.findall("testcase/failure")), 2)
        self.assertNotIn(example()["payload"], report)
