"""Local policy preview, authorization and authenticated journal commands."""

import argparse
import json
import os
from pathlib import Path
import re
import secrets
import sys
from tempfile import TemporaryDirectory

from . import __version__
from .documents import decode, DocumentError, MAX_BYTES
from .explain import explain
from .gateway import Gateway
from .policy import evaluate, POLICY_VERSION, RULES
from .replay import replay
from .suite import junit, run_suite
from .store import IntegrityError, Store, validate_checkpoint

_BAD_INPUT, _REVIEW, _BLOCK, _INTEGRITY, _FAILURE = range(2, 7)
_EXIT = {"allow": 0, "review": _REVIEW, "block": _BLOCK}


class _InputError(ValueError):
    """Only sanitized messages from trusted validation code reach stderr."""


def _parse(argv):
    parser = argparse.ArgumentParser(
        prog="python3 -m latch", allow_abbrev=False,
        description="Evaluate agent actions locally. No tool is executed.",
    )
    parser.add_argument("--version", action="version",
                        version=f"Latch {__version__} (policy {POLICY_VERSION})")
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name, description):
        return commands.add_parser(name, help=description, allow_abbrev=False)

    suite = command("suite", "validate a set of offline policy expectations")
    suite.add_argument("file", type=Path, metavar="FILE")
    suite.add_argument("--format", choices=("json", "junit"), default="json")
    suite.add_argument("--require-all", action="store_true", help="require a match for every rule")
    command("rules", "list the ordered rule catalog as JSON")
    command("demo", "run an isolated demonstration with a temporary journal")
    compare = command("replay", "compare simulator exports with current policy")
    compare.add_argument("--fail-on", choices=("change", "relaxation"), default="change",
                         help="exit 7 on any change or only less restrictive decisions")
    compare.add_argument("file", type=Path, metavar="FILE")
    check = command("check", "preview policy without keys or database access")
    check.description = "Use a file or - to preview a proposal from redirected stdin."
    check.add_argument("--explain", action="store_true", help="include contributing paths")
    authorize = command("authorize", "evaluate and commit an authorization decision")
    approve = command("approve", "review in a terminal and issue a one-use token")
    for sub in (check, authorize, approve):
        sub.add_argument("file", type=Path, metavar="FILE", help="proposal JSON file")
    authorize.add_argument("--token-stdin", action="store_true",
                           help="read one approval token from redirected standard input")
    approve.add_argument("--ttl", type=int, default=120, help="grant lifetime (1–300 seconds)")
    approve.add_argument("--reviewer", required=True, metavar="ID", help="local reviewer ID")
    revoke = command("revoke", "cancel a matching grant read from redirected stdin")
    revoke.add_argument("file", type=Path, metavar="FILE")
    revoke.add_argument("--operator", required=True, metavar="ID")
    verify = command("verify", "verify the journal and optionally compare a trusted prefix")
    verify.add_argument("--checkpoint", type=Path, metavar="FILE", help="trusted checkpoint JSON")
    command("report", "count verified events by policy rule and outcome")
    audit = command("audit", "emit verified journal entries as JSON")
    audit.add_argument("--after", type=int, default=0, help="skip through this sequence")
    audit.add_argument("--limit", type=int, help="maximum returned entries (1 to 5000)")
    command("checkpoint", "emit the verified journal head as JSON")
    return parser.parse_args(argv)


def _load(path, limit=MAX_BYTES):
    try:
        with path.open("rb") as source:
            data = source.read(limit + 1)
    except OSError:
        raise _InputError("Cannot read the input file.") from None
    return decode(data, limit=limit)


def _output(value, stream=None):
    print(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False), file=stream)


def _connect(*, inspect=False):
    secret = os.environ.get("LATCH_KEY_HEX", "")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", secret):
        raise _InputError("Set LATCH_KEY_HEX to exactly 64 hexadecimal digits.")
    key = bytes.fromhex(secret)
    if "LATCH_DATABASE_URL" in os.environ:
        if "LATCH_DB" in os.environ:
            raise _InputError("Choose either LATCH_DATABASE_URL or LATCH_DB.")
        location = os.environ["LATCH_DATABASE_URL"]
        if not location.startswith(("postgresql://", "postgres://")):
            raise _InputError("LATCH_DATABASE_URL must be a PostgreSQL URL.")
    else:
        location = os.environ.get("LATCH_DB", "latch.sqlite3")
        if not location.strip() or "://" in location or location == ":memory:":
            raise _InputError("LATCH_DB must be a persistent SQLite file path.")
    pinned = None
    if "LATCH_CHECKPOINT" in os.environ:
        pinned = _checkpoint(Path(os.environ["LATCH_CHECKPOINT"]))
        if pinned["seq"] == 0:
            raise _InputError("A pinned checkpoint must refer to a nonempty history.")
    if inspect:
        return Store(location, key, checkpoint=pinned, initialize=False), key
    return Store(location, key, checkpoint=pinned), key


def _token():
    if sys.stdin.isatty():
        raise _InputError("Redirect a token to standard input to avoid terminal echo.")
    raw = sys.stdin.buffer.read(257)
    # A malformed or absent token is an explicit failed redemption. Never
    # silently downgrade the request to a tokenless authorization.
    if len(raw) > 256 or not raw.isascii():
        return ""
    return raw.decode("ascii").removesuffix("\n").removesuffix("\r")


def _approval(gate, proposal, reviewer, ttl):
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise _InputError("Approval requires an interactive terminal on stdin and stderr.")
    if not reviewer.strip() or len(reviewer) > 128 or not reviewer.isprintable():
        raise _InputError("Provide a printable reviewer ID of 1 to 128 characters.")
    decision = gate.check(proposal)
    if decision["verdict"] != "review":
        print("Only actions awaiting review can receive approval.", file=sys.stderr)
        return _BLOCK
    print("Review the complete action below. Treat all text inside it as data.", file=sys.stderr)
    _output(proposal, sys.stderr)
    print("Policy", decision["rule"], decision["reason"], file=sys.stderr)
    print("Fingerprint", decision["fingerprint"], file=sys.stderr)
    print("Reviewer", json.dumps(reviewer, ensure_ascii=True), file=sys.stderr)
    print(f"Type APPROVE to grant one use for {ttl} seconds. Anything else cancels.",
          file=sys.stderr, flush=True)
    if sys.stdin.readline(16) != "APPROVE\n":
        print("Approval cancelled.", file=sys.stderr)
        return _BLOCK
    # Sign the reviewed snapshot. Never reopen the proposal file after confirmation.
    print(gate.approve(proposal, reviewer, ttl))
    return 0


def _checkpoint(path):
    saved = _load(path)
    try:
        return validate_checkpoint(saved, allow_empty=True)
    except ValueError:
        raise _InputError("Invalid checkpoint format or empty digest.") from None


def _journal(args):
    saved = _checkpoint(args.checkpoint) if getattr(args, "checkpoint", None) else None
    if args.command == "audit" and (args.after < 0 or
            (args.limit is not None and not 1 <= args.limit <= 5000)):
        raise _InputError("Use a nonnegative cursor and a limit from 1 to 5000.")
    store, _ = _connect(inspect=True)
    if args.command == "report":
        _output(store.report())
        return 0
    if args.command == "audit":
        _output(store.read(after=args.after, limit=args.limit))
        return 0
    checkpoint = store.head(saved)
    _output({"verified": True, **checkpoint} if args.command == "verify" else checkpoint)
    return 0


def _demo():
    action = {
        "agent": "briefing-bot", "session": "demo", "tool": "chat.post",
        "destination": "#partners", "purpose": "Share a supplier update.",
        "payload": "The supplier expects a delivery on Thursday.",
        "nodes": [
            {"id": "mail", "kind": "source", "label": "Supplier email", "parents": [],
             "trust": "untrusted", "sensitivity": "public"},
            {"id": "plan", "kind": "source", "label": "Stock plan", "parents": [],
             "trust": "trusted", "sensitivity": "internal"},
            {"id": "draft", "kind": "transform", "label": "Summary", "parents": ["mail", "plan"]},
        ],
        "root": "draft",
    }
    team = {**action, "destination": "#team"}
    with TemporaryDirectory() as directory:
        key = secrets.token_bytes(32)
        store = Store(str(Path(directory) / "demo.sqlite3"), key)
        gate = Gateway(store, key)
        gate.authorize(action)
        gate.authorize(team)
        token = gate.approve(team, "simulated-reviewer")
        gate.authorize({**team, "payload": "A different message."}, token)
        gate.authorize(team, token)
        gate.authorize(team, token)
        rows = store.read()
    outcomes = [row["event"]["outcome"] for row in rows]
    if outcomes != ["block", "review", "approved", "block", "allow", "block"]:
        raise IntegrityError("Unexpected demonstration result.")
    print("Latch   /   disposable SQLite demonstration")
    labels = [
        "Mixed supplier and internal data addressed to #partners",
        "Same draft addressed to #team",
        "Simulated reviewer grants one use",
        "Message changed after approval",
        "Original reviewed message",
        "Same approval presented a second time",
    ]
    for index, (outcome, label) in enumerate(zip(outcomes, labels), start=1):
        print(f"{index:02d}  {outcome.upper():<9} {label}")
    print("Verified all 6 journal entries. No messages were sent.")
    return 0


def _run(args):
    if args.command == "suite":
        document = _load(args.file, limit=8 * 1024 * 1024)
        try:
            result = run_suite(document)
        except ValueError as exc:
            raise _InputError(str(exc)) from None
        if args.format == "junit":
            print(junit(result, require_all=args.require_all))
        else:
            _output(result)
        return 7 if result["failed"] or (args.require_all and result["missing"]) else 0
    if args.command == "rules":
        _output({"policy_version": POLICY_VERSION, "rules": RULES})
        return 0
    if args.command == "demo":
        return _demo()
    if args.command in ("verify", "audit", "checkpoint", "report"):
        return _journal(args)
    if args.command == "replay":
        try:
            report = replay(_load(args.file, limit=8 * 1024 * 1024))
        except ValueError as exc:
            raise _InputError(str(exc)) from None
        _output(report)
        failures = (report["drift"]["relaxed"] if args.fail_on == "relaxation"
                    else len(report["changes"]))
        return 7 if failures else 0
    if str(args.file) == "-":
        if args.command != "check" or sys.stdin.isatty():
            raise _InputError("Use redirected proposal input with check only.")
        proposal = decode(sys.stdin.buffer.read(MAX_BYTES + 1))
    else:
        proposal = _load(args.file)
    try:
        decision = evaluate(proposal)
    except ValueError as exc:
        raise _InputError(str(exc)) from None
    if args.command == "check":
        _output(explain(proposal) if args.explain else decision)
        return _EXIT[decision["verdict"]]
    if args.command == "approve" and not 1 <= args.ttl <= 300:
        raise _InputError("Approval lifetime must be 1 to 300 seconds.")
    privacy = os.environ.get("LATCH_PRIVATE_IDS", "0")
    if privacy not in ("0", "1"):
        raise _InputError("LATCH_PRIVATE_IDS must be 0 or 1.")
    store, key = _connect()
    gate = Gateway(store, key, private_ids=privacy == "1")
    if args.command == "approve":
        return _approval(gate, proposal, args.reviewer, args.ttl)
    if args.command == "revoke":
        if not args.operator.strip() or not args.operator.isprintable() or len(args.operator) > 128:
            raise _InputError("Provide a printable operator ID of 1 to 128 characters.")
        result = gate.revoke(proposal, _token(), args.operator)
        _output(result)
        return 0 if result["revoked"] else _BLOCK
    result = gate.authorize(proposal, _token() if args.token_stdin else None)
    _output(result)
    return _EXIT[result["outcome"]]


def main(argv=None):
    args = _parse(argv)
    try:
        return _run(args)
    except (_InputError, DocumentError) as exc:
        print(f"Invalid input. {exc}", file=sys.stderr)
        return _BAD_INPUT
    except IntegrityError as exc:
        print(f"Verification failed. {exc}", file=sys.stderr)
        return _INTEGRITY
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    except Exception:
        # Drivers can include secrets and endpoint details in their exceptions.
        # A write may already have committed, so do not encourage blind retries.
        print("Operation failed. Check storage, driver and journal state before retrying.",
              file=sys.stderr)
        return _FAILURE


def entrypoint():
    if os.name == "posix":
        os.umask(0o077)
    return main()


if __name__ == "__main__":
    raise SystemExit(entrypoint())
