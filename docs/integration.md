# Integrating the Latch gateway

Latch evaluates a proposed action. It does not send email, post messages or
save notes. A **trusted broker** must control the tool credentials, build the
[proposal and provenance graph](policy.md) and dispatch only the exact
approved action. If the model can reach the tool directly or choose its own
source labels, the broker cannot enforce the policy.

## Start with host-controlled inputs

Run `python3 reference_run.py` to exercise the [reference broker](../latch/broker.py).
The host chooses the session and purpose and calls `observe` before handing
text to an agent. The sole model-controlled argument shape is
`{"tool":"chat.post","destination":"#team","payload":"Draft"}`.
The broker's `review_copy` provides an independent proposal to the reviewer.
At submission the broker reconstructs the proposal using all observed source
versions. A newly observed source changes the fingerprint even if the
policy still returns review. The private in-memory outbox captures an
immutable copy only after successful authorization.

## Try the review cycle

Run this example from the project root. It uses a temporary SQLite journal
and a simulated reviewer. Nothing leaves the machine.

```sh
python3 - <<'PY'
from pathlib import Path
from secrets import token_bytes
from tempfile import TemporaryDirectory

from latch.gateway import Gateway
from latch.store import Store

action = {
    "agent": "briefing-bot", "session": "run-7", "tool": "chat.post",
    "destination": "#team", "purpose": "Share the supplier update.",
    "payload": "The sample arrives on Thursday.",
    "nodes": [{"id": "notice", "kind": "source", "label": "Supplier notice",
               "parents": [], "trust": "untrusted", "sensitivity": "public"}],
    "root": "notice",
}
with TemporaryDirectory() as directory:
    key = token_bytes(32)
    journal = Store(str(Path(directory) / "demo.sqlite"), key)
    gate = Gateway(journal, key)
    print("Preview", gate.check(action)["verdict"])
    decision = gate.authorize(action)
    if decision["outcome"] != "review":
        raise RuntimeError("Expected a reviewable request.")

    # This line represents a separate, authenticated human confirmation.
    grant = gate.approve(action, reviewer="demo-reviewer")
    changed = {**action, "destination": "#partners"}
    for candidate in [changed, action, action]:
        result = gate.authorize(candidate, grant)
        if result["authorized"] is True:
            print("Would dispatch", candidate["destination"])
    print([row["event"]["outcome"] for row in journal.read()])
PY
```

Expect exactly one `Would dispatch #team` line and the journal outcomes
`review`, `approved`, `block`, `allow`, `block`.
The changed destination fails before redemption. The original proposal
can still use the token once.

## Broker contract

| Method | Result | Persistent effect |
| --- | --- | --- |
| `check(proposal)` | Policy decision with a keyed fingerprint | None |
| `approve(proposal, reviewer, ttl=120)` | One-use bearer token for a reviewable action | Records issuance |
| `authorize(proposal, token=None)` | Current decision plus `authorized`, `outcome`, `message`, `seq` | Records the decision and atomically spends any accepted token |

1. **Prepare a private snapshot.** Use a size-limited JSON decoder that rejects
   duplicate keys. Bind agent and session identifiers to authenticated broker
   state. Include all data and instructions that influenced the action. Persist
   the snapshot away from the model and protect it against edits.
2. **Request a decision.** Call `authorize` without a token. Only
   `authorized is True` permits dispatch. A `review` outcome pauses the
   request. A `block` stops it. Any exception, including invalid input, failed
   writes or integrity errors, must stop dispatch.
3. **Review the exact action.** Present the full recipient, tool, message,
   source classifications and purpose as inert text to an authorized human.
   After explicit confirmation, retrieve the same protected snapshot and call
   `approve` with the authenticated reviewer ID. A reviewer string alone
   proves nothing. Keep the approval method and bearer token out of the
   agent's reach. A second approval issues a separate grant, so deduplicate
   repeated confirmation requests in the broker.
4. **Recheck at dispatch.** Pass the snapshot and token to `authorize`.
   The original policy `verdict` may still be `review` after an approval.
   Check `authorized` on the final result. A supplied token for any other
   verdict fails closed. Never automatically retry without that token.
5. **Dispatch once.** Use the same snapshot immediately. Verify the adapter's
   routing and arguments match the reviewed values. Use a stable operation ID
   for downstream deduplication. A journal `allow` means permission was
   granted. It does not prove the external service received the action.

## Security properties and limits

- Use at least 32 random bytes of durable secret key material per trust
  domain. Keep it outside the database and the agent runtime. All workers
  in that domain must share one authoritative journal and the same keys.
  Gateway fingerprints, approval signatures, aliases and journal entries
  use separately derived HMAC-SHA256 keys. A process with the approval key
  can issue grants. A different key invalidates existing grants. Replacing
  the journal key also breaks verification of prior entries, so plan
  archival and rotation separately.
- A fingerprint covers the policy version and the entire proposal serialized
  as UTF-8 JSON. Object keys are sorted. List order, text and whitespace in
  strings are preserved. Increment the policy version on semantic changes.
  A token authenticates this fingerprint, its version, an issuance and
  expiry time, a random 128-bit nonce and a reviewer alias. It carries no
  payload. Never put it in a URL, model prompt, analytics event or log.
- The lifetime accepts whole seconds from 1 through 300. The clock must be
  trustworthy. The gateway checks the approval window on receipt, inside
  the write transaction and after commit. If the deadline passes during
  commit, the grant is spent. A final denial follows the recorded allow
  and the caller receives no permission. Never dispatch from audit rows.
  Recheck any required deadline at the tool itself. Use the authenticated operator channel to revoke outstanding grants.
- The journal stores identifiers, timestamps, policy and decision metadata,
  a keyed fingerprint and a pseudonymous reviewer tag on approvals. Provide
  opaque agent and session IDs. Values composed only of ASCII letters,
  digits, dots, underscores, colons and hyphens are recorded as supplied.
  Other names are aliased. Pass `private_ids=True` to `Gateway` to alias every agent and session. Unknown tools appear as `unknown`. Keep secrets
  out of all identifiers and protect the journal as sensitive metadata.
- An accepted nonce and its decision share a transaction. Competing requests
  can produce only one successful redemption on an intact journal. A database
  rollback, branch or independent copy can forget a spend. Isolate branch
  keys and use externally protected checkpoints before relying on rollback
  detection. See [storage and Neon setup](neon.md).

## References

- [OWASP transaction authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)
- [Python HMAC verification](https://docs.python.org/3/library/hmac.html#hmac.compare_digest)
- [Python secure random tokens](https://docs.python.org/3/library/secrets.html#generating-tokens)

## Delegating a task

Use `child = run.handoff(agent="Digest", session="run-8", purpose="Draft a summary")`
before forwarding a summary to a second agent. The child keeps the entire
source history at that moment. Its outbox starts empty and approvals remain
bound to the original session. The host assigns a globally unique session
identifier. The snapshot does not subscribe to future reads. Record any
subsequent shared material before either agent sees it.

Pass `routes=frozenset({("chat.post", "#team")})` to restrict a run to one
exact tool and destination. Omitting the argument keeps the parent's scope
or the base policy for a root run. An empty set disables all submissions.
A child can narrow permissions. A route violation raises `PermissionError`
before gateway review or logging. Log host-level rejections separately.
Matching the route still requires the normal policy and approval checks.

## Cancellation

Call `gateway.revoke(snapshot, token, authenticated_operator_id)` through
a trusted control channel. A successful cancellation records a block and
atomically spends the token. A false result can mean an invalid, expired,
already used or previously cancelled grant. Revocation cannot undo a
completed authorization or invalidate other grants for the same proposal.

## Limits across a run family

See [the executable example](../reference_run.py) for two sibling agents
sharing one delivery. Pass a `Limits` instance to the root `Run`. A child
inherits the same ledger and cannot request its own limit values.

| Setting | Accounting |
| --- | --- |
| `max_depth` | Root depth is zero. Set zero to forbid handoffs. |
| `max_sessions` | Includes the root and every successfully created descendant. |
| `max_deliveries` | Includes approved and automatically allowed mock deliveries. |
| `max_bytes` | Counts the UTF-8 bytes of their payloads across all branches. |

Each omitted cap is unlimited. Use `run.usage()` to read reservations. The
host reserves capacity before committing an authorization. A denial or a
review request releases the reservation. An exception during authorization
keeps it charged because the transaction may already have committed.
An exhausted budget raises `PermissionError` before spending a token or
adding a journal entry. Record such host decisions in a separate trusted log.

A host calling `stop_family()` on any member waits for in-flight submissions
and disables new observations, previews, submissions and handoffs across
the family. Earlier outbox entries remain. Outstanding grants still need
separate revocation if another gateway could accept them.

The shared registry rejects duplicate session IDs within a family. It lives
in memory and resets on restart. The host still owns global session uniqueness,
cross-process quotas and isolation. Route all calls through the same broker.
Direct gateway calls do not consult these limits. Family members serialize
during authorization, including database waits.
