"""Versioned, offline policy expectations for trusted CI fixtures."""

import re
from xml.etree import ElementTree as ET

from .policy import evaluate, POLICY_VERSION, RULES


def run_suite(document: dict) -> dict:
    """Compare explicit expectations. Never include proposals in results."""
    if (type(document) is not dict or set(document) != {"version", "cases"}
            or type(document["version"]) is not int or document["version"] != 1
            or type(document["cases"]) is not list or not 1 <= len(document["cases"]) <= 1000):
        raise ValueError("Expected a v1 suite containing 1 to 1000 cases.")
    seen = set()
    results = []
    for index, case in enumerate(document["cases"], 1):
        if (type(case) is not dict or set(case) != {"id", "expect", "proposal"}
                or type(case["id"]) is not str
                or not re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]{0,63}", case["id"])
                or case["id"] in seen):
            raise ValueError(f"Missing, duplicated or invalid case at position {index}.")
        seen.add(case["id"])
        expected = case["expect"]
        if (type(expected) is not dict or set(expected) != {"rule", "verdict"}
                or type(expected["rule"]) is not str
                or not re.fullmatch("[A-Z]{2,12}-[0-9]{2}", expected["rule"])
                or expected["verdict"] not in ("allow", "review", "block")):
            raise ValueError(f"Invalid expectation at position {index}.")
        try:
            decision = evaluate(case["proposal"])
        except ValueError:
            raise ValueError(f"Invalid proposal at position {index}.") from None
        actual = {k: decision[k] for k in ("verdict", "rule")}
        results.append({"id": case["id"], "expected": expected.copy(),
                        "actual": actual, "passed": actual == expected})
    covered = {r["actual"]["rule"] for r in results if r["passed"]}
    missing = [rule["id"] for rule in RULES if rule["id"] not in covered]
    return {"policy_version": POLICY_VERSION, "cases": results,
            "covered": sorted(covered), "missing": missing,
            "failed": sum(not r["passed"] for r in results)}


def junit(result: dict, *, require_all=False) -> str:
    """Emit a CI-readable report with a separate test for required coverage."""
    gap = bool(require_all and result["missing"])
    root = ET.Element("testsuite", name="Latch",
                      tests=str(len(result["cases"]) + int(require_all)),
                      failures=str(result["failed"] + int(gap)))
    for item in result["cases"]:
        case = ET.SubElement(root, "testcase", name=item["id"], classname="latch.policy")
        if not item["passed"]:
            before, after = item["expected"], item["actual"]
            ET.SubElement(case, "failure", message=(
                f"Expected {before['rule']} {before['verdict']}, "
                f"received {after['rule']} {after['verdict']}"))
    if require_all:
        case = ET.SubElement(root, "testcase", name="all-rules", classname="latch.coverage")
        if gap:
            ET.SubElement(case, "failure", message="Missing " + ", ".join(result["missing"]))
    return ET.tostring(root, encoding="unicode")
