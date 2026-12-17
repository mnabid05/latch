# Threat model

## Question

Can a trusted host prevent an agent from moving internal data to a partner when untrusted material could have shaped the action, even when no text looks suspicious?

The policy tracks potential influence. It assumes an attacker can control external content and induce arbitrary proposed tool arguments. A recorded dependency persists through summarization, translation and reformatting. No language model is asked to decide whether another model was manipulated.

## Boundaries

1. A trusted application authenticates the operator, agent and session. It authorizes reads and looks up source versions and labels in a protected catalog. The same version ID must always refer to the same content.
2. The broker registers all relevant memory, user content, retrievals and tool responses **before** exposing them to the model. The reference `Run` collects a conservative union within one isolated run. The lower-level policy accepts a more precise graph from a trusted host.
3. The model may propose a tool, destination and payload. The reference broker rejects extra fields. The host supplies purpose, agent, session and dependencies. Never accept a full browser or CLI proposal as proof of its own source labels.
4. The gateway authorizes the resulting snapshot. A separate trusted human interface can issue a short-lived grant for a reviewable snapshot. The model has no access to this interface or the signing key.
5. The tool adapter consumes the exact authorized arguments. Only the mock outbox exists in this project. A production adapter must enforce final routing, membership and downstream idempotency itself.

## What to test

| Failure | Control and test location | Residual risk |
| --- | --- | --- |
| A lower-sensitivity input steers an export | Combine trust and sensitivity independently in [policy tests](../tests/test_policy.py) | An omitted or incorrectly labeled source is invisible |
| A model removes an input or claims a different identity | Three-field argument contract and accumulated reads in [broker tests](../tests/test_broker.py) | The process and source registry must remain trusted |
| A draft, purpose or destination changes after confirmation | Proposal fingerprint and policy-version binding in [gateway tests](../tests/test_gateway.py) | Reviewers can still approve poor decisions |
| Another source is read during review | Rebuild from the run’s current inputs before submitting | Reused session IDs or hidden shared memory break the isolation assumption |
| Two workers redeem the same approval | Serialized writes and unique nonce digests in [storage tests](../tests/test_store.py) | A restored or independently writable database copy may forget a spend after the pinned checkpoint |
| The approval deadline passes during a slow write | Check before the write, inside the transaction and after commit | A separate tool can still delay the operation after authorization |
| A journal row changes, disappears or moves | HMAC chain, sequence checks and a separately trusted checkpoint in [CLI tests](../tests/test_cli.py) | Unanchored tail deletion, a stolen key or journal replacement requires external controls |

## Limits and operating decisions

- **Classification is external.** There is no payload inspection, secret detector or proof that a prompt injection occurred. Trusted content can be wrong. Even helpful public material can force review. To reduce false alarms, rebuild from clean context using only necessary data.
- **Identity is external.** The CLI assumes a trusted terminal operator. The reviewer ID is a label. A real integration needs authentication, permissions and separation of duties. Never give a model arbitrary Python or shell execution in the broker process.
- **Integrity is distinct from secrecy.** Audit metadata includes timestamps, tool names and identifiers. Treat the database and exports as sensitive. Protect the master key separately. Use different keys across independent branches and journals.
- **Availability is limited.** The journal serializes appends and verifies its whole history on each write. This has linear cost per write. A storage outage stops authorization. The prototype has no rate limiter or distributed checkpoint service.
- **Delivery is separate.** A grant permits one accepted redemption on one intact journal. It cannot prove that an external action happened just once. Reconcile uncertain commits and use an idempotent downstream API.
- **Scope is narrow.** Workspace notes are assumed private. The policy does not inspect chat membership, address forwarding, hidden recipients, secondary tool effects or covert channels. Only wire tools whose behavior the broker can constrain.
