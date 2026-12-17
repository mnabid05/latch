"""Detect stale browser builds and any agent-dependent policy drift."""

from itertools import combinations
import json
import unittest

from build_console import BASE, AGENTS, SOURCES, ROUTES, examples, proposal, render
from latch.policy import RULES, POLICY_VERSION, evaluate


def read_data(html):
    raw = html.split("const D = ", 1)[1]
    return json.JSONDecoder().raw_decode(raw)[0]


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (BASE / "Latch.html").read_text(encoding="utf-8")
        cls.data = read_data(cls.html)

    def test_current_console_and_policy(self):
        fresh = render()
        # The sample run has unique signatures and timestamps at each build.
        for html in [self.html, fresh]:
            info = read_data(html)
            self.assertEqual(info["rules"], RULES)
            self.assertEqual(info["version"], POLICY_VERSION)
            self.assertEqual(info["agents"], AGENTS)
            self.assertEqual(info["sources"], SOURCES)
            self.assertEqual(info["routes"], ROUTES)
            self.assertEqual([r["event"]["outcome"] for r in info["journal"]],
                             ["block", "review", "approved", "block", "allow", "block", "allow"])
            self.assertNotIn("/*DATA*/null", html)
            self.assertNotIn("script src", html)
            self.assertIn("default-src 'none'", html)
        def without_data(html):
            return html.split("const D = ", 1)[0] + html.split("const D = ", 1)[1].split("\n", 1)[1]
        self.assertEqual(without_data(fresh), without_data(self.html))

    def test_all_selectable_proposals_match_python(self):
        checked = 0
        for n in range(1, len(SOURCES)+1):
            for subset in combinations(SOURCES, n):
                ids = [s["id"] for s in subset]
                for tool, destinations in ROUTES.items():
                    for dest in destinations:
                        key = "|".join([tool, dest, *ids])
                        for agent in AGENTS:
                            p = proposal(agent, tool, dest, ids, session="sandbox-931")
                            d = evaluate(p)
                            self.assertEqual(self.data["matrix"][key],
                                             [d[k] for k in ("rule", "trust", "sensitivity", "external")])
                            checked += 1
        self.assertEqual(checked, 868)

    def test_cli_examples(self):
        for expected, p in examples().items():
            path = BASE / "examples" / (expected + ".json")
            self.assertEqual(p, json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual(evaluate(p)["verdict"], expected)
