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
