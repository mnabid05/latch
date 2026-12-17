# Audit storage and Neon Postgres

The default SQLite file and the optional PostgreSQL adapter implement the same journal. One database represents one Latch installation. Switching backends starts a separate history. Avoid moving an active signing key between independent installations because each history has its own record of spent approvals.

## Connect a development branch

1. In the Neon Console, choose an isolated branch and database for Latch. For a clean trial, start with an empty database. In **Connect**, select the intended role and copy its PostgreSQL URL. Both direct and pooled endpoints work with the adapter's transaction model.
2. In the project directory, install the optional Python dependency in your virtual environment with `python3 -m pip install -r requirements-neon.txt`. The loaded libpq must be 16 or later.
3. Use a secret manager to provide `LATCH_DATABASE_URL` and `LATCH_KEY_HEX` to the CLI or broker process. Use a newly generated random 32-byte key encoded as 64 hex digits. Generate the key once and keep it stable across restarts. Never put either value in the browser, source tree or command history.
4. Bootstrap the table once with a role allowed to create tables in `public`. The following check opens the database, creates the table if absent, and verifies the chain. It does not append events.

```sh
python3 - <<'PY'
import os
from latch.store import Store

journal = Store(os.environ["LATCH_DATABASE_URL"], bytes.fromhex(os.environ["LATCH_KEY_HEX"]))
if not journal.verify():
    raise SystemExit("Verification failed. Stop and check the key and history.")
print("Journal verified.")
PY
```

5. Use a separate, non-owner role for routine operation. Grant only the privileges it needs. The example assumes an existing role named `latch_runtime` with database access. Check inherited permissions too.

```sql
GRANT USAGE ON SCHEMA public TO latch_runtime;
GRANT SELECT, INSERT ON public.latch_audit_v1 TO latch_runtime;
```

6. Set the runtime role's connection URL in `LATCH_DATABASE_URL`, retaining the same key. Run the check again, then run `python3 -m latch verify` from the project folder. A connection or verification error should stop authorization. Do not switch to a new empty journal as a recovery shortcut.

### Transport and transactions

Latch forces `sslmode=verify-full` and `channel_binding=require` on the Psycopg connection, even for a URL copied with a weaker setting. It requires a DNS host and uses the system CA store. If the libpq build cannot find system roots, configure `PGSSLROOTCERT` with the path to a trusted CA bundle.

Neon's pooler assigns server connections per transaction. Every write uses a transaction-scoped PostgreSQL advisory lock, then reads the journal at READ COMMITTED isolation. SQL names the schema explicitly and requires no persistent session settings. All cooperating writers use the same lock. SQLite instead starts a `BEGIN IMMEDIATE` transaction. Both paths authenticate existing records before appending. The nonce digest's unique constraint and the event live in the same row, so a failed insert cannot consume the approval separately.

### Security boundary and recovery

- Each HMAC-SHA256 covers the sequence, previous digest, serialized event and nullable SHA-256 digest of the redemption nonce. A dedicated audit subkey is derived from the master key. The raw nonce and approval token are absent from the journal. Exported display rows omit the nonce digest, so verification requires the underlying journal and key.
- HMAC provides integrity only. Database readers can see stored metadata, including identifiers. Restrict access to the SQLite directory, database roles, replicas and backups. Protect the signing key separately. Anyone holding it can forge events. Losing it prevents verification of existing entries.
- A valid prefix also verifies. Tail deletion, whole-database rollback and old branch restores can erase redemption history. For stronger guarantees, keep a recent trusted sequence and digest outside the database and compare them before resuming writes. The CLI includes `checkpoint` and `verify --checkpoint FILE`. The operator must protect and update that file independently. Isolate restored branches and invalidate outstanding approvals before any cutover.
- Every write verifies the whole journal under the lock. This deliberate O(n) cost targets a small research workload. At higher volume, use authenticated checkpoints, bounded segments and a separately tested retention plan that preserves replay protection.
- The journal records authorization. It cannot atomically commit an external tool's side effect. If a network interruption makes a commit uncertain, reconcile against the journal before taking another action.

## Optional integration test

Set `LATCH_TEST_DATABASE_URL` to a **fresh, disposable PostgreSQL database**. Run `python3 -m unittest tests.test_store.NeonIntegrationTests -v`. The test creates the journal, races three redemptions, and leaves two synthetic records signed with a throwaway key. It refuses to append to an existing nonempty history. Discard the test database afterwards. Without this variable the live test is skipped. The offline suite exercises SQLite persistence, corruption, concurrency, rollback, and the driver's TLS settings via a test double.

## References

- [Neon Python guide](https://neon.com/docs/guides/python)
- [Neon connection security](https://neon.com/docs/connect/connect-securely)
- [Neon transaction pooling](https://neon.com/docs/connect/connection-pooling)
- [PostgreSQL advisory locks](https://www.postgresql.org/docs/current/explicit-locking.html#ADVISORY-LOCKS)
- [Psycopg connection parameters](https://www.psycopg.org/psycopg3/docs/api/connections.html)
