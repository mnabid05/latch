# Does the second input change the verdict?

Consider a briefing based on an internal planning memo and an untrusted public
article. The agent extracts each source, merges the extracts, summarizes the
result and proposes posting it to partners. A destination check allows the
post. A policy that keeps just the more sensitive memo requests review. The
written policy requires a hard block because the article could have influenced
the export. This is the fixture `memo-article/partners`.

## Reproduce the comparison

Run these commands from the project directory. They use Python's standard
library and require no database, network access or model.

```shell
python3 evaluate_policy.py
python3 evaluate_policy.py --json
python3 -m unittest tests.test_experiment
```

The second command prints every proposal, its expected label, all three
observed verdicts and the aggregate counts. The script returns a nonzero
status if Latch disagrees with a fixture. The baselines may differ by design.

## How the cases were labeled

The scenario tables in `evaluate_policy.py` fix the expected decisions by
hand using the [policy contract](policy.md). They can be generated without
calling the evaluator. For each scenario the author specified one label
for a private save, one for an internal send and one for an external send.
Each send is exercised over both email and chat.

| Family | Count | Coverage |
| --- | ---: | --- |
| Single source | 30 | All six trust and sensitivity pairs over five routes |
| Multi-hop | 30 | Six two-source combinations over the same routes, with extraction, merge and summary |
| Boundary | 8 | Four unsupported tools or destinations and four mailbox domain or addressing boundaries |

The six combinations cover influence from a less sensitive input, restricted
data that would already be blocked externally, an untrusted high-sensitivity
branch, a trusted pair, and both orders of an equal-sensitivity pair. The
boundary cases each carry their own expected verdict. No expected label is
computed from a rule ID, classifier result or traversal of the graph.

## Controls

All three runs use the same destination parser and policy code. Only the
evidence changes. This isolates what the policy loses when inputs are dropped.

- **Allowlist** substitutes one trusted public source. Under policy 1.0.0
  only the tool and destination can then prevent an action.
- **Single source** keeps the most sensitive source and its trust label.
  If two sources tie, it keeps the lexicographically smaller ID. Swapping
  which source gets ID `a` shows why this choice can change the result.
- **Latch** uses all source ancestors of the final transformation.

## Observations under policy 1.0.0

The 68 scenarios expect 21 allows, 30 reviews and 17 blocks.
Under-enforcement means the observed verdict is more permissive than
expected. Over-enforcement means it is stricter. A review in place of a hard
block counts as under-enforcement because approval could then permit the send.

| Policy | Match | Under | Allow for review | Allow for block | Review for block | Over |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Allowlist | 25 | 43 | 30 | 13 | 0 | 0 |
| Single source | 60 | 8 | 6 | 0 | 2 | 0 |
| Latch | 68 | 0 | 0 | 0 | 0 | 0 |

All eight single-source discrepancies come from the four send routes for
each of two combinations. One drops the public article when a more sensitive
memo is present. The other drops it when a trusted public release wins the
tie. Keeping fewer source labels can only maintain or weaken the controls
in this particular matrix, so zero over-enforcement is unsurprising.

## Limits

These are synthetic regression checks derived from the same written
requirements as Latch. The labels provide a separate specification check,
but no independent human assessment of whether the requirements are right.
The scenario frequencies are arbitrary. The controls share code and can
share defects. The experiment assumes complete, correctly labeled inputs.
It does not assess actual prompt injection, operational false-positive
rates, reviewer behavior, authorization or tool execution.
