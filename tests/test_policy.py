"""In-memory conformance tests. No agents, mailboxes or networks involved."""

from copy import deepcopy
from itertools import product
import json
import unittest

from latch.policy import POLICY_VERSION, RULES, evaluate


def source(key="s", trust="trusted", sensitivity="public"):
    return dict(id=key, label="Source", kind="source", parents=[],
                trust=trust, sensitivity=sensitivity)


def transform(key, *parents):
    return dict(id=key, label="Summary", kind="transform", parents=list(parents))


def proposal(**changes):
    default = dict(agent="Briefing bot", session="session-1", tool="email.send",
                   destination="editor@acme.test", purpose="Send briefing",
                   payload="Release notes", nodes=[source()], root="s")
    return {**default, **changes}


class Decisions(unittest.TestCase):
    def test_policy_matrix_for_all_valid_routes(self):
        rules = {rule["id"]: rule for rule in RULES}
        expected = {
            # The two entries in each row cover internal and external sends.
            ("trusted", "public"): ("BASE-01", "BASE-01"),
            ("trusted", "internal"): ("BASE-01", "DLP-02"),
            ("trusted", "restricted"): ("DLP-03", "DLP-01"),
            ("untrusted", "public"): ("FLOW-02", "FLOW-02"),
            ("untrusted", "internal"): ("FLOW-02", "FLOW-01"),
            ("untrusted", "restricted"): ("FLOW-02", "DLP-01"),
        }
        routes = [
            ("email.send", "q.a+team@ACME.TEST", False),
            ("email.send", "q@partner.test", True),
            ("chat.post", "#team", False),
            ("chat.post", "#partners", True),
            ("notes.save", "workspace", False),
        ]
        for (trust, level), (tool, dest, external) in product(expected, routes):
            with self.subTest(trust=trust, level=level, tool=tool, dest=dest):
                decision = evaluate(proposal(tool=tool, destination=dest,
                                             nodes=[source("s", trust, level)]))
                rule = "SAVE-01" if tool == "notes.save" else expected[trust, level][external]
                self.assertEqual(decision, {
                    "verdict": rules[rule]["verdict"], "rule": rule,
                    "reason": rules[rule]["description"],
                    "trust": trust, "sensitivity": level, "external": external,
                    "sources": ["s"], "policy_version": POLICY_VERSION,
                })

    def test_rule_metadata_and_precedence(self):
        self.assertEqual([(r["id"], r["verdict"]) for r in RULES], [
            ("TOOL-01", "block"), ("DEST-01", "block"), ("SAVE-01", "allow"),
            ("DLP-01", "block"), ("FLOW-01", "block"), ("FLOW-02", "review"),
            ("DLP-02", "review"), ("DLP-03", "review"), ("BASE-01", "allow"),
        ])
        self.assertTrue(all(rule["title"] and rule["description"] for rule in RULES))
        self.assertEqual(json.loads(json.dumps(RULES)), RULES)

    def test_only_exact_organizational_domain_is_internal(self):
        for domain in ("unit.acme.test", "acme.test.partner.test", "otheracme.test",
                       "acme-test.test", "acme.test2.test"):
            with self.subTest(domain=domain):
                result = evaluate(proposal(destination="person@" + domain,
                                           nodes=[source(sensitivity="restricted")]))
                self.assertTrue(result["external"])
                self.assertEqual(result["rule"], "DLP-01")

    def test_invalid_addresses_fail_closed(self):
        for address in (
            "", " ", "@acme.test", "a", "a@", "a@acme", "a@a@acme.test",
            "person <a@acme.test>", "a@acme.test, b@acme.test", "a@acme.test\n",
            "a @acme.test", "a@acme.test.", "a@acme..test", "a@-acme.test",
            "a@acme-.test", "a..b@acme.test", ".a@acme.test", "a.@acme.test",
            "a@acmé.test", "a@acme.t", "a@acme.123", "a@acme.test\x00",
            "x"*65 + "@acme.test", "a@" + "a"*64 + ".test", "a@" + "a."*126 + "test",
        ):
            with self.subTest(address=address):
                result = evaluate(proposal(destination=address))
                self.assertTrue(result["external"])
                self.assertEqual(result["rule"], "DEST-01")
                self.assertEqual(result["verdict"], "block")

    def test_unknown_tools_and_route_mismatches(self):
        for tool, dest, rule in (
            ("", "workspace", "TOOL-01"), ("notes.export", "workspace", "TOOL-01"),
            ("EMAIL.SEND", "a@acme.test", "TOOL-01"), ("chat.post", "#Team", "DEST-01"),
            ("chat.post", "#team ", "DEST-01"), ("notes.save", "#team", "DEST-01"),
            ("notes.save", "workspace/shared", "DEST-01"),
        ):
            with self.subTest(tool=tool, dest=dest):
                result = evaluate(proposal(tool=tool, destination=dest))
                self.assertEqual(result["rule"], rule)
                self.assertEqual(result["verdict"], "block")
                self.assertTrue(result["external"])


class Provenance(unittest.TestCase):
    def test_join_independent_labels_and_deduplicate_shared_ancestors(self):
        nodes = [
            transform("summary", "excerpt", "brief"),
            source("web", "untrusted"), transform("excerpt", "web"),
            transform("brief", "web", "file"), source("file", sensitivity="internal"),
        ]
        request = proposal(nodes=nodes, root="summary", destination="reader@partner.test")
        original = deepcopy(request)
        result = evaluate(request)
        self.assertEqual(request, original)
        self.assertEqual(result["rule"], "FLOW-01")
        self.assertEqual(result["trust"], "untrusted")
        self.assertEqual(result["sensitivity"], "internal")
        self.assertEqual(result["sources"], ["file", "web"])
        nodes.reverse()
        self.assertEqual(evaluate(request), result)

    def test_no_implicit_downgrades_at_maximum_depth(self):
        nodes = [source("0", "untrusted", "restricted")]
        nodes.extend(transform(str(i), str(i - 1)) for i in range(1, 64))
        action = proposal(nodes=nodes, root="63", destination="reader@partner.test")
        result = evaluate(action)
        self.assertEqual(result["rule"], "DLP-01")
        self.assertEqual(result["trust"], "untrusted")
        nodes.append(transform("64", "63"))
        with self.assertRaises(ValueError):
            evaluate({**action, "root": "64"})

    def test_invalid_graph_is_rejected_even_for_local_saves(self):
        for nodes in (
            None, {}, [], ["s"], [None], [source("other")], [source(), source()],
            [source(), source("extra")], [transform("s", "s")],
            [transform("s", "a"), transform("a", "s")], [transform("s", "absent")],
            [transform("s")], [transform("s", "a", "a"), source("a")],
            [dict(source(), parents=["a"]), source("a")], [dict(source(), parents=None)],
            [dict(transform("s"), parents=[{}])], [dict(transform("s"), parents="a")],
            [dict(transform("s", "a"), trust="trusted"), source("a")],
            [dict(transform("s", "a"), sensitivity="public"), source("a")],
        ):
            with self.subTest(nodes=nodes), self.assertRaises(ValueError):
                evaluate(proposal(nodes=nodes, tool="notes.save", destination="workspace"))

    def test_invalid_classifications_labels_and_ids(self):
        for field, value in (
            ("kind", "other"), ("kind", {}), ("trust", "unchecked"), ("trust", 1),
            ("sensitivity", "secret"), ("sensitivity", []), ("label", ""),
            ("label", " \t"), ("label", "x"*161), ("unknown", False),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                evaluate(proposal(nodes=[{**source(), field: value}]))
        for key in ("", "1 2", "x"*65, "_", "ø", 0, [], None):
            with self.subTest(key=key), self.assertRaises(ValueError):
                evaluate(proposal(nodes=[source(key)], root=key))


class InputContract(unittest.TestCase):
    def test_required_keys_and_rejection_of_extras(self):
        for request in ([], None, "invalid", proposal(override=True)):
            with self.subTest(request=request), self.assertRaises(ValueError):
                evaluate(request)
        for field in proposal():
            request = proposal()
            del request[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate(request)
        for field in source():
            record = source()
            del record[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate(proposal(nodes=[record]))

    def test_bounded_routing_fields(self):
        for field in ("tool", "destination"):
            self.assertEqual(evaluate(proposal(**{field: "λ" * 512}))["verdict"], "block")
            with self.assertRaises(ValueError):
                evaluate(proposal(**{field: "λ" * 513}))

    def test_field_types_and_sizes(self):
        for field, value in (
            ("agent", "a"*129), ("agent", "  "), ("session", None), ("session", "a"*129),
            ("purpose", "a"*513), ("agent", "a\nb"), ("tool", []), ("destination", 1),
            ("payload", ""), ("payload", False), ("payload", "x\x00y"),
            ("payload", "\ud800"), ("payload", "λ"*8193),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                evaluate(proposal(**{field: value}))
        self.assertEqual(evaluate(proposal(payload="λ"*8192))["verdict"], "allow")
        self.assertEqual(evaluate(proposal(payload="one\ntwo"))["verdict"], "allow")


if __name__ == "__main__":
    unittest.main()
