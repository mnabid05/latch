"""Aggregate a verified gateway journal without exporting identifiers."""

from collections import Counter

from .policy import RULES


def summarize(rows: list) -> dict:
    rules = {rule["id"] for rule in RULES}
    outcomes = {"allow", "review", "block", "approved"}
    by_rule, by_outcome = Counter(), Counter()
    for row in rows:
        event = row["event"]
        rule, outcome = event.get("rule"), event.get("outcome")
        if type(rule) is not str or rule not in rules:
            rule = "other"
        if type(outcome) is not str or outcome not in outcomes:
            outcome = "other"
        by_rule[rule] += 1
        by_outcome[outcome] += 1
    return {"events": len(rows), "by_rule": dict(sorted(by_rule.items())),
            "by_outcome": dict(sorted(by_outcome.items()))}
