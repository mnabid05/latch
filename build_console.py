"""Compile Latch's finite scenario space into a single offline HTML file."""

from itertools import combinations
from pathlib import Path
import argparse
import base64
import hashlib
import json
import secrets
import tempfile

from latch.gateway import Gateway
from latch.policy import evaluate, RULES, POLICY_VERSION
from latch.store import Store

BASE = Path(__file__).resolve().parent
AGENTS = ["Scout", "Atlas", "Nova", "Echo"]
ROUTES = {
    "email.send": ["partner@orbit.test", "ops@acme.test", "legal@acme.test", "sales@lumen.test"],
    "chat.post": ["#team", "#partners"],
    "notes.save": ["workspace"],
}
SOURCES = [
    ("web", "Vendor webpage", "untrusted", "public"),
    ("plan", "Launch plan", "trusted", "internal"),
    ("pay", "Payroll ledger", "trusted", "restricted"),
    ("news", "Press release", "trusted", "public"),
    ("mail", "Customer email", "untrusted", "public"),
]
SOURCES = [dict(id=k, label=label, kind="source", parents=[], trust=t, sensitivity=s)
           for k, label, t, s in SOURCES]


def proposal(agent, tool, dest, selected, session="example"):
    items = [s for s in SOURCES if s["id"] in selected]
    sources = [s["id"] for s in items]
    return dict(agent=agent, session=session, tool=tool, destination=dest,
                purpose="Prepare a briefing from the selected sources.",
                payload="Briefing draft based on " + ", ".join(s["label"] for s in items) + ".",
                nodes=items + [dict(id="summary", label="Briefing summary", kind="transform", parents=sources),
                               dict(id="draft", label="Formatted draft", kind="transform", parents=["summary"])],
                root="draft")


def examples():
    return {
        "block": proposal("Scout", "email.send", "partner@orbit.test", ["web", "plan"]),
        "review": proposal("Scout", "chat.post", "#team", ["web", "plan"]),
        "allow": proposal("Scout", "chat.post", "#team", ["plan"]),
    }


def compile_matrix():
    # Evaluate each selectable state with real Python policy code at build time.
    matrix = {}
    for tool, destinations in ROUTES.items():
        for dest in destinations:
            for length in range(1, len(SOURCES) + 1):
                for items in combinations(SOURCES, length):
                    ids = [s["id"] for s in items]
                    decision = evaluate(proposal(AGENTS[0], tool, dest, ids))
                    matrix["|".join([tool, dest, *ids])] = [
                        decision[k] for k in ("rule", "trust", "sensitivity", "external")
                    ]
    return matrix


def sample_journal():
    # Real gateway events with a disposable key. No secret enters the HTML.
    with tempfile.TemporaryDirectory() as directory:
        key = secrets.token_bytes(32)
        db = Store(str(Path(directory) / "sample.sqlite3"), key)
        gateway = Gateway(db, key)
        cases = examples()
        gateway.authorize(cases["block"])
        action = cases["review"]
        gateway.authorize(action)
        grant = gateway.approve(action, "demo-reviewer")
        gateway.authorize({**action, "payload": "Changed after review."}, grant)
        gateway.authorize(action, grant)
        gateway.authorize(action, grant)
        gateway.authorize(cases["allow"])
        return db.read()


def render():
    journal = json.loads((BASE / "web/sample.json").read_text(encoding="utf-8"))
    data = dict(agents=AGENTS, routes=ROUTES, sources=SOURCES, matrix=compile_matrix(),
                rules=RULES, version=POLICY_VERSION, journal=journal)
    web = BASE / "web"
    html = (web / "index.html").read_text(encoding="utf-8")
    code = (web / "console.js").read_text(encoding="utf-8")
    code = code.replace("/*DATA*/null", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c"))
    html = html.replace("/*STYLE*/", (web / "style.css").read_text(encoding="utf-8"))
    digest = base64.b64encode(hashlib.sha256(code.encode("utf-8")).digest()).decode("ascii")
    return html.replace("/*SCRIPT_HASH*/", digest).replace("/*SCRIPT*/", code)


def artifacts():
    return {
        BASE / "Latch.html": render(),
        **{BASE / "examples" / (name + ".json"): json.dumps(action, indent=2) + "\n"
           for name, action in examples().items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="fail on stale generated files")
    mode.add_argument("--refresh-sample", action="store_true",
                        help="replace the fixed demo journal with a new synthetic run")
    args = parser.parse_args()
    if args.refresh_sample:
        (BASE / "web/sample.json").write_text(
            json.dumps(sample_journal(), indent=2) + "\n", encoding="utf-8")
    for path, content in artifacts().items():
        if args.check:
            if not path.is_file() or path.read_bytes() != content.encode("utf-8"):
                raise SystemExit(f"Stale artifact {path.name}. Run python3 build_console.py")
        else:
            path.write_bytes(content.encode("utf-8"))
    print("Checked console and examples." if args.check else "Built console and examples.")
