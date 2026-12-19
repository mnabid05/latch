"""Offline example. The model's only output is a three-field tool request."""

import secrets
import tempfile
from pathlib import Path

from latch.broker import Limits, Run, Source
from latch.gateway import Gateway
from latch.store import Store


def run(directory):
    key = secrets.token_bytes(32)
    journal = Store(str(Path(directory) / "demo.sqlite3"), key)
    gateway = Gateway(journal, key)
    session = Run(gateway, agent="Scout", session="demo-1", purpose="Summarize launch timing.")

    # The host assigns immutable version IDs, labels and permissions. In a real
    # app, every retrieval and context handoff must pass through this boundary.
    plan = Source("plan.v4", "Launch plan", "trusted", "internal", "Target date is May 9.")
    web = Source("web.v2", "Vendor webpage", "untrusted", "public", "Vendor availability pending.")
    session.observe(plan)
    session.observe(web)

    # Synthetic model output has no control over lineage or agent identity.
    message = {"tool": "chat.post", "destination": "#partners",
               "payload": "Target date is May 9, subject to vendor availability."}
    print("External post   ", session.submit(message)["outcome"])
    team = {**message, "destination": "#team"}
    print("Internal post   ", session.submit(team)["outcome"])

    # Illustrative confirmation only. Never let an agent issue its own token.
    reviewed = session.review_copy(team)
    token = gateway.approve(reviewed, "simulated-reviewer")
    print("Approved post   ", session.submit(team, token)["outcome"])
    print("Repeated attempt", session.submit(team, token)["outcome"])
    print("Mock outbox     ", [d.destination for d in session.outbox])
    print("Journal verified", journal.verify())
    if len(session.outbox) != 1 or session.outbox[0].destination != "#team" or not journal.verify():
        raise SystemExit("Unexpected demonstration result.")


def delegation(directory):
    key = secrets.token_bytes(32)
    store = Store(Path(directory) / "family.sqlite3", key)
    gate = Gateway(store, key, private_ids=True)
    root = Run(gate, agent="Scout", session="parent", purpose="Write update",
               routes=frozenset({("chat.post", "#team")}),
               limits=Limits(max_depth=1, max_sessions=3, max_deliveries=1, max_bytes=80))
    root.observe(Source("note.v2", "Brief", "trusted", "internal", "Ship on Friday."))
    first, second = [root.handoff(agent="Writer", session=s, purpose="Post update")
                     for s in ("first", "second")]
    request = {"tool": "chat.post", "destination": "#team", "payload": "Ship on Friday."}
    first.submit(request)
    try:
        second.submit(request)
    except PermissionError:
        print("Shared delivery cap enforced", root.usage())
    else:
        raise SystemExit("Sibling exceeded the shared cap.")
    root.stop_family()
    if len(first.outbox) != 1 or second.outbox or store.head()["seq"] != 1:
        raise SystemExit("Unexpected delegation result.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        run(directory)
        delegation(directory)
