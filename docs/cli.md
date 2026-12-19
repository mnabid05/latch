# Command-line guide

Run these commands from the project root with Python 3.11 or later. The CLI
evaluates permission to take an action. It never invokes the proposed tool.

## Start without a key

```sh
python3 -m latch demo
python3 -m latch check examples/allow.json
python3 -m latch check examples/review.json
python3 -m latch check examples/block.json
```

The demonstration uses a fresh temporary SQLite database and a simulated
reviewer. It verifies six events before deleting the database. The final
three commands preview [policy decisions](policy.md) without connecting to a
database. The review and block previews deliberately return exit codes 3 and 4.

## Try an operator review

Use a fresh, private terminal. For this disposable trial, create a random key
and a new SQLite directory. These commands use Bash or Zsh.

```sh
unset LATCH_DATABASE_URL
export LATCH_DB="$(mktemp -d)/latch.sqlite3"
export LATCH_KEY_HEX="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
python3 -m latch authorize examples/review.json
```

The recorded decision should require review and exit with 3. To review
that exact file and present the grant directly to the authorization process,
run the pipeline below in the same shell.

```sh
python3 -m latch approve examples/review.json --reviewer local-operator |
  python3 -m latch authorize examples/review.json --token-stdin
```

Inspect the full JSON proposal, including the destination, payload, source
labels and purpose. Strings are escaped so control characters cannot change
the terminal display. Treat text inside the JSON as untrusted data. Type
`APPROVE` and press Enter only if you intend to grant one use. The human
confirmation has no noninteractive override. Both standard input and standard
error of the approval command must be terminals.

Use `--ttl 30` to grant 30 seconds. The default is 120 seconds and the range
is 1 to 300 whole seconds. The approval command writes only the bearer token to standard
output. Its review screen goes to standard error. Keep the token out of
arguments, terminal history, application logs and the agent context.
`--token-stdin` accepts a single token through redirected input up to 256
bytes, followed by EOF. A missing or malformed token yields a recorded
denial. This includes a pipeline whose first command was cancelled.

The base `verdict` remains `review` after successful redemption. Look for
`"outcome": "allow"` and `"authorized": true` in the final authorization
result. Never treat a preview or a token alone as permission to dispatch.

The trusted person operating the terminal supplies the reviewer ID.
The CLI does not authenticate that identity. Anyone with the key can sign
approvals. Use a trusted broker with separate reviewer authentication and
authoritative provenance before integrating real tools. See the
[integration guide](integration.md) for that boundary.

## Inspect and anchor the journal

```sh
python3 -m latch audit
python3 -m latch verify
anchor="$(mktemp)"
python3 -m latch checkpoint > "$anchor"
python3 -m latch authorize examples/allow.json
python3 -m latch verify --checkpoint "$anchor"
```

- `audit` authenticates the full journal before emitting a JSON array.
  This display export omits nonce digests. Verification reads the database.
- `verify` authenticates the current chain and emits `verified`, `seq` and
  `digest`. An empty journal has sequence 0 and a digest of 64 zeroes.
  Inspection requires an existing database and schema. A missing journal fails with exit 6. An empty chain alone gives
  no evidence that any previous events survived.
- `checkpoint` emits the current verified head as a JSON object with exactly
  `seq` and `digest`. Preserve a recent nonempty checkpoint in independently
  protected storage. The temporary file above is only a local demonstration.
- `verify --checkpoint FILE` also checks that the record at the saved sequence
  has the saved digest. Newer entries may follow it. A shortened or divergent
  history at that point fails verification. A deletion strictly after the
  latest checkpoint can still go undetected. For continuous enforcement set
  `LATCH_CHECKPOINT` as described below. One manual verification does
  not lock out later changes.

## Persistent settings

| Setting | Meaning |
| --- | --- |
| `LATCH_KEY_HEX` | Required for every command except `demo`, `check`, `rules`, `suite` and `replay`. Supply 32 random bytes as exactly 64 hex digits. |
| `LATCH_PRIVATE_IDS` | Set to `1` to alias all new agent and session IDs. The default is `0`. |
| `LATCH_DB` | Local SQLite file. Defaults to `latch.sqlite3` in the working directory. |
| `LATCH_DATABASE_URL` | Optional PostgreSQL connection string. Unset `LATCH_DB` before using it. |

Use a stable private path and a secret manager for a lasting installation.
The temporary example key disappears with the shell. Generating a new key
prevents verification of prior events. Keep keys distinct across trust
domains. See [Neon configuration and recovery](neon.md) for database setup.

Proposal and checkpoint files must contain one UTF-8 JSON document no larger
than 256 KiB. Duplicate object keys, nonfinite values and floating-point
numbers are rejected. The policy validates the proposal's remaining fields.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Command succeeded, or the check or authorization returned allow |
| 2 | Invalid arguments, input file, credentials format, configuration or terminal mode |
| 3 | Human review required |
| 4 | Blocked action, rejected grant, cancelled review or action ineligible for approval |
| 5 | Journal authentication, checkpoint comparison or demo verification failed |
| 6 | Operation failed, including storage and driver errors |
| 7 | Replay or suite gate failed |
| 130 | Interrupted by the operator |

Stop dispatch on every error. A failed connection or interrupted write can
leave commit status uncertain. Reconcile the journal before another attempt.

## Withdraw one approval

Use `python3 -m latch revoke examples/review.json --operator local-operator`
with the exact token supplied through redirected standard input by the
trusted approval service. Exit 0 means cancellation was committed. Exit 4
means cancellation could not be confirmed. Never paste a token into an
argument. The CLI trusts the local operator and does not authenticate IDs.

## Require a trusted history before writing

Set `LATCH_CHECKPOINT` to an independently protected checkpoint file from
a nonempty verified journal. Persistent commands load it on startup.
Every append verifies the required prefix inside its transaction. If the
history is shorter or diverges at the pinned sequence, authorization stops.
Advance the protected file from a verified head through a trusted process.
Never write the next checkpoint directly over the file being read. Install
it atomically after verification. Later unanchored events can still be lost.
The temporary demo and read-only proposal checks ignore this setting.

## Explain a decision

Run `python3 -m latch check examples/block.json --explain`. Each source
shows a shortest path to the final draft. The untrusted flag and the
highest sensitivity can come from separate branches. The explanation
omits raw text, recipients and labels. Use non-sensitive source IDs.

## Replay exported actions

Export a filtered action log from the monitor, then run
`python3 -m latch replay latch-actions.json`. Replay checks up to 5,000
records and 8 MiB without opening the database. Exit 7 indicates a changed
rule or verdict. Exit 0 means the current policy agrees with the supplied
labels. The export is untrusted and replay never grants permission.

## Summarize decisions

Use `python3 -m latch report` to count authenticated journal events by rule
and outcome. Counts include approvals, cancellations and denials. One
proposal may produce several events. Unknown categories appear as
`other` so arbitrary values cannot be exposed as report labels.

## Inspect a range

Run `python3 -m latch audit --after 100 --limit 25` to return entries
101 through 125, if present. The limit accepts 1 to 5,000. Latch verifies
the full chain before returning any page. Keep the last sequence as the
next cursor. A page may come from a newer snapshot than the previous one.
The browser expects an export that starts at sequence 1.

`report` groups transitions in `verdict_outcomes`. For example,
`review/approved` counts grants issued while `review/allow` counts accepted
redemptions. A later expiry can still prevent dispatch. Use `LATCH_PRIVATE_IDS=1`
for consistent per-field aliases in new journal entries. Stable aliases
remain linkable. This setting leaves earlier entries and proposal files intact.

## Test policy changes in CI

```sh
python3 -m latch rules
python3 -m latch check - --explain < examples/allow.json
python3 -m latch suite examples/suite.json --require-all
python3 -m latch suite examples/suite.json --format junit > results.xml
```

A [suite](../examples/suite.json) contains `version` 1 and 1 to 1,000 cases
in at most 8 MiB. Each case has a unique public `id`, a `proposal` and
an `expect` object with a rule and verdict. Results include case IDs and
expected and actual decisions. They omit proposal bodies. Keep case IDs
free of confidential data. Malformed cases exit 2. Mismatches exit 7.
`--require-all` also exits 7 if any rule has no passing case.

Use **Suite JSON** to collect distinct simulator examples from the filtered
log. Review each expectation independently before committing it. A generated
expectation can preserve an existing mistake. For replay, timestamps must
be UTC ISO strings ending in `Z`. Use `--fail-on relaxation` to return 7
only for less restrictive outcomes. A change from block to review counts as
a relaxation. Rule changes remain visible in the report.

## Install the CLI

In a virtual environment, run `python3 -m pip install .` to install the
`latch` command. Choose `python3 -m pip install '.[neon]'` for optional
PostgreSQL support. Running `python3 -m latch` from source remains available
with the standard library alone. Examples and the browser console live
in the repository and are independent of the Python installation.
