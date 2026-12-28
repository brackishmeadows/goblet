# Goblet Coldstore: a field of evidence, not a small omniscient god

Hat commits state. Goblet reasons about assertions. Coldstore separates
their persistent existence from their presence in a particular observer's
current theory. A source can survive its owner, be consulted long after
an event, and mean different things to different people.

An evidence record is **not automatically true** or universally known.
Authored statements, simulation observations, reports and inference can
use the same representation, with their origins preserved. No claim
is copied into an agent's beliefs merely because it exists in the archive.

## A small working example

Use Python 3.11+; the implementation uses only the standard library and
Goblet's existing propositions engine.

    PYTHONPATH=src python examples/coldstore_demo.py

Or:

```python
from goblet.coldstore import EvidenceArchive
from goblet.propositions import atom as P, Rule

a = EvidenceArchive("history.sqlite")  # must be a new file
deed = a.record(P("deed", "Mara", "cottage"), "private deed",
                origin="simulated", event="day 12: hearing")
a.learn("clerk", deed, source="inspected title ledger", method="document")
a.accept_rule("clerk", Rule("title", (P("deed","?p","?h"),),
                                       P("owns","?p","?h")))
answer = a.ask("clerk", P("owns","Mara","cottage"))
print(answer.status)          # supported
print(answer.proof.lines())   # actual proof and accessible source
print(answer.sources())       # actual evidence IDs, accessible provenance
print(a.ask("stranger", P("owns","Mara","cottage")).status)  # unknown
a.close()
```

Reopen a completed archive without running the world:

    PYTHONPATH=src python -m goblet.coldstore history.sqlite clerk owns Mara cottage

## The press

1. Record an assertion with a stable source and optional event identifier.
   This does not give anyone access.
2. Actual testimony, a document, observation or learned assumption grants
   a particular observer access. Rules are accepted independently.
3. A question selects a local **field**: its signed predicate, contrary
   sign, constrained arguments, relevant rule premises, and explicit
   exceptions. SQL retrieves only the matching accessible records.
4. Warm an ordinary local `Theory`, and apply the existing finite
   signed relational reasoner. Return a proof and counterproof if both
   hold. Unknown remains unknown.
5. Discard the warmed field. Asking did not mutate the archive.

The dependency scan is deliberately conservative. A variable may
widen the field if a join needs it; it must never discard a potentially
relevant proof. Repeated variables, joins, rules with exceptions and
opposing evidence are resolved by the existing reasoner. The query
does not impose closed-world negation or endorse the observer's rule
as an objective law.

Full local materialization remains available for a genuinely wide
question, a combinatorial test, or a hypothetical fork. The compatibility
`ColdTheory` uses scoped warming for one-question `status` calls and
materializes a resident's local theory for `closure`, `fork`, or explicit
fact inspection. Hypothetical forks are ordinary warm theories, not
new historical records.

## Forgetting is scoped, not deletion

`forget(observer, evidence_id)` ends an access interval for that person.
Neither the original record nor another witness's belief disappears.
`ask(..., at=revision)` is explicit historical inspection; the current
observer cannot use that to pretend she remembers a lost fact.

Learning again requires an actual new source, for instance a fresh
report by the clerk. It never silently restores an erased firsthand
observation. Observer-facing proof leaves use the learned report's
source, not a secret original event or source. Auditor
`inspect_record` is separate and must not be used as NPC knowledge.
Other records and multiple sources for the same claim remain independent.
A contradictory claim may coexist with support; losing one source is
not the same as losing every source.

Archive revisions are logical write order, not game calendar dates.
Event IDs can carry a native turn or scene reference. SQLite persistence
preserves records and access intervals, including learned rule intervals.
It is not a security boundary against application code with direct
database access; the simulator must pass the correct observer.

## Tests

The test suite covers selective retrieval with 400 irrelevant accessible
records, private evidence, scoped forgetting, testimony reacquisition
with hidden original provenance, recursive inheritance, contested
exceptions, multiple-source ordering, historical queries, rule
withdrawal and reopening. A seeded differential suite compares
positive/negative proof trees and bounded/unbounded status against
ordinary eager Goblet on 288 questions across cyclic, signed rule fields.

Coldstore is not a new syntax or a general lazy world generator.
A caller still has to supply a real event or authored assertion; asking
a question does not invent an observation. The next frontier is
sources that have enough latent constraints to be opened on an actual
encounter, and cooling live residents without losing their durable IDs.

A query can bound the dependency planner (`max_patterns`) and the
number of warmed evidence records (`max_warmed`). Exhaustion raises
`FieldLimitExceeded` rather than manufacturing an `unknown` conclusion.
The ordinary proof engine still has its own combinatorial costs.

## A press is now a first-class reasoning operation

The early coldstore was an archive API with a compatibility facade. A
`press` is the same operation on a warm `Theory` or a `ColdTheory`: declare
the questions you will ask, optionally introduce trial premises or rules,
and receive their supported/opposed/both/unknown status, actual proofs,
and (for archived evidence) the records reached at the proof leaves.

```python
q = P("owns", "Mara", "cottage")
t = a.theory("clerk")
result = t.press([q])
assert result.status(q) == "supported"

# Would the title still stand if this rule were accepted?
rule = Rule("renunciation defeats title",
            (P("renounced", "?p", "?h"),), P("!owns", "?p", "?h"))
trial = t.press([q], assumptions=[P("renounced", "Mara", "cottage")],
                rules=[rule])
assert trial.status(q) == "both"
assert t.press([q]).status(q) == "supported"
```

A press evaluates both signs of each declared ground question. Asking it
for a claim it was not commissioned to investigate is an error, *not*
an unknown verdict. Its result is a snapshot; later real assertions or
withdrawals require a new press. A historical archive press accepts
`at=revision`. Trial rules are included in the backward dependency scan,
so they can open previously unneeded evidence; neither trial facts nor rules
are accepted into the resident's theory. Archived retrieval limits remain
explicit, and an exhausted budget raises rather than silently lying.

Dialogue, participant engagement, multi-axis field assessment, comparison
and candidate-rule probing now ask through this common operation. The
archive only warms the questions the operation actually uses. Candidate
probing reads the locally known domain without materializing its records
or their sources, then evaluates declared batches. A broad search for a
new discriminating predicate (rule revision) still deliberately inspects
the full locally accessible theory. Rule withdrawal has an explicit
method shared by warm and cold theories; mutating a transient rules list
was never a durable archive change.

This is a language-level distinction: a theory is a durable set of accepted
commitments; a press is a bounded, replaceable reading of a declared part of
it. Storage form is not what makes an inference valid. The eager backend
may compute its full closure, while the archive backend retrieves a signed
dependency field. Both must give the same proofs and verdicts.
