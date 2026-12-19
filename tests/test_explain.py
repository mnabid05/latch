import json
import unittest

from latch.explain import explain
from tests.test_gateway import example


class ExplanationTests(unittest.TestCase):
    def test_shared_input_takes_shortest_path_and_omits_contents(self):
        p = example()
        p["nodes"].append({"kind": "transform", "id": "out", "label": "Reply",
                           "parents": ["draft", "input"]})
        p["root"] = "out"
        result = explain(p)
        self.assertEqual(result["paths"][0]["path"], ["input", "out"])
        self.assertTrue(result["paths"][0]["untrusted"])
        for value in [p["payload"], p["destination"], p["purpose"], p["nodes"][0]["label"]]:
            self.assertNotIn(value, json.dumps(result))

    def test_bad_root_fails_before_explanation(self):
        with self.assertRaises(ValueError):
            explain({**example(), "root": "missing"})

    def test_equal_length_paths_are_independent_of_parent_order(self):
        p = example()
        p["nodes"].extend([{**p["nodes"][1], "id": "alternate"},
                           {**p["nodes"][1], "id": "out", "parents": ["draft", "alternate"]}])
        p["root"] = "out"
        first = explain(p)
        p["nodes"][-1]["parents"].reverse()
        self.assertEqual(explain(p), first)
        self.assertEqual(first["paths"][0]["path"], ["input", "alternate", "out"])
