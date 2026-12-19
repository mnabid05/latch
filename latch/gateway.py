"""Action-bound, one-use human authorization. This module never invokes tools."""

from copy import deepcopy
from datetime import datetime, timezone
import hmac
import json
import re
import secrets
import time

from .policy import evaluate
from .store import ApprovalTimeout, ReplayError, Store


_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_TOKEN = re.compile(
    r"v1\.([0-9]{1,20})\.([0-9]{1,20})\.([0-9a-f]{32})\.([0-9a-f]{24})\.([0-9a-f]{64})"
)
_SECOND = 1_000_000_000
_MAX_TTL = 300
_REJECTED = "Approval is invalid, expired, revoked, or already used."


def _mac(key: bytes, data: str) -> str:
    return hmac.digest(key, data.encode("utf-8"), "sha256").hex()


class Gateway:
    """Use only in the trusted broker. Expose approve to authenticated reviewers only."""

    def __init__(self, store: Store, key: bytes, *, private_ids: bool = False):
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("Gateway requires at least 32 bytes of secret key material.")
        if type(private_ids) is not bool:
            raise ValueError("private_ids must be a boolean.")
        self._private_ids = private_ids
        self._store = store
        self._fingerprints = hmac.digest(key, b"latch/v1/proposal", "sha256")
        self._approvals = hmac.digest(key, b"latch/v1/approval", "sha256")
        self._aliases = hmac.digest(key, b"latch/v1/alias", "sha256")

    def _inspect(self, proposal: dict) -> tuple[dict, dict]:
        # Keep evaluation, signing and audit metadata on one private snapshot.
        try:
            snapshot = deepcopy(proposal)
        except RecursionError as exc:
            raise ValueError("Proposal nesting is too deep.") from exc
        decision = evaluate(snapshot)
        canonical = json.dumps(
            [decision["policy_version"], snapshot],
            sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
        )
        return snapshot, {**decision, "fingerprint": _mac(self._fingerprints, canonical)}

    def check(self, proposal: dict) -> dict:
        """Read-only preview. A preview is never permission to dispatch."""
        return self._inspect(proposal)[1]

    def _alias(self, field: str, value: str) -> str:
        return _mac(self._aliases, field + "\0" + value)[:24]

    def _record(self, proposal: dict, decision: dict, outcome: str, message: str,
                nonce: str | None = None, valid_ns: tuple[int, int] | None = None) -> int:
        def identifier(field: str) -> str:
            value = proposal[field]
            if self._private_ids or not _ID.fullmatch(value):
                return "id-" + self._alias(field, value)
            return value

        event = {
            "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "agent": identifier("agent"),
            "session": identifier("session"),
            "tool": "unknown" if decision["rule"] == "TOOL-01" else proposal["tool"],
            "fingerprint": decision["fingerprint"],
            "rule": decision["rule"],
            "verdict": decision["verdict"],
            "outcome": outcome,
            "message": message,
        }
        return self._store.append(event, nonce=nonce, valid_ns=valid_ns)["seq"]

    def approve(self, proposal: dict, reviewer: str, ttl: int = 120) -> str:
        """Issue only after a trusted human has reviewed this exact proposal."""
        snapshot, decision = self._inspect(proposal)
        if decision["verdict"] != "review":
            raise ValueError("Only actions awaiting review can receive approval.")
        if type(ttl) is not int or not 1 <= ttl <= _MAX_TTL:
            raise ValueError(f"Approval lifetime must be 1 to {_MAX_TTL} whole seconds.")
        if (not isinstance(reviewer, str) or not 1 <= len(reviewer) <= 128
                or not reviewer.isprintable() or not reviewer.strip()):
            raise ValueError("A valid authenticated reviewer identifier is required.")
        tag = self._alias("reviewer", reviewer)
        start = time.time_ns()
        body = f"v1.{start}.{start + ttl * _SECOND}.{secrets.token_hex(16)}.{tag}"
        signature = _mac(self._approvals, body + "." + decision["fingerprint"])
        self._record(snapshot, decision, "approved", f"Reviewer {tag} granted one use for {ttl}s.")
        return f"{body}.{signature}"

    def _verify(self, token: str, fingerprint: str) -> tuple[str, str, tuple[int, int]] | None:
        # Parse a bounded grammar. The full proposal and reviewer name never
        # travel in the token. Recompute the fingerprint on every redemption.
        match = _TOKEN.fullmatch(token) if type(token) is str else None
        if match is None:
            return None
        start, end, nonce, tag, supplied = match.groups()
        expected = _mac(self._approvals, token.rsplit(".", 1)[0] + "." + fingerprint)
        if not hmac.compare_digest(expected, supplied):
            return None
        if not int(start) <= time.time_ns() < int(end):
            return None
        return nonce, tag, (int(start), int(end))

    def revoke(self, proposal: dict, token: str, operator: str) -> dict:
        """Consume an outstanding exact-action grant without authorizing a tool."""
        if (type(operator) is not str or not 1 <= len(operator) <= 128
                or not operator.isprintable() or not operator.strip()):
            raise ValueError("A valid authenticated operator identifier is required.")
        snapshot, decision = self._inspect(proposal)
        grant = self._verify(token, decision["fingerprint"]) if decision["verdict"] == "review" else None
        if grant is None:
            return {"revoked": False, "authorized": False}
        nonce, _, window = grant
        actor = self._alias("reviewer", operator)
        try:
            seq = self._record(snapshot, decision, "block",
                               f"Operator {actor} revoked a one-use approval.", nonce, window)
        except (ReplayError, ApprovalTimeout):
            return {"revoked": False, "authorized": False}
        return {"revoked": True, "authorized": False, "seq": seq}

    def authorize(self, proposal: dict, token: str | None = None) -> dict:
        """Re-evaluate, then commit the decision before returning permission.

        Invalid proposals and storage errors propagate. Callers must stop on
        every exception and dispatch only for an explicit authorized=True.
        """
        snapshot, decision = self._inspect(proposal)
        outcome = decision["verdict"]
        message = decision["reason"]
        nonce = valid_ns = None
        if token is not None:
            grant = self._verify(token, decision["fingerprint"]) if outcome == "review" else None
            if grant is None:
                outcome, message = "block", _REJECTED
            else:
                nonce, tag, valid_ns = grant
                outcome, message = "allow", f"One-use approval verified for reviewer {tag}."
        try:
            seq = self._record(snapshot, decision, outcome, message, nonce, valid_ns)
            # A slow commit may complete after expiry. The spent grant stays
            # spent. Record a final denial and never return dispatch permission.
            if valid_ns is not None and not valid_ns[0] <= time.time_ns() < valid_ns[1]:
                raise ApprovalTimeout("Grant expired while committing.")
        except (ReplayError, ApprovalTimeout):
            if nonce is None:
                raise
            # A racing redemption or expired grant receives a denial.
            outcome, message = "block", _REJECTED
            seq = self._record(snapshot, decision, outcome, message)
        return {
            **decision, "authorized": outcome == "allow", "outcome": outcome,
            "message": message, "seq": seq,
        }
