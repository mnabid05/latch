"""Aggregate a verified gateway journal without exporting identifiers."""

from collections import Counter
from collections.abc import Iterable

from .policy import RULES


def summarize(rows: Iterable[dict]) -> dict:
    rules = {rule["id"] for rule in RULES}
    outcomes = {"allow", "review", "block", "approved"}
    by_rule, by_outcome = Counter(), Counter()
    transitions = Counter()
    for row in rows:
        event = row["event"]
        rule, outcome = event.get("rule"), event.get("outcome")
        if type(rule) is not str or rule not in rules:
            rule = "other"
        if type(outcome) is not str or outcome not in outcomes:
            outcome = "other"
        verdict = event.get("verdict")
        if type(verdict) is not str or verdict not in ("allow", "review", "block"):
            verdict = "other"
        transitions[f"{verdict}/{outcome}"] += 1
        by_rule[rule] += 1
        by_outcome[outcome] += 1
    return {"events": by_outcome.total(), "verdict_outcomes": dict(sorted(transitions.items())), "by_rule": dict(sorted(by_rule.items())),
            "by_outcome": dict(sorted(by_outcome.items()))}
