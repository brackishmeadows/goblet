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




class SearchLimitExceeded(RuntimeError):
    """A bounded symbolic search could not return the complete result."""


@dataclass(frozen=True)
class Match:
    """One ground instance of a signed pattern, with locally derived grounds.

    The claim has the sign of the requested pattern. A contrary-only match
    is reported as opposed, not suppressed or turned into a positive fact.
    """
    claim: Atom
    bindings: dict[str, str]
    status: str
    proof: Proof | None
    counterproof: Proof | None


def matches(pattern, proofs, *, max_matches=None):
    if max_matches is not None and max_matches < 0:
        raise ValueError("negative match budget")
    rows={}
    for fact in proofs:
        claim=fact if fact.negative==pattern.negative else fact.opposite()
        if claim in rows:continue
        binding=bind(pattern,claim,{})
        if binding is None:continue
        if max_matches is not None and len(rows)>=max_matches:
            raise SearchLimitExceeded("find exceeded its match budget")
        pos,neg=proofs.get(claim),proofs.get(claim.opposite())
        status="both" if pos and neg else "supported" if pos else "opposed"
        rows[claim]=Match(claim,binding,status,pos,neg)
    return tuple(rows[k] for k in sorted(rows))


def _rule_vocabulary(rules):
    return {(f.predicate,len(f.args)) for r in rules for f in (*r.premises,r.conclusion,*r.unless)}

@dataclass(frozen=True)
class Press:
    """A finite set of questions, evaluated together in one local snapshot.

    A press does not promise answers outside its declared field. Proof trees
    can expose intermediate claims, but an unasked claim is not "unknown".
    """
    questions: tuple[Atom, ...]
    proofs: dict[Atom, Proof]
    direct_facts: frozenset[Atom]
    revision: int | None = None
    evidence: tuple = ()

    def _check(self, claim):
        if claim not in self.questions and claim.opposite() not in self.questions:
            raise ValueError("claim is outside the press")

    def status(self, claim):
        self._check(claim)
        return ("both" if claim.opposite() in self.proofs else "supported") if claim in self.proofs else ("opposed" if claim.opposite() in self.proofs else "unknown")

    def proof(self, claim):
        self._check(claim)
        return self.proofs.get(claim)

    def direct(self, claim):
        self._check(claim)
        return claim in self.direct_facts

    def sources(self, claim):
        """Archived records at this proof's leaves, not hypothetical premises."""
        proof=self.proof(claim)
        def leaves(p):
            if p is None:return set()
            if p.rule is None:return {p.claim}
            return set().union(*(leaves(k) for k in p.premises))
        claims=leaves(proof)
        return tuple(e for e in self.evidence if e.statement in claims)


def _questions(questions):
    questions=tuple(dict.fromkeys(questions))
    if not questions or any(q.variables for q in questions):
        raise ValueError("a press needs ground questions")
    return questions


def evaluate_press(theory, questions, *, max_depth=None, exclude=(), revision=None, evidence=()):
    questions=_questions(questions)
    signed=set(questions)|{q.opposite() for q in questions}
    closure=theory.closure(exclude=exclude,max_depth=max_depth)
    return Press(questions,{q:p for q,p in closure.items() if q in signed},
                 frozenset(q for q in signed if q in theory.facts),revision,tuple(evidence))

class ReasoningOperations:
    """Public reasoning vocabulary shared by the two storage backends."""
    def why_not(self, question, **options):
        from .inquiry import why_not
        return why_not(self,question,**options)

    def independent_grounds(self, question, **options):
        from .independent import independent_grounds
        return independent_grounds(self,question,**options)

    def intervene(self, questions, **options):
        from .intervention import intervene
        return intervene(self,questions,**options)

    def compare(self, other, question):
        return compare(self,other,question)

    def contrast(self, rule, cases, **options):
        from .qualification import contrast
        return contrast(self,rule,cases,**options)

    def qualify(self, rule, training, **options):
        from .qualification import qualify
        return qualify(self,rule,training,**options)


class Theory(ReasoningOperations):
    press_batch_size = None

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

    def withdraw_rule(self, rule):
        if rule in self.rules:self.rules.remove(rule)

    def press(self, questions, *, assumptions=(), rules=(), exclude=(), max_depth=None):
        questions=_questions(questions)
        assumptions=tuple(assumptions);rules=tuple(rules)
        t=self.fork() if assumptions or rules else self
        for a in assumptions:t.assert_fact(a,"hypothetical premise, not observed")
        for r in rules:t.accept_rule(r)
        return evaluate_press(t,questions,exclude=exclude,max_depth=max_depth)

    def find(self, pattern, *, assumptions=(), rules=(), exclude=(), max_depth=None, max_matches=None):
        """Find known ground instances of either sign of a local proposition."""
        assumptions=tuple(assumptions);rules=tuple(rules)
        t=self.fork() if assumptions or rules else self
        for a in assumptions:t.assert_fact(a,"hypothetical premise, not observed")
        for r in rules:t.accept_rule(r)
        return matches(pattern,t.closure(exclude=exclude,max_depth=max_depth),max_matches=max_matches)

    def direct_sources(self,claim):
        if claim.variables:raise ValueError("direct sources require a ground claim")
        return frozenset(self.facts.get(claim,()))

    def vocabulary(self):
        """Locally accessible predicate signatures, not a global ontology."""
        return tuple(sorted({(f.predicate,len(f.args)) for f in self.facts}|_rule_vocabulary(self.rules)))

    def constants(self):
        return {a for fact in self.facts for a in fact.args} | {
            a for r in self.rules for f in (*r.premises,r.conclusion)
            for a in f.args if not a.startswith("?")}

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
    first=[left.press((question,)),right.press((question,))]
    def claims(proof):
        return {proof.claim}.union(*(claims(x) for x in proof.premises)) if proof else set()
    roots={question,question.opposite()}
    for press in first:
        for q in tuple(roots):roots.update(claims(press.proofs.get(q)))
    # Ask each participant only about the publicly offered proof leaves/steps.
    # These questions expose no additional evidence and never teach a claim.
    ordered=tuple(sorted(roots))
    lp,rp=left.press(ordered),right.press(ordered)
    result = {"question": str(question), left.name: lp.status(question), right.name: rp.status(question), "differences": []}
    def inspect(proof, owner, other, other_press):
        if other_press.proof(proof.claim):
            return
        if proof.rule is None:
            result["differences"].append((owner.name, "premise", str(proof.claim), other_press.status(proof.claim)))
            return
        if not any(r.equivalent(proof.rule) for r in other.rules):
            result["differences"].append((owner.name, "rule", str(proof.rule), "not accepted by " + other.name))
        for p in proof.premises:
            inspect(p, owner, other, other_press)
    for owner, other, p, q in ((left,right,lp,rp),(right,left,rp,lp)):
        for claim in (question, question.opposite()):
            if p.proof(claim):
                inspect(p.proof(claim), owner, other, q)
    result["differences"] = list(dict.fromkeys(result["differences"]))
    return result


def probe_rule(theory, rule, domains, *, exclude=()):
    """Enumerate bindings and look for independent support/counterexamples.

    The candidate itself is excluded, so it cannot manufacture its own evidence.
    Unobserved or contrary premises are not counterexamples.
    """
    variables = sorted(set().union(*(p.variables for p in rule.premises)))
    exclude=set(exclude) | {rule.name} | {r.name for r in theory.rules if r.equivalent(rule)}
    rows = []
    bindings=product(*(domains[v] for v in variables))
    # Batch the bounded candidate field instead of warming unrelated history.
    # An eager theory can evaluate the whole requested field in one pass.
    from itertools import islice
    batchsize=theory.press_batch_size
    while True:
        batch=list(islice(bindings,batchsize))
        if not batch:break
        cases=[]
        for values in batch:
            b=dict(zip(variables,values))
            premises=tuple(p.substitute(b) for p in rule.premises)
            conclusion=rule.conclusion.substitute(b)
            exceptions=tuple(a.substitute(b) for a in rule.unless)
            cases.append((b,premises,conclusion,exceptions))
        asked=tuple(dict.fromkeys(q for _,p,c,e in cases for q in (*p,c,*e)))
        press=theory.press(asked,exclude=exclude)
        for b,premises,conclusion,exceptions in cases:
            statuses = [press.status(p) for p in premises]
            if any(press.direct(a) and not press.direct(a.opposite()) for a in exceptions):
                classification = "explicit exception"
            elif not all(s in ("supported","both") for s in statuses):
                classification = "inapplicable" if "opposed" in statuses else "insufficient premises"
            elif "both" in statuses:
                classification = "contested premises"
            else:
                classification = {"supported": "supporting case", "opposed": "counterexample", "both": "contested conclusion", "unknown": "open question"}[press.status(conclusion)]
                if classification == "counterexample" and press.proof(conclusion.opposite()).judgment:
                    classification = "competing judgment"
                if classification == "supporting case" and press.proof(conclusion).judgment:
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
