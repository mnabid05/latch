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
