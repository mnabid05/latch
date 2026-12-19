# Release notes

## 0.3.0

The gateway retains the 1.0.0 decision matrix. No change to the journal
schema or grant format is required. Run `python3 -m latch --version` to
see the package and decision policy versions separately.

### Check before upgrading

- Inspection commands require an existing database. A typo in a path now
  returns exit 6. Use a normal write to initialize a new SQLite installation.
- Tool and destination strings are capped at 1,024 UTF-8 bytes each. New
  journal events are capped at 64 KiB in their encoded form.
- Session IDs must be unique across an entire delegation family. Old
  applications that reuse sibling IDs must issue distinct IDs.
- Replay expects UTC timestamps ending in `Z`. The bundled monitor exports
  these directly. JSON numeric inputs must be signed 64-bit integers.

### New controls

- [Shared limits and stop controls](docs/integration.md) apply across a run family.
- [Policy suites and reports](docs/cli.md) support reviewable expectations,
  JUnit output, relaxation checks and paged journal reads.
- The console compares routes, filters by input, exports regression cases
  and shows all audit events sharing one proposal fingerprint.

## 0.2.0

Introduced scoped handoffs, grant cancellation, trusted journal anchors,
provenance explanations, replay and the packaged CLI.
