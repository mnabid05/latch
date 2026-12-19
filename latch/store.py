"""Authenticated event journal and atomic approval redemption for Latch."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from contextlib import closing, contextmanager


class ReplayError(Exception):
    """This approval has already been redeemed."""


class ApprovalTimeout(Exception):
    """A grant became invalid while waiting for the journal."""


class IntegrityError(Exception):
    """The persisted journal could not be authenticated with the supplied key."""


_GENESIS = "0" * 64


def _encode(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _postgres(location: str):
    try:
        import psycopg
    except ImportError:
        raise RuntimeError("Install requirements-neon.txt to use PostgreSQL.") from None
    if psycopg.pq.version() < 160000:
        raise RuntimeError("Use libpq 16 or later for system certificate verification.")
    # Require TCP. libpq ignores sslmode for Unix-domain sockets.
    try:
        params = psycopg.conninfo.conninfo_to_dict(location)
    except psycopg.ProgrammingError:
        raise ValueError("Invalid PostgreSQL URL.") from None
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", params.get("host", "")):
        raise ValueError("Use a single PostgreSQL DNS hostname.")
    # Keyword arguments override the transport settings in a copied Neon URL.
    return psycopg.connect(
        location,
        sslmode="verify-full",
        sslrootcert=os.getenv("PGSSLROOTCERT") or "system",
        gssencmode="disable",
        channel_binding="require",
        connect_timeout=15,
        prepare_threshold=None,
    )


def validate_checkpoint(value, *, allow_empty=False):
    """Copy trusted checkpoint data, rejecting booleans and ambiguous empty heads."""
    if (type(value) is not dict or set(value) != {"seq", "digest"}
            or type(value["seq"]) is not int or not 0 <= value["seq"] < 2**63
            or type(value["digest"]) is not str
            or not re.fullmatch("[0-9a-f]{64}", value["digest"])
            or (value["seq"] == 0 and (not allow_empty or value["digest"] != _GENESIS))):
        raise ValueError("Invalid trusted checkpoint.")
    return value.copy()


class Store:
    """One journal per SQLite file or PostgreSQL database, shared across instances.

    Only pass non-sensitive JSON metadata. The HMAC protects integrity, not secrecy.
    Each operation opens its own connection. Writers serialize verification and
    insertion in one transaction, with the nonce committed in that same row.
    """

    def __init__(self, location: str, key: bytes, *, checkpoint: dict | None = None,
                 initialize: bool = True):
        self._anchor = None
        if checkpoint is not None:
            checkpoint = validate_checkpoint(checkpoint)
            self._anchor = (checkpoint["seq"], checkpoint["digest"])
        if not isinstance(key, bytes) or len(key) < 32:
            raise ValueError("Supply at least 32 bytes of secret key material.")
        self._key = hmac.digest(key, b"latch/audit/v1", "sha256")
        self._location = os.fspath(location)
        if type(self._location) is not str or not self._location.strip():
            raise ValueError("Use a nonblank journal location.")
        self._pg = self._location.startswith(("postgres://", "postgresql://"))
        if not self._pg and (self._location == ":memory:" or self._location.lower().startswith("file:") or "://" in self._location):
            raise ValueError("Use a persistent SQLite path or PostgreSQL URL.")
        if not self._pg:
            # A worker changing directories must never reset the replay ledger.
            self._location = str(Path(self._location).absolute())
        self._table = "public.latch_audit_v1" if self._pg else "latch_audit_v1"
        self._initialize = initialize
        if not initialize:
            # Never create a database or a table during inspection.
            return
        with self._transaction(write=True) as db:
            # An owner can bootstrap once, then a SELECT + INSERT role can run.
            if self._pg and db.execute(
                "SELECT pg_catalog.to_regclass('public.latch_audit_v1') IS NOT NULL"
            ).fetchone()[0]:
                return
            db.execute(f"""
                CREATE TABLE IF NOT EXISTS {self._table} (
                    seq BIGINT PRIMARY KEY NOT NULL CHECK (seq > 0),
                    body TEXT NOT NULL,
                    previous TEXT NOT NULL,
                    digest TEXT NOT NULL,
                    nonce_digest TEXT UNIQUE
                )
            """)

    @contextmanager
    def _transaction(self, *, write: bool = False):
        if self._pg:
            with _postgres(self._location) as db:
                if write:
                    # The next SELECT must see earlier writers after waiting for
                    # the lock. READ COMMITTED takes a fresh snapshot per statement.
                    db.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
                    db.execute("SET LOCAL lock_timeout = '15s'")
                    db.execute("SELECT pg_catalog.pg_advisory_xact_lock(1279349832, 1)")
                yield db
        else:
            location = self._location
            if not self._initialize:
                mode = "rw" if write else "ro"
                location = Path(location).absolute().as_uri() + "?mode=" + mode
            with closing(sqlite3.connect(location, timeout=15, uri=not self._initialize)) as db, db:
                # Keep malformed TEXT distinguishable from a database outage.
                db.text_factory = lambda data: data.decode("utf-8", "surrogateescape")
                db.execute("PRAGMA trusted_schema = OFF")
                if write:
                    db.execute("PRAGMA synchronous = FULL")
                    db.execute("BEGIN IMMEDIATE")
                yield db

    def _sign(self, seq: int, previous: str, body: str, spent: str | None) -> str:
        message = _encode([seq, previous, body, spent]).encode("ascii")
        return hmac.digest(self._key, message, "sha256").hex()

    def _verified_rows(self, db):
        anchored = self._anchor is None
        previous = _GENESIS
        rows = db.execute(
            f"SELECT seq, body, previous, digest, nonce_digest FROM {self._table} ORDER BY seq"
        )
        for expected, (seq, body, link, digest, spent) in enumerate(rows, 1):
            if (
                type(seq) is not int or seq != expected or link != previous
                or not isinstance(body, str) or not body.isascii()
                or (spent is not None and not isinstance(spent, str))
                or not isinstance(digest, str) or not digest.isascii()
                or not hmac.compare_digest(digest, self._sign(seq, previous, body, spent))
            ):
                raise IntegrityError(f"Journal verification failed at record {expected}.")
            if self._anchor and seq == self._anchor[0]:
                if not hmac.compare_digest(digest, self._anchor[1]):
                    raise IntegrityError("Journal diverges from trusted checkpoint.")
                anchored = True
            yield seq, body, previous, digest, spent
            previous = digest
        if not anchored:
            raise IntegrityError("Journal ends before trusted checkpoint.")

    def append(self, event: dict, *, nonce: str | None = None,
               valid_ns: tuple[int, int] | None = None) -> dict:
        if not isinstance(event, dict):
            raise ValueError("Event must be a JSON object.")
        try:
            body = _encode(event)
            if len(body) > 65536:
                raise ValueError("Oversized event")
            snapshot = json.loads(body)
        except (TypeError, RecursionError, ValueError):
            raise ValueError("Expected a JSON event within 64 KiB encoded.") from None
        if snapshot != event:
            raise ValueError("Use JSON types and string keys only.")
        if nonce is not None and (type(nonce) is not str or not 1 <= len(nonce) <= 256):
            raise ValueError("A redemption nonce must be a nonempty string.")
        if valid_ns is not None and (
            type(valid_ns) is not tuple or len(valid_ns) != 2
            or any(type(n) is not int for n in valid_ns)
            or not 0 <= valid_ns[0] < valid_ns[1]
        ):
            raise ValueError("Expected an increasing nanosecond interval.")
        spent = hashlib.sha256(nonce.encode("utf-8")).hexdigest() if nonce else None
        seq, previous = 0, _GENESIS
        replay = False
        with self._transaction(write=True) as db:
            for seq, _, _, previous, prior_spent in self._verified_rows(db):
                if spent is not None and spent == prior_spent:
                    replay = True
            if replay:
                raise ReplayError("Approval already redeemed.")
            seq += 1
            digest = self._sign(seq, previous, body, spent)
            placeholders = "%s, %s, %s, %s, %s" if self._pg else "?, ?, ?, ?, ?"
            insert = db.execute(
                f"INSERT INTO {self._table} (seq, body, previous, digest, nonce_digest) "
                f"VALUES ({placeholders})",
                (seq, body, previous, digest, spent),
            )
            if insert.rowcount != 1:
                raise IntegrityError("Journal did not accept exactly one event.")
            written = db.execute(
                f"SELECT seq, body, previous, digest, nonce_digest FROM {self._table} "
                "ORDER BY seq DESC LIMIT 1"
            ).fetchone()
            if written != (seq, body, previous, digest, spent):
                raise IntegrityError("Journal did not retain the expected record.")
            # Recheck inside the transaction after any connection, lock, chain
            # verification and INSERT delays. An invalid grant rolls back.
            if valid_ns is not None and not valid_ns[0] <= time.time_ns() < valid_ns[1]:
                raise ApprovalTimeout("Grant expired during authorization.")
        return {"seq": seq, "event": snapshot, "previous": previous, "digest": digest}

    def read(self, *, after: int = 0, limit: int | None = None) -> list[dict]:
        """Verify every record, retaining only the requested range."""
        if (type(after) is not int or after < 0 or
                (limit is not None and (type(limit) is not int or not 1 <= limit <= 5000))):
            raise ValueError("Invalid journal window.")
        with self._transaction() as db:
            return [
                {"seq": seq, "event": json.loads(body), "previous": link, "digest": digest}
                for seq, body, link, digest, _ in self._verified_rows(db)
                if seq > after and (limit is None or seq <= after + limit)
            ]

    def report(self) -> dict:
        """Publish aggregate counts only after authenticating the final record."""
        from .report import summarize

        with self._transaction() as db:
            return summarize({"event": json.loads(body)}
                             for _, body, _, _, _ in self._verified_rows(db))

    def head(self, checkpoint: dict | None = None) -> dict:
        """Authenticate the entire journal without retaining the event bodies."""
        if checkpoint is not None:
            checkpoint = validate_checkpoint(checkpoint, allow_empty=True)
        seq, digest = 0, _GENESIS
        matched = checkpoint is None or checkpoint == {"seq": 0, "digest": _GENESIS}
        with self._transaction() as db:
            for seq, _, _, digest, _ in self._verified_rows(db):
                if checkpoint is not None and checkpoint["seq"] == seq:
                    matched = hmac.compare_digest(checkpoint["digest"], digest)
        if not matched:
            raise IntegrityError("Journal does not contain the trusted checkpoint.")
        return {"seq": seq, "digest": digest}

    def verify(self) -> bool:
        """Return False on a chain mismatch. Connection failures still propagate."""
        try:
            with self._transaction() as db:
                for _ in self._verified_rows(db):
                    pass
            return True
        except IntegrityError:
            return False
