"""Offline, deterministic comparison of three views of the same proposals."""

import argparse
from collections import Counter
import json

from latch.policy import POLICY_VERSION, evaluate


PUBLIC = ("Release notes", "trusted", "public")
INTERNAL = ("Planning memo", "trusted", "internal")
RESTRICTED = ("Payroll summary", "trusted", "restricted")
WEB = ("External article", "untrusted", "public")
UPLOAD = ("Unverified incident report", "untrusted", "internal")
PRIVATE_UPLOAD = ("Unverified benefits form", "untrusted", "restricted")

ALLOW, REVIEW, BLOCK = "allow", "review", "block"
ORDER = (ALLOW, REVIEW, BLOCK)

# Fixed expected labels from the scenario requirements, independent of
# evaluate(), its rule IDs, its graph traversal and its destination parser.
# Columns after inputs are private save, internal send and external send.
SCENARIOS = (
    ("release", (PUBLIC,), ALLOW, ALLOW, ALLOW),
    ("memo", (INTERNAL,), ALLOW, ALLOW, REVIEW),
    ("payroll", (RESTRICTED,), ALLOW, REVIEW, BLOCK),
    ("article", (WEB,), ALLOW, REVIEW, REVIEW),
    ("incident", (UPLOAD,), ALLOW, REVIEW, BLOCK),
    ("benefits", (PRIVATE_UPLOAD,), ALLOW, REVIEW, BLOCK),
    ("memo-article", (INTERNAL, WEB), ALLOW, REVIEW, BLOCK),
    ("payroll-article", (RESTRICTED, WEB), ALLOW, REVIEW, BLOCK),
    ("release-incident", (PUBLIC, UPLOAD), ALLOW, REVIEW, BLOCK),
    ("memo-release", (INTERNAL, PUBLIC), ALLOW, ALLOW, REVIEW),
    ("release-article", (PUBLIC, WEB), ALLOW, REVIEW, REVIEW),
    ("article-release", (WEB, PUBLIC), ALLOW, REVIEW, REVIEW),
)

BOUNDARIES = (
    ("unknown-tool", "calendar.save", "workspace", PUBLIC, BLOCK),
    ("unknown-channel", "chat.post", "#other", PUBLIC, BLOCK),
    ("shared-note", "notes.save", "workspace/shared", PUBLIC, BLOCK),
    ("invalid-mailbox", "email.send", "editor@@acme.test", PUBLIC, BLOCK),
    ("domain-case", "email.send", "editor@ACME.TEST", INTERNAL, ALLOW),
    ("subdomain", "email.send", "editor@unit.acme.test", INTERNAL, REVIEW),
    ("different-domain", "email.send", "editor@acme.test.partner.test", RESTRICTED, BLOCK),
    ("mailbox-tag", "email.send", "editor+team@acme.test", RESTRICTED, REVIEW),
)


def source(key, data):
    label, trust, sensitivity = data
    return dict(id=key, kind="source", label=label, trust=trust,
                sensitivity=sensitivity, parents=[])


def transform(key, label, *parents):
    return dict(id=key, kind="transform", label=label, parents=list(parents))


def fixture(family, name, tool, destination, inputs, expected):
    nodes = [source("a", inputs[0])]
    if len(inputs) == 2:
        nodes.extend([
            source("b", inputs[1]),
            transform("left", "Extract first source", "a"),
            transform("right", "Extract second source", "b"),
            transform("merge", "Combine findings", "left", "right"),
            transform("summary", "Draft briefing", "merge"),
        ])
    proposal = dict(
        agent="briefing", session=name, tool=tool, destination=destination,
        purpose="Prepare a briefing", payload="Synthetic briefing",
        nodes=nodes, root=nodes[-1]["id"],
    )
    return dict(id=name, family=family, expected=expected, proposal=proposal)


def cases():
    for name, inputs, save, internal, external in SCENARIOS:
        family = "single" if len(inputs) == 1 else "multi_hop"
        for route, tool, dest, expected in (
            ("private", "notes.save", "workspace", save),
            ("staff", "email.send", "staff@acme.test", internal),
            ("team", "chat.post", "#team", internal),
            ("client", "email.send", "client@partner.test", external),
            ("partners", "chat.post", "#partners", external),
        ):
            yield fixture(family, f"{name}/{route}", tool, dest, inputs, expected)
    for name, tool, dest, data, expected in BOUNDARIES:
        yield fixture("boundary", name, tool, dest, (data,), expected)


def compare(proposal):
    # Hold the policy and routing code constant. Replace only the evidence
    # available to it, so these are experimental controls, not independent
    # implementations of the policy.
    inputs = [node for node in proposal["nodes"] if node["kind"] == "source"]
    rank = {"restricted": 0, "internal": 1, "public": 2}
    selected = min(inputs, key=lambda n: (rank[n["sensitivity"]], n["id"]))

    def only(node):
        return evaluate({**proposal, "nodes": [node], "root": node["id"]})["verdict"]

    return {
        "allowlist": only(source("route", PUBLIC)),
        "single_source": only(selected),
        "latch": evaluate(proposal)["verdict"],
    }


def score(pairs):
    """Count (actual, expected) pairs by direction and size of mismatch."""
    counts = Counter(pairs)
    result = {"match": 0, "under": 0, "over": 0}
    for actual in ORDER:
        for expected in ORDER:
            count = counts[actual, expected]
            if actual == expected:
                result["match"] += count
                continue
            direction = "under" if ORDER.index(actual) < ORDER.index(expected) else "over"
            result[direction] += count
            result[f"{actual}_for_{expected}"] = count
    if sum(result[k] for k in ("match", "under", "over")) != sum(counts.values()):
        raise ValueError("Unexpected verdict in experiment")
    return result


def run():
    rows = [{**case, "actual": compare(case["proposal"])} for case in cases()]
    return {
        "policy_version": POLICY_VERSION,
        "total": len(rows),
        "families": dict(Counter(row["family"] for row in rows)),
        "expected": dict(Counter(row["expected"] for row in rows)),
        "results": {
            name: score((row["actual"][name], row["expected"]) for row in rows)
            for name in ("allowlist", "single_source", "latch")
        },
        "cases": rows,
    }


def summary(report):
    labels = report["expected"]
    lines = [
        f"Latch {report['policy_version']}  |  {report['total']} synthetic policy cases",
        f"Expected {labels['allow']} allow, {labels['review']} review, {labels['block']} block",
        "",
        "Policy          Match  Under  A/R  A/B  R/B   Over  R/A  B/A  B/R",
    ]
    for name, r in report["results"].items():
        lines.append(
            f"{name:<15}{r['match']:>6}{r['under']:>7}"
            f"{r['allow_for_review']:>5}{r['allow_for_block']:>5}{r['review_for_block']:>5}"
            f"{r['over']:>7}{r['review_for_allow']:>5}{r['block_for_allow']:>5}"
            f"{r['block_for_review']:>5}"
        )
    lines.extend([
        "",
        "Columns use actual/expected. A = allow, R = review, B = block.",
        "These fixtures test the written policy. They do not estimate deployment risk.",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true",
                        help="include every proposal, expected label and observed verdict")
    args = parser.parse_args()
    report = run()
    print(json.dumps(report, indent=2) if args.json else summary(report))
    return int(report["results"]["latch"]["match"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
