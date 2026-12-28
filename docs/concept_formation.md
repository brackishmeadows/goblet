# A small philosophical chemistry set

This is a laboratory for the proposition engine, not an automatic
philosopher. It can expose consequences, find a useful distinction in
existing vocabulary, and test a proposed reformulation. It cannot
decide which values a community should hold or conjure an empirical
fact from a satisfying arrangement of propositions.

Run:

    PYTHONPATH=src python examples/concept_chemistry.py

## Concept splitting

Start with a broad rule, such as:

    person(?who) -> eligible(?who)

and a set of independent case theories. Each case binds the variables
to a distinct concrete subject or relationship, and contains observations
and separately sourced reference judgments. Remove the disputed rule
and equivalent rules before inspecting the case: a rule cannot supply
its own evidence. By default only direct reference judgments count
toward induction, not conclusions derived from some other doctrine.
A reference judgment is still someone's commitment, not objective truth.

The first experiment requires at least two independently resolved cases
on each side. It extracts factual predicates, substituting the case
variables consistently across subjects; no proper names are invented
as features. Predicates derived from the disputed verdict are excluded,
so calling approved witnesses "registered" cannot magically explain
why they were approved. A factual guard may be a relation between
several bound subjects. Predicates requiring unbound existential
arguments are deliberately outside this slice.

Search minimal conjunctions, up to a bounded width, using explicit
positive and negative evidence. Unknown is not false. Reject a candidate
that does not reproduce every resolved training reference using its
actual generated rules, without the verdict as a premise. Return
candidates rather than adopting them.

The split creates a new, explicitly defined signed concept symbol,
then two proposals about the original predicate. Its unfamiliar name
makes the definition inspectable; it does not give the concept any
mystical semantics. On a later case, the generated rules can support,
oppose, conflict, or know nothing. Validate against distinct held-out
bindings; the training search cannot see their labels. An unresolved
or conflicted reference is not counted as a success.

## Example: the articulate unlicensed ghost

Six authored training cases admit two apparently perfect distinctions:

- having an official seal;
- answering questions **and** being able to locate the event.

The engine finds both by searching factual features, without being
told which one to prefer. On four resolved held-out cases, the seal
fails all four while the conjunction matches all four. An unexamined
figure remains unknown under the conjunction. A divided tribunal is
unscored, not explained away.

The relational case about a claimant's entitlement to keep an object
likewise finds two alternatives: a recorded title, or the explicit
absence of an entrusted relationship. On the authored holdout set,
a registered steward and an unregistered keeper distinguish them;
unknown custody stays unknown. This is a toy casebook, not a claim
about real property law.

## Folding theories

The separate chemistry.fold([a,b]) performs an explicit hypothetical
union of accepted facts and rules using the real proposition engine.
It compares signed closure to each original theory and reports:

- a joint inference that neither observer could previously derive;
- a collision that wasn't present in either isolated theory;
- a previously available inference that no longer follows (for
  example a newly supplied explicit exception).

The result retains both proof trees and provenance. It does not grant
an actual resident somebody else's evidence. A fold can combine a
learned distinction from one theory and a fact from the other: neither
the questioners nor the registrars alone can establish the unlicensed
ghost's eligibility. Together they can. Then two existing procedural
rules make both "must hear" and "must not hear" provable. That final
proposition was not a supervised case label.

fold_pairs tests a bounded number of independent theory combinations.
max_depth limits proof depth, and max_consequences is a post-closure
output cap, not a guarantee against expensive rule joins. This
experiment deliberately makes computational and epistemic limits
visible rather than converting an exhausted search into a verdict.

This is the distinction between deductive novelty, a proposed
conceptual distinction, and evidence about the world. None is
automatically a newly discovered objective truth.

## Tests

The regression suite checks rejected circular references, explicit
unknowns and disagreement, conjunction search, relational bindings,
rejection of the held-out confound, no automatic theory mutation,
distinct case subjects, bounded search, the actual generated proof,
joint inference, conflicting procedures and defeated conditional rules.
