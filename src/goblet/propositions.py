"""Finite, local, signed relational reasoning. No closed-world assumption.

Atoms describe what an individual accepts, not an omniscient world.
Proofs explain how a conclusion follows from that individual's commitments.
"""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
from typing import Iterable


@dataclass(frozen=True, order=True)
class Atom:
    predicate: str
    args: tuple[str, ...]
    negative: bool = False

    def __str__(self):
        return ("not " if self.negative else "") + self.predicate + "(" + ", ".join(self.args) + ")"

    def opposite(self):
        return Atom(self.predicate, self.args, not self.negative)

    @property
    def variables(self):
        return {a for a in self.args if a.startswith("?")}

    def substitute(self, bindings):
        return Atom(self.predicate, tuple(bindings.get(a, a) for a in self.args), self.negative)


def atom(predicate, *args):
    negative = predicate.startswith("!")
    return Atom(predicate.removeprefix("!"), tuple(args), negative)


@dataclass(frozen=True)
class Rule:
    name: str
    premises: tuple[Atom, ...]
    conclusion: Atom
    kind: str = "fact"
    unless: tuple[Atom, ...] = ()

    def __post_init__(self):
        variables = set().union(*(p.variables for p in self.premises))
        if self.kind not in ("fact", "judgment"):
            raise ValueError("unknown rule kind")
        if not self.premises or not self.conclusion.variables <= variables or any(not a.variables <= variables for a in self.unless):
            raise ValueError("rule needs premises binding every conclusion variable")

    def __str__(self):
        return " & ".join(map(str, self.premises)) + " -> " + str(self.conclusion) + (" unless " + " or ".join(map(str, self.unless)) if self.unless else "")

    def equivalent(self, other):
        return (self.premises, self.conclusion, self.kind, self.unless) == (other.premises, other.conclusion, other.kind, other.unless)


@dataclass(frozen=True)
class Proof:
    claim: Atom
    source: str
    rule: Rule | None = None
    premises: tuple[Proof, ...] = ()

    @property
    def depth(self):
        return 0 if not self.premises else 1+max(p.depth for p in self.premises)

    @property
    def judgment(self):
        return bool(self.rule and self.rule.kind=="judgment") or any(p.judgment for p in self.premises)

    def lines(self, indent=0):
        text = "  " * indent + str(self.claim) + " [" + self.source + "]"
        return [text] + [line for premise in self.premises for line in premise.lines(indent + 1)]


def bind(pattern: Atom, fact: Atom, bindings):
    if (pattern.predicate, pattern.negative, len(pattern.args)) != (fact.predicate, fact.negative, len(fact.args)):
        return None
    result = dict(bindings)
    for x, y in zip(pattern.args, fact.args):
        if x.startswith("?"):
            if x in result and result[x] != y:
                return None
            result[x] = y
        elif x != y:
            return None
    return result


class Theory:
    def __init__(self, name, facts: Iterable[tuple[Atom, str]] = (), rules: Iterable[Rule] = ()):
        self.name = name
        self.facts = {}
        self.rules = []
        for statement, source in facts:
            self.assert_fact(statement, source)
        for rule in rules:
            self.accept_rule(rule)

    def assert_fact(self, statement, source):
        if statement.variables:
            raise ValueError("facts must be ground")
        self.facts.setdefault(statement, set()).add(source)

    def accept_rule(self, rule):
        if rule not in self.rules:
            self.rules.append(rule)

    def withdraw(self, statement, source=None):
        if statement not in self.facts:
            return
        if source is None:
            self.facts.pop(statement)
        else:
            self.facts[statement].discard(source)
            if not self.facts[statement]:
                self.facts.pop(statement)

    def closure(self, *, exclude=(), max_depth=None):
        if max_depth is not None and max_depth < 0:raise ValueError("negative reasoning depth")
        proofs = {s: Proof(s, "; ".join(sorted(src))) for s, src in self.facts.items()}
        # Finite domain, range-restricted rules, no function symbols.
        changed = True
        while changed:
            changed = False
            index = {}
            for f, proof in proofs.items():
                index.setdefault((f.predicate, f.negative, len(f.args)), []).append(proof)
            for rule in self.rules:
                if rule.name in exclude:
                    continue
                paths = [({}, ())]
                for premise in rule.premises:
                    next_paths = []
                    for bindings, chain in paths:
                        for proof in index.get((premise.predicate, premise.negative, len(premise.args)), ()):
                            unified = bind(premise, proof.claim, bindings)
                            if unified is not None:
                                next_paths.append((unified, chain + (proof,)))
                    paths = next_paths
                    if not paths:
                        break
                for bindings, chain in paths:
                    # Exceptions require explicit locally accepted evidence.
                    # They are not negation by absence or inferred rival judgments.
                    if any(a.substitute(bindings) in self.facts and a.substitute(bindings).opposite() not in self.facts for a in rule.unless):
                        continue
                    conclusion = rule.conclusion.substitute(bindings)
                    candidate=Proof(conclusion, rule.name, rule, chain)
                    if max_depth is not None and candidate.depth > max_depth:
                        continue
                    if conclusion not in proofs:
                        proofs[conclusion] = candidate
                        changed = True
        return proofs

    def status(self, statement, proofs=None):
        proofs = self.closure() if proofs is None else proofs
        return ("both" if statement.opposite() in proofs else "supported") if statement in proofs else ("opposed" if statement.opposite() in proofs else "unknown")

    def fork(self, name=None):
        return Theory(name or self.name, ((f,s) for f, sources in self.facts.items() for s in sources), self.rules)


def compare(left, right, question):
    """Locate disagreement at the leaves of one actual proof; absence != denial."""
    lp, rp = left.closure(), right.closure()
    result = {"question": str(question), left.name: left.status(question, lp), right.name: right.status(question, rp), "differences": []}
    def inspect(proof, owner, other, other_proofs):
        if proof.claim in other_proofs:
            return
        if proof.rule is None:
            result["differences"].append((owner.name, "premise", str(proof.claim), other.status(proof.claim, other_proofs)))
            return
        if not any(r.equivalent(proof.rule) for r in other.rules):
            result["differences"].append((owner.name, "rule", str(proof.rule), "not accepted by " + other.name))
        for p in proof.premises:
            inspect(p, owner, other, other_proofs)
    for owner, other, p, q in ((left,right,lp,rp),(right,left,rp,lp)):
        for claim in (question, question.opposite()):
            if claim in p:
                inspect(p[claim], owner, other, q)
    result["differences"] = list(dict.fromkeys(result["differences"]))
    return result


def probe_rule(theory, rule, domains, *, exclude=()):
    """Enumerate bindings and look for independent support/counterexamples.

    The candidate itself is excluded, so it cannot manufacture its own evidence.
    Unobserved or contrary premises are not counterexamples.
    """
    variables = sorted(set().union(*(p.variables for p in rule.premises)))
    proofs = theory.closure(exclude=set(exclude) | {rule.name} | {r.name for r in theory.rules if r.equivalent(rule)})
    rows = []
    for values in product(*(domains[v] for v in variables)):
        b = dict(zip(variables, values))
        premises = tuple(p.substitute(b) for p in rule.premises)
        conclusion = rule.conclusion.substitute(b)
        statuses = [theory.status(p, proofs) for p in premises]
        if any(a.substitute(b) in theory.facts and a.substitute(b).opposite() not in theory.facts for a in rule.unless):
            classification = "explicit exception"
        elif not all(s in ("supported","both") for s in statuses):
            classification = "inapplicable" if "opposed" in statuses else "insufficient premises"
        elif "both" in statuses:
            classification = "contested premises"
        else:
            classification = {"supported": "supporting case", "opposed": "counterexample", "both": "contested conclusion", "unknown": "open question"}[theory.status(conclusion, proofs)]
            # A normative inference is grounds for a different judgment, not
            # an independently observed counterexample to a factual law.
            if classification == "counterexample" and proofs[conclusion.opposite()].judgment:
                classification = "competing judgment"
            if classification == "supporting case" and proofs[conclusion].judgment:
                classification = "judgment support"
        rows.append((b, classification, conclusion))
    return rows


def generalize(proof: Proof, name: str, lift: dict[str, str]):
    """Propose a rule from a proof's leaves, replacing selected constants.

    A candidate is not automatically accepted by any theory. A repeated
    constant is lifted consistently across all occurrences.
    """
    if not proof.rule:
        raise ValueError("a bare assertion does not establish a rule")
    if any(k.startswith("?") or not v.startswith("?") for k,v in lift.items()):
        raise ValueError("lift maps concrete terms to variables")
    def leaves(p):
        if not p.rule:
            yield p.claim
        for child in p.premises:
            yield from leaves(child)
    def lifted(a):
        return a.substitute(lift)
    def conditional(p):
        return bool(p.rule and p.rule.unless) or any(conditional(k) for k in p.premises)
    if conditional(proof):
        raise ValueError("cannot generalize a conditional exception without its bindings")
    return Rule(name, tuple(dict.fromkeys(lifted(p) for p in leaves(proof))), lifted(proof.claim), "judgment" if proof.judgment else "fact")


def transfer(statement: Atom, old: str, new: str):
    """Ask the same question of another subject; don't copy the evidence."""
    if statement.variables:
        raise ValueError("transfer applies to an instantiated question")
    return statement.substitute({old:new})


def restrict(rule: Rule, name: str, *conditions: Atom):
    """Propose a more narrowly applicable version; leave the original alone."""
    return Rule(name, tuple(dict.fromkeys(rule.premises + conditions)), rule.conclusion, rule.kind, rule.unless)
