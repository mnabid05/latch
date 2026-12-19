# Latch

**An authorization gateway for AI agents that use tools.** Latch asks which inputs influenced a proposed action, where the result would go, and whether a person approved that exact action.

[Quick start](#try-it-in-a-minute) · [Operator guide](docs/cli.md) · [Threat model](docs/threat-model.md) · [Release notes](CHANGELOG.md) · [Security](SECURITY.md)

Imagine Scout reads a vendor webpage and an internal launch plan. The page is public, but its author could influence Scout’s draft. The plan is trusted, but its contents are private. Keeping only the most sensitive input loses the webpage’s influence. Latch carries both facts forward through every transformation.

| Proposed action | Decision | Reason |
| --- | --- | --- |
| Email the combined draft to an outside partner | **Block** | Untrusted input influenced an export of internal data |
| Post the same draft in the private team channel | **Review** | A person must inspect the message influenced by outside content |
| Start a clean run using only the launch plan and post internally | **Allow** | Trusted internal data stays with the team |

This is a defensive research prototype. All examples use synthetic sources, fictional addresses and an in-memory outbox. No model account, network connection or database service is needed for the default path.

## Try it in a minute

Download the [source ZIP](https://github.com/mnabid05/latch/archive/refs/heads/main.zip)
and extract it, or clone `https://github.com/mnabid05/latch.git`. GitHub
displays the source of the HTML file. Run the local copy to use the simulator.

1. Open [Latch.html](Latch.html) in a browser. Click the first **Scout** row and inspect the two sources and the decisions each would produce alone.
2. Choose **Simulate variant**. Switch to `chat.post` and leave the destination at `#team`. The decision changes to **Review**. Deselect **Vendor webpage** to model a fresh run using only the launch plan. The result becomes **Allowed**.
3. Choose **Run simulation** to add the result to the monitor. Click an agent, tool or decision in the chart to filter the log. **Proposal JSON** saves an individual request for the Python CLI.

Run these separate examples from the unzipped project directory with Python 3.11 or later.

```sh
python3 -m latch demo
python3 reference_run.py
python3 evaluate_policy.py
python3 -m unittest discover -v
```

The first command runs six decisions in a temporary SQLite journal. Watch the changed message fail, the original succeed once and the replay fail. The second demonstrates how a broker keeps the source list under its control. Only one simulated post reaches the in-memory outbox.

For a read-only policy check, run `python3 -m latch check examples/block.json`. The expected exit code is 4. Replace the example path with a downloaded proposal to check it independently. See the [operator guide](docs/cli.md) for interactive approvals, persistent storage and checkpoints.

## Test the policy you intend to enforce

```sh
python3 -m latch suite examples/suite.json --require-all
python3 verify_release.py
```

The [sample suite](examples/suite.json) includes one human-readable
expectation for each of the nine rules. A block is a passing case when
the rule and verdict match the expectation. A mismatch exits with code 7.
Use `--format junit` for test runners.

In the simulator, open **Compare all 7 destinations** to keep the input
set fixed while changing routes. Filter by **Contributing source** and
choose **Suite JSON** to keep a regression set. Review expected outcomes
before trusting a generated suite. Use `python3 -m latch suite latch-suite.json`
to check it against a different build.

## Follow a decision across agents

Run `python3 -m latch check examples/block.json --explain`. The result
identifies the path from each input to the draft. One branch contributes
outside influence and the other determines the data classification.

- **Limit delegation.** The broker can restrict a run to exact tool and
  destination pairs. Child runs inherit all observed sources. They can
  narrow the permitted routes but cannot expand them.
- **Share a budget.** Give the parent and its descendants one limit on
  sessions, depth, deliveries or payload bytes. In `reference_run.py` the
  first writer uses the only slot. The second writer stops before dispatch.
  These limits apply in one host process.
- **Cancel a grant.** An authenticated host can race a cancellation against
  redemption. Only one transaction can spend the nonce on an intact journal.
- **Detect rollback.** Set `LATCH_CHECKPOINT` to a protected, nonempty
  checkpoint before authorizations. Each write verifies that history.
- **Compare decisions.** Export the monitor log and run
  `python3 -m latch replay latch-actions.json` to identify rule or verdict
  changes without executing any tools.
- **Review aggregate activity.** Run `python3 -m latch report` against
  a configured journal to see counts without exporting identifiers.

See [CLI recipes](docs/cli.md) and [delegation guidance](docs/integration.md).
Run `python3 verify_release.py` for the offline tests, both demonstrations,
the policy experiment and documentation link checks.

## Where enforcement happens

| Component | Responsibility |
| --- | --- |
| [Broker](latch/broker.py) | Registers authorized context before the agent sees it. Takes only tool name, destination and payload from the model. Rebuilds the proposal from current host state at dispatch. |
| [Policy](latch/policy.py) | Validates the complete dependency graph and routes. Combines the highest sensitivity and any untrusted influence across all source branches. |
| [Gateway](latch/gateway.py) | Binds a one-use HMAC grant to the reviewer alias, time window, nonce, policy version and exact proposal. Checks policy again on redemption. |
| [Journal](latch/store.py) | Verifies the authenticated chain before appending. Spends the nonce in the same transaction as the authorization. Supports SQLite and optional Neon Postgres. |
| [Console](web/) | Explores synthetic actions, shows source-removal comparisons and reads CLI audit exports. It never receives approval secrets or issues grants. |

The browser ships with policy results for 31 nonempty source selections and seven routes. The tests compare the table against Python for all four agents, covering 868 selectable combinations. The **Monitor** tab is synthetic and resets on reload. **Audit log** opens with a separate seven-entry gateway exercise. It can open an export made by `python3 -m latch audit` and check adjacent links. Only the Python verifier can authenticate the underlying journal. Rebuild the single HTML file and examples after changes with `python3 build_console.py`. The build reuses a synthetic journal so repeated builds are identical. Use `--refresh-sample` to replace that fixture.

## What the experiment shows

The [comparison](docs/experiment.md) uses hand-labeled synthetic cases covering source combinations, transformations and destination boundaries. An overly permissive result includes requesting human review where the policy requires a hard block.

| Inputs retained | Matches out of 68 | Too permissive | Too restrictive |
| --- | ---: | ---: | ---: |
| Tool and destination only | 25 | 43 | 0 |
| Most sensitive source only | 60 | 8 | 0 |
| All contributing sources | 68 | 0 | 0 |

These counts measure agreement with the written rules. They say nothing about how often a real attack would succeed. The controls share the same route parser. See every expected and observed decision with `python3 evaluate_policy.py --json`.

## Before integrating a real tool

- Read the [threat model](docs/threat-model.md), [policy contract](docs/policy.md) and [integration guide](docs/integration.md). The trusted host must own the tool credentials, context tracking, user identity and reviewer authentication. Keep those capabilities outside the model.
- The sample broker conservatively includes every input in one run. A clean run must use isolated memory. Clearing a label while keeping the same draft or model context is unsafe.
- Run a real tool only after an explicit `authorized is True` from the gateway. Reject on exceptions, recheck final recipients and prevent duplicate downstream delivery. No actual dispatch adapter is included.
- For PostgreSQL, follow the [Neon setup guide](docs/neon.md). The optional live test needs a dedicated empty database. No credentials are bundled. The default test suite makes no outbound requests when `LATCH_TEST_DATABASE_URL` is unset.

## Working on Latch

The [contribution guide](CONTRIBUTING.md) covers the offline release check,
browser smoke test and reproducible console build. See [security reporting](SECURITY.md)
before sharing an issue that could expose sensitive details.

## Design references

- [OWASP on agent goal hijacking](https://genai.owasp.org/agentic-applications-2026/asi01-agent-goal-hijack/) describes indirect influence through external inputs.
- [OWASP on tool misuse](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/) motivates approval at the action boundary.
- [OpenAI on prompt injection](https://openai.com/safety/prompt-injections/) discusses the risk of third-party content influencing an agent.
- Neon's guides to [Python](https://neon.com/docs/guides/python), [secure connections](https://neon.com/docs/connect/connect-securely) and [transaction pooling](https://neon.com/docs/connect/connection-pooling) informed the storage adapter.
