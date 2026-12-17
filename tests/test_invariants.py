"""Metamorphic tests independent of the hand-labeled policy experiment."""

from itertools import product
import unittest

from latch.policy import evaluate
from tests.test_gateway import example


class PolicyInvariants(unittest.TestCase):
    def test_adding_influence_cannot_weaken_a_decision(self):
        ranks = {"allow": 0, "review": 1, "block": 2}
        labels = list(product(("trusted", "untrusted"), ("public", "internal", "restricted")))
        routes = [("email.send", "ops@acme.test"), ("email.send", "outside@orbit.test"),
                  ("chat.post", "#partners"), ("chat.post", "#team"), ("notes.save", "workspace")]
        for route, first, second in product(routes, labels, labels):
            p = example()
            p["tool"], p["destination"] = route
            source, draft = p["nodes"]
            source["trust"], source["sensitivity"] = first
            before = evaluate(p)
            p["nodes"].append({**source, "id": "extra", "trust": second[0],
                               "sensitivity": second[1]})
            draft["parents"].append("extra")
            after = evaluate(p)
            self.assertGreaterEqual(ranks[after["verdict"]], ranks[before["verdict"]])
            p["nodes"].reverse()
            draft["parents"].reverse()
            self.assertEqual(after, evaluate(p))
            p["nodes"].append({"kind": "transform", "id": "wrapper",
                               "label": "Intermediate", "parents": ["draft"]})
            p["root"] = "wrapper"
            self.assertEqual(after, evaluate(p))
