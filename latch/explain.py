"""Reconstruct one shortest path per contributing source, without content."""

from collections import deque

from .policy import evaluate


def explain(proposal: dict) -> dict:
    """Preview a validated graph in O(nodes + edges + reported path sizes)."""
    decision = evaluate(proposal)
    by_id = {node["id"]: node for node in proposal["nodes"]}
    root = proposal["root"]
    toward_root = {root: None}
    pending = deque([root])
    while pending:
        current = pending.popleft()
        for parent in sorted(by_id[current]["parents"]):
            if parent not in toward_root:
                toward_root[parent] = current
                pending.append(parent)

    paths = []
    for key in decision["sources"]:
        node = by_id[key]
        route = [key]
        while route[-1] != root:
            route.append(toward_root[route[-1]])
        paths.append({"id": key, "path": route, "untrusted": node["trust"] == "untrusted",
                      "sets_sensitivity": node["sensitivity"] == decision["sensitivity"]})
    return {**decision, "paths": paths}
