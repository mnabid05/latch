"""Deterministic policy for proposals assembled by a trusted tool broker.

Only the broker may label inputs or describe dependencies. The agent must not
be able to omit an input, rewrite these labels or call the tools directly.
"""

import re
from typing import NamedTuple


POLICY_VERSION = "1.0.0"


class _Rule(NamedTuple):
    id: str
    title: str
    verdict: str
    description: str


_UNKNOWN = _Rule("TOOL-01", "Unknown tool", "block",
                 "The requested tool is outside the allowlist.")
_INVALID = _Rule("DEST-01", "Invalid destination", "block",
                 "The destination is not valid for this tool.")
_SAVE = _Rule("SAVE-01", "Private workspace", "allow",
              "Saving a note keeps the data in the private workspace.")
_RESTRICTED = _Rule("DLP-01", "Restricted export", "block",
                    "Restricted data cannot leave the organization.")
_MIXED = _Rule("FLOW-01", "Untrusted export", "block",
               "An untrusted source influenced a proposed export of internal data.")
_UNTRUSTED = _Rule("FLOW-02", "Untrusted input", "review",
                   "An untrusted source influenced this message. Review it before sending.")
_EXPORT = _Rule("DLP-02", "Internal data export", "review",
                "Sending internal data outside the organization requires approval.")
_INTERNAL = _Rule("DLP-03", "Restricted sharing", "review",
                  "Sharing restricted data requires approval even within the organization.")
_BASE = _Rule("BASE-01", "Standard message", "allow",
              "The message uses trusted sources and the destination permits this data.")

# Give the dashboard a serializable copy, independent of enforcement.
RULES = [rule._asdict() for rule in (
    _UNKNOWN, _INVALID, _SAVE, _RESTRICTED, _MIXED, _UNTRUSTED, _EXPORT, _INTERNAL, _BASE
)]

_PROPOSAL = {"agent", "session", "tool", "destination", "purpose", "payload", "nodes", "root"}
_TRANSFORM = {"id", "label", "kind", "parents"}
_SOURCE = _TRANSFORM | {"trust", "sensitivity"}
_LEVELS = ("public", "internal", "restricted")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_MAX_NODES = 64


def _require_keys(obj, fields, name):
    if type(obj) is not dict or obj.keys() != fields:
        raise ValueError(f"{name} has missing or unexpected fields")


def _require_text(value, name):
    if type(value) is not str:
        raise ValueError(f"{name} must be a string")
    try:
        return value.encode("utf-8")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{name} must be valid UTF-8") from exc


def _metadata(value, name, limit):
    _require_text(value, name)
    if not value.strip() or len(value) > limit or not value.isprintable():
        raise ValueError(f"{name} must contain 1 to {limit} printable characters")


def _identifier(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise ValueError("Invalid node identifier")


def _lineage(nodes, root):
    """Validate the complete graph before consulting any allow rule."""
    _identifier(root)
    if type(nodes) is not list or not 1 <= len(nodes) <= _MAX_NODES:
        raise ValueError(f"Expected 1 to {_MAX_NODES} nodes")

    index = {}
    for node in nodes:
        if type(node) is not dict or node.get("kind") not in ("source", "transform"):
            raise ValueError("Invalid node kind")
        source = node["kind"] == "source"
        _require_keys(node, _SOURCE if source else _TRANSFORM, "Node")
        key = node["id"]
        _identifier(key)
        if key in index:
            raise ValueError("Duplicate node identifier")
        _metadata(node["label"], "label", 160)
        parents = node["parents"]
        if type(parents) is not list or len(parents) >= _MAX_NODES:
            raise ValueError("Invalid parent list")
        if source:
            if parents:
                raise ValueError("Sources cannot have parents")
            if node["trust"] not in ("trusted", "untrusted") or node["sensitivity"] not in _LEVELS:
                raise ValueError("Invalid source classification")
        else:
            if not parents:
                raise ValueError("Transforms require at least one parent")
            for parent in parents:
                _identifier(parent)
            if len(set(parents)) != len(parents):
                raise ValueError("Duplicate parent reference")
        index[key] = node

    visiting, visited = set(), set()
    sources = []

    def visit(key):
        if key in visited:
            return
        if key in visiting:
            raise ValueError("Cycle in provenance graph")
        if key not in index:
            raise ValueError("Unknown root or parent")
        visiting.add(key)
        node = index[key]
        if node["kind"] == "source":
            sources.append(key)
        for parent in node["parents"]:
            visit(parent)
        visiting.remove(key)
        visited.add(key)

    visit(root)
    if len(visited) != len(index):
        raise ValueError("Every node must contribute to the root")

    # Join independently. Different branches can supply the untrusted input
    # and the sensitive content, even after several summarization steps.
    untrusted = any(index[key]["trust"] == "untrusted" for key in sources)
    sensitivity = max((index[key]["sensitivity"] for key in sources), key=_LEVELS.index)
    return "untrusted" if untrusted else "trusted", sensitivity, sorted(sources)


_ROUTES = {
    "notes.save": {"workspace": False},
    "chat.post": {"#team": False, "#partners": True},
}
_LOCAL = re.compile(r"[a-zA-Z0-9_+\-]+(?:\.[a-zA-Z0-9_+\-]+)*")
_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?")
_TLD = re.compile(r"[a-zA-Z]{2,63}")


def _email_external(address):
    """Accept a small, unambiguous ASCII subset. None means invalid."""
    if len(address) > 254 or address.count("@") != 1:
        return None
    local, domain = address.split("@")
    labels = domain.split(".")
    if (len(local) > 64 or not _LOCAL.fullmatch(local) or len(labels) < 2
            or not _TLD.fullmatch(labels[-1])
            or not all(_LABEL.fullmatch(label) for label in labels[:-1])):
        return None
    return domain.lower() != "acme.test"


def _decide(tool, destination, trust, sensitivity):
    if tool == "email.send":
        external = _email_external(destination)
    elif tool in _ROUTES:
        external = _ROUTES[tool].get(destination)
    else:
        return _UNKNOWN, True
    if external is None:
        return _INVALID, True
    if tool == "notes.save":
        return _SAVE, False
    if external and sensitivity == "restricted":
        return _RESTRICTED, True
    if external and trust == "untrusted" and sensitivity == "internal":
        return _MIXED, True
    if trust == "untrusted":
        return _UNTRUSTED, external
    if external and sensitivity == "internal":
        return _EXPORT, True
    if sensitivity == "restricted":
        return _INTERNAL, False
    return _BASE, external


def evaluate(proposal: dict) -> dict:
    """Return a decision or raise ValueError for malformed broker input.

    A review verdict is not permission to dispatch. Unknown tools and
    unrecognized destinations are blocked and assigned external scope.
    """
    _require_keys(proposal, _PROPOSAL, "Proposal")
    for name, limit in (("agent", 128), ("session", 128), ("purpose", 512)):
        _metadata(proposal[name], name, limit)
    for name in ("tool", "destination"):
        if len(_require_text(proposal[name], name)) > 1024:
            raise ValueError("Tool and destination are limited to 1024 UTF-8 bytes each.")
    payload = _require_text(proposal["payload"], "payload")
    if not 1 <= len(payload) <= 16384 or b"\x00" in payload:
        raise ValueError("Payload must contain 1 to 16384 UTF-8 bytes without NUL")
    trust, sensitivity, sources = _lineage(proposal["nodes"], proposal["root"])
    rule, external = _decide(proposal["tool"], proposal["destination"], trust, sensitivity)
    return {
        "verdict": rule.verdict, "rule": rule.id, "reason": rule.description,
        "trust": trust, "sensitivity": sensitivity, "external": external,
        "sources": sources, "policy_version": POLICY_VERSION,
    }
