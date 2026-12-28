# The inquiry vocabulary

Goblet is not trying to be a second Python. A theory represents what a
particular observer has accepted; a reasoning operation asks what follows
from it. The same methods are available on a warm `Theory` and an archived
`ColdTheory`. An operation never receives the knowledge of some unrelated
observer unless the caller explicitly builds a separate hypothetical theory.

Run the small executable laboratory:

    PYTHONPATH=src python examples/inquiry_lab.py

## Find and press

```python
from goblet.propositions import atom as P, Rule, Theory

title = Rule("deed creates title",
             (P("deed", "?who", "?home"),), P("owns", "?who", "?home"))
t = Theory("clerk", [(P("deed", "Mara", "cottage"), "inspected deed"),
                     (P("!owns", "Sable", "cottage"), "adverse ruling")],
           [title])

rows = t.find(P("owns", "?who", "cottage"))
for row in rows:
    print(row.bindings, row.status, row.proof, row.counterproof)
```

Find returns concrete matches for both signs of a pattern in the local
closure. It respects repeated variables, fixed terms, rule exceptions,
depth and exclusion; it never invents a binding on the basis of missing
evidence. An empty result means no known instance, not the negative of
every possible instance. A contrary-only instance is **opposed**; a
contested one is **both**. `max_matches` raises on an incomplete result.
Archived Find uses backward dependency propagation with wildcard positions
and retrieves the signed local field, not a Cartesian enumeration of every
known term. You can add trial facts or rules without writing memory.

`press([ground_question, ...])` evaluates a specified finite question field.
It has exact local proof trees and an explicit storage-independent status.
Press does not silently answer an undeclared question. `direct_sources`
retrieves actual accepted source descriptions of a ground assertion,
not the roots of an arbitrary inferred claim. `vocabulary()` returns the
predicate/arity signatures accessible to the observer, including rules,
not an omniscient global ontology.

Inspect a saved history using the existing CLI:

    PYTHONPATH=src python -m goblet.coldstore evidence.sqlite clerk owns '?who' cottage --find

## Why not

```python
question = P("owns", "Edda", "cottage")
audit = t.why_not(question, max_branches=16)
for route in audit.routes:
    print(route.reason, [(str(p.claim), p.status) for p in route.premises])
```

The result distinguishes actual contrary grounds, missing premises,
contested premises, directly accepted decisive exceptions, depth limits,
unbound and unexplored routes. Local known pattern bindings are considered
before arbitrary combinations. A missing source is not magically located:
Goblet can only say it has no accessible premise; it cannot report what
another resident privately knows. A bounded search reports exhaustion
rather than pretending it has disproved every route. Dialogue may now
name one concrete obstacle while remaining unresolved; such a question
does not become testimony.

## Independent grounds

`t.independent_grounds(q)` searches for two actual proof routes whose
underlying accepted source/record/event identities are disjoint. Different
rules grounded in a repeated account are not corroboration. The same rule
can support genuinely independent derivations. A cold report may hide its
origin: shared record identity still counts as shared, but distinct opaque
reports cannot establish independent origins. The operation treats
provenance conservatively and explicitly reports uncertain provenance or
budget exhaustion. Source descriptions in a warm theory must actually be
assigned stable source identities by the caller; identical wording is not
an investigation of reality.

## Intervention

```python
delta = t.intervene([question],
    assumptions=[P("deed", "Edda", "cottage")])
for change in delta.changed:
    print(change.question, change.before, change.after, change.why())
```

Before and after are separate presses on the same local snapshot. You may
remove direct premises, individual accepted sources, or accepted rules,
and add hypotheses. Removal of an explicit exception can enable an
inference; removing one source need not defeat a claim. A change includes
proof or evidence replacement even if the verdict remains supported.
No operation commits the hypotheses to the archive. The ordinary
reasoner selects a canonical proof; this is not exhaustive enumeration
of every alternate proof (use independent grounds for that bounded task).

## Contrast and qualify

`t.compare(other, q)` compares two observers on one question without
transferring private facts. `t.contrast(rule, cases)` instead compares concrete
bindings of a broad rule inside one observer's local field. It checks the
rule's premises, independent outcome and existing descriptive properties;
`cases_for(t, rule)` can discover concrete known cases through Find.

`t.qualify(rule, training, holdout=other_cases)` proposes narrower
conjunctions of already available properties. It tests independently
grounded supporting and contrary cases with equivalent broad rules
excluded from the test: a law cannot verify itself. Unobserved properties
are not negative, contested properties are not a decisive guard, and a
competing normative judgment isn't a factual falsification. A candidate
can remain provisional or fail held-out cases. No result installs a rule,
even if the candidate is promising. A qualification does not prove the
opposite verdict outside its scope. Actual adoption or revision is a
separate event.

In the laboratory, both answering questions and holding an official seal
fit four fictional ghosts. The next two cases break the seal correlation.
Only answering questions survives the held-out test. This is not a claim
that the rule is universally true, and the original theory remains intact.

A candidate earns the held-out `validated` label only when the accessible
verdict roots are distinct across the scored training and held-out cases.
Repeated sources or opaque reported origins leave it provisional even
when it fits. An explicit contradictory held-out case still defeats the
candidate's claimed fit. This remains a local, finite test, not truth in
every possible world.
