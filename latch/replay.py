"""Offline comparison of console exports with current policy decisions."""

from datetime import datetime
import re

from .policy import evaluate, POLICY_VERSION


def _timestamp(value):
    if type(value) is not str or not re.fullmatch(
            r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?Z", value, re.ASCII):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def replay(records: list) -> dict:
    if type(records) is not list or not 1 <= len(records) <= 5000:
        raise ValueError("Expected 1 to 5,000 exported actions.")
    changes = []
    rank = {"allow": 0, "review": 1, "block": 2}
    drift = {"relaxed": 0, "tightened": 0, "rule_only": 0}
    counts = dict(allow=0, review=0, block=0)
    for index, record in enumerate(records, 1):
        if (type(record) is not dict or set(record) != {"time", "proposal", "rule", "verdict"}
                or not _timestamp(record["time"]) or type(record["rule"]) is not str
                or not re.fullmatch(r"[A-Z]{2,12}-[0-9]{2}", record["rule"])
                or type(record["verdict"]) is not str or record["verdict"] not in counts):
            raise ValueError(f"Invalid exported action at row {index}.")
        try:
            result = evaluate(record["proposal"])
        except ValueError:
            raise ValueError(f"Invalid proposal at row {index}.") from None
        counts[result["verdict"]] += 1
        if (record["rule"], record["verdict"]) != (result["rule"], result["verdict"]):
            delta = rank[result["verdict"]] - rank[record["verdict"]]
            category = "tightened" if delta > 0 else "relaxed" if delta < 0 else "rule_only"
            drift[category] += 1
            changes.append({"row": index, "category": category,
                            "previous": [record["rule"], record["verdict"]],
                            "current": [result["rule"], result["verdict"]]})
    return {"policy_version": POLICY_VERSION, "checked": len(records),
            "current": counts, "changes": changes, "drift": drift}
