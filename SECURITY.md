# Security policy

Latch is a defensive research prototype for synthetic agent actions. The
current default branch receives fixes. Review the [trust boundaries](docs/threat-model.md)
before adapting any component to a real service.

## Reporting a concern

Use **Report a vulnerability** on the repository Security tab if available.
Otherwise open a minimal issue asking the maintainer for a private channel.
Leave technical details out of the public issue. For a private report,
include the commit ID, Python version, affected component, intended decision,
observed decision and the smallest synthetic example that demonstrates it.

Never attach real proposals, audit exports, keys, bearer tokens, environment
files, screenshots of private workspaces or database connection strings.
Reproduce database-specific behavior in a dedicated empty database with
throwaway data. If sensitive information has already been shared, restrict
access and coordinate credential replacement with the system owner.

## What the project tests

- The broker carries all observed inputs across handoffs and limits routes.
- The gateway checks the exact proposal and consumes approvals once.
- The journal detects changed records and checks independently stored anchors.
- The offline viewer checks structure only. It never authenticates a journal.

A person with the signing key can issue grants. A model with direct access
to a real tool can avoid the broker. Neither belongs inside the trusted
boundary described in this repository.
