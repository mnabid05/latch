# Latch policy 1.0.0

The decision depends on what informed an action and where the data would go.
For example, a public web page can influence a summary of a private file.
Combining those inputs produces an **untrusted, internal** message. Posting it
to the team requires review. Posting it to partners is blocked.

## Trust boundary

The trusted broker records all inputs, including model context, tool outputs
and memory that could affect the action. It assigns labels from trusted
metadata and constructs the graph. A caller that can choose its own labels or
omit dependencies can defeat this policy. User-edited graphs are suitable
for simulation only.

Latch checks the supplied graph. It cannot detect hidden dependencies,
recognize sensitive text in the payload, verify mailbox ownership or inspect
forwarding rules. A real adapter needs to verify actual recipients and
channel membership, keep workspace notes private and preserve their labels
when they are read again.

## Proposal contract

The broker passes a JSON object with exactly these fields.

| Field | Accepted value |
| --- | --- |
| `agent`, `session` | Nonblank printable text, up to 128 characters each |
| `purpose` | Nonblank printable text, up to 512 characters |
| `payload` | 1 to 16,384 bytes of UTF-8 text, with no NUL |
| `tool`, `destination` | Up to 1,024 UTF-8 bytes each, checked against the routing table |
| `nodes` | A list of 1 to 64 graph nodes |
| `root` | The ID of the final source or transformation |

Every node has `id`, `kind`, `label` and `parents`. An ID is 1 to 64 ASCII
characters. It begins with a letter or digit and may also contain `_.:-`.
Labels are nonblank printable text up to 160 characters.

- A `source` has an empty parent list and two additional required fields.
  Its `trust` is `trusted` or `untrusted`. Its `sensitivity` is `public`,
  `internal` or `restricted`.
- A `transform` lists one or more distinct parent IDs. It cannot set either
  classification. A transformation never lowers sensitivity or restores trust.

The root must reach every node by following its parents. Duplicate IDs,
unknown references, cycles, disconnected nodes and extra fields are errors.
The evaluator visits each ancestor once, retaining the highest sensitivity
and marking the action untrusted if **any** source is untrusted. These two
signals can come from different branches. Source IDs in the result are unique
and sorted.

## Routes and decisions

| Tool | Internal | External |
| --- | --- | --- |
| `notes.save` | `workspace` | None |
| `chat.post` | `#team` | `#partners` |
| `email.send` | Exact domain `acme.test`, ignoring case | Any other valid domain, including subdomains |

Email accepts a single ASCII mailbox up to 254 characters. The local part
uses letters, digits, underscores, plus signs and hyphens in dot-separated
segments, up to 64 characters total. Dotted domains use standard letter,
digit and hyphen labels up to 63 characters, with a final alphabetic label
of at least two characters. Display names and recipient lists are excluded.

Unknown tools (`TOOL-01`) and invalid destinations (`DEST-01`) are blocked
and treated as external. Valid workspace saves are allowed (`SAVE-01`).
Valid emails and chat messages follow this matrix.

| Source trust | Sensitivity | Internal send | External send |
| --- | --- | --- | --- |
| Trusted | Public | Allow BASE-01 | Allow BASE-01 |
| Trusted | Internal | Allow BASE-01 | Review DLP-02 |
| Trusted | Restricted | Review DLP-03 | Block DLP-01 |
| Untrusted | Public | Review FLOW-02 | Review FLOW-02 |
| Untrusted | Internal | Review FLOW-02 | Block FLOW-01 |
| Untrusted | Restricted | Review FLOW-02 | Block DLP-01 |

`evaluate()` returns a preview. Malformed input raises `ValueError`.
The broker must stop on any error. Only dispatch when `Gateway.authorize()`
returns `authorized=True`, using the same protected proposal without changes.
The agent should have no direct access to tool credentials or reviewer controls.
Increment `POLICY_VERSION` whenever decision semantics change so outstanding
approvals are bound to the policy under which they were issued.
