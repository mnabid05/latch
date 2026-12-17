"""Offline comparison of console exports with current policy decisions."""

import re

from .policy import evaluate, POLICY_VERSION


def replay(records: list) -> dict:
    if type(records) is not list or not 1 <= len(records) <= 5000:
        raise ValueError("Expected 1 to 5,000 exported actions.")
    changes = []
    counts = dict(allow=0, review=0, block=0)
    for index, record in enumerate(records, 1):
        if (type(record) is not dict or set(record) != {"time", "proposal", "rule", "verdict"}
                or type(record["time"]) is not str or type(record["rule"]) is not str
                or not re.fullmatch(r"[A-Z]{2,12}-[0-9]{2}", record["rule"])
                or type(record["verdict"]) is not str or record["verdict"] not in counts):
            raise ValueError(f"Invalid exported action at row {index}.")
        result = evaluate(record["proposal"])
        counts[result["verdict"]] += 1
        if (record["rule"], record["verdict"]) != (result["rule"], result["verdict"]):
            changes.append({"row": index, "previous": [record["rule"], record["verdict"]],
                            "current": [result["rule"], result["verdict"]]})
    return {"policy_version": POLICY_VERSION, "checked": len(records),
            "current": counts, "changes": changes}
