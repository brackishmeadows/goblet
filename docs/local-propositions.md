# Local propositions and engagement

Goblet has an independent bounded-experiment API for signed relational facts,
agent-local rules and inspectable proofs. Unlike arithmetic comparisons,
these propositions represent what individual agents accept, not a single
world truth.

    from goblet.propositions import atom as P, Rule, Theory, compare
    eligible = Rule("persons may testify", (P("person", "?x"),), P("eligible", "?x"))
    a = Theory("one", [(P("person", "witness"), "local classification")], [eligible])
    b = Theory("two", [(P("!person", "witness"), "local classification")], [eligible])
    question = P("eligible", "witness")
    print(a.status(question))
    print(compare(a, b, question))

Facts have attributed sources. An agent may support, oppose, both support and
oppose, or lack evidence for a proposition. Unknown is not a negative claim.
Rule chaining preserves a derivation; the rule engine is finite, function-free
and range-restricted. `transfer` substitutes a concrete subject without copying
evidence. `generalize` proposes a candidate from a proof's leaves; `probe_rule`
tests substitutions without using the candidate to prove itself. Neither
operation changes accepted rules.

`goblet.engagement.Participant` separates derivation-depth, attention and
willingness. Participants can offer proofs, challenge premises or rules,
cite observed precedent, ask for clarification or counsel, make practical
proposals, refuse, postpone or remain uncertain. Testimony requires an
actual heard statement and deliberate acceptance; it does not import a
speaker's entire theory. A practical proposal is not a proven fact or
executed action. An outward misstatement need not change private belief.

This API is an experiment, not an unrestricted logic, automatic theorem
prover, complete source-credibility model or natural-language argument parser.
Only a first derivation is retained. The existing arithmetic and labyrinth
entry points remain unchanged.

## Disputes that move

`goblet.discourse.Dialogue` advances an actual two-party conversation:
`Dialogue(situation, advocate, respondent).run()` returns public exchanges.
Call `step()` for one exchange; when attention runs out, replenish it as the
caller permits and call `resume()`. The question stack survives this pause.
A premise challenge becomes its own question, with a proof, testimony or
unresolved objection. On return the advocate can try an independent derivation
rather than repeat the failed one. Participants can concede a proposition
without accepting its advocate's rule.

If an interlocutor presents a concrete counterexample, the speaker considers
only locally known or explicitly heard and accepted evidence. A counterexample
is checked independently of the original rule. `revise_rule` can withdraw the
rule or propose and adopt a narrower one when a witnessed property explicitly
distinguishes negative cases and preserves independently supported positive
cases. This is provisional induction from limited observations, not a proof
that the amended rule is universally correct. No missing fact is interpreted
as a negative condition. Rule revision is local to the accepting participant;
no other resident's doctrine is changed. The search has a finite substitution
budget, and conversation has a turn budget.

A practical proposal can follow an unresolved dispute without settling the
underlying philosophical question. Only the caller can enact it. Existing
engagement and algebra APIs remain compatible. The example below is a direct
exercise of the public interface, not an account of live simulation events.

    PYTHONPATH=src python examples/discourse_demo.py
