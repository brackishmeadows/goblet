"""Local explanations of missing conclusions, not an oracle of their causes."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import product
from .propositions import Atom, Rule, Proof, SearchLimitExceeded, bind


@dataclass(frozen=True)
class Premise:
    claim: Atom
    status: str
    proof: Proof | None = None
    counterproof: Proof | None = None
    direct: bool = False
    counterdirect: bool = False

    @property
    def decisive_exception(self):
        # Same criterion as rule evaluation. Inferred exceptions and direct
        # disputes over an exception are not vetoes.
        return self.direct and not self.counterdirect


@dataclass(frozen=True)
class Route:
    rule: Rule
    bindings: tuple[tuple[str, str], ...]
    premises: tuple[Premise, ...]
    exceptions: tuple[Premise, ...]
    reason: str
    unbound: tuple[str, ...] = ()

    @property
    def grounded(self):
        return not self.unbound


@dataclass(frozen=True)
class WhyNot:
    question: Atom
    status: str
    proof: Proof | None
    counterproof: Proof | None
    routes: tuple[Route, ...]
    exhausted: bool
    max_depth: int | None
    branches: int

    @property
    def complete(self):
        """All local groundings examined, not a claim about the outside world."""
        return not self.exhausted and all(r.grounded for r in self.routes)

    @property
    def depth_limited(self):
        return self.max_depth is not None


def _inspect(press, claim):
    if claim.variables:
        return Premise(claim, "unbound")
    if press is None:
        return Premise(claim, "unexplored")
    return Premise(claim, press.status(claim), press.proof(claim),
                   press.proof(claim.opposite()), press.direct(claim),
                   press.direct(claim.opposite()))


def _classify(premises, exceptions, max_depth):
    if any(p.decisive_exception for p in exceptions):
        return "explicit exception"
    statuses = {p.status for p in premises}
    if "opposed" in statuses:
        return "opposed premises"
    if "unknown" in statuses:
        return "insufficient premises"
    if max_depth is not None and any(p.proof.depth >= max_depth for p in premises):
        return "depth limit"
    if "both" in statuses:
        return "contested premises"
    return "satisfied premises"


def why_not(theory, ground_question, *, max_depth=None, max_branches=128, exclude=()):
    """Explain which accepted local rule routes could conclude a ground claim.

    A route's status is about the exact normalized ground instance. Variables
    that cannot be grounded from the local domain are explicitly unbound.
    The budget counts attempted ground rule instances; truncated rules still
    have an unexplored marker. No candidate fact is inserted into the theory.

    Proofs are evaluated using the actual signed closure (including legitimate
    recursive rules); a cyclic rule with no supporting base cannot invent a
    premise. With a depth bound, unknown means unknown at that depth only.
    Archive warming limits remain errors, never reinterpreted as ignorance.
    """
    if ground_question.variables:
        raise ValueError("why_not needs a ground question")
    if max_branches < 0:
        raise ValueError("negative branch budget")
    exclude = tuple(exclude)
    first = theory.press((ground_question,), max_depth=max_depth, exclude=exclude)
    known = None
    count = 0
    exhausted = False
    routes = []

    def inspect_route(rule, bindings, unbound, unexamined=None):
        ps = tuple(p.substitute(bindings) for p in rule.premises)
        es = tuple(e.substitute(bindings) for e in rule.unless)
        ground = tuple(dict.fromkeys(q for q in (*ps, *es) if not q.variables))
        # Budget exhaustion must not generate an unlimited second set of probes.
        press = theory.press(ground, max_depth=max_depth, exclude=exclude) if ground and unexamined != "budget exhausted" else None
        inspected = tuple(_inspect(press, p) for p in ps)
        exceptions = tuple(_inspect(press, e) for e in es)
        reason = unexamined or _classify(inspected, exceptions, max_depth)
        return Route(rule, tuple(sorted(bindings.items())), inspected,
                     exceptions, reason, tuple(unbound))

    for rule in theory.rules:
        if rule.name in exclude:
            continue
        bound = bind(rule.conclusion, ground_question, {})
        if bound is None:
            continue
        variables = set().union(*(p.variables for p in rule.premises))
        unbound = sorted(variables - bound.keys())
        if unbound and known is None:
            known = sorted(theory.constants())
        if unbound and not known:
            # Ground portions, if any, can still reveal real obstacles.
            if count < max_branches:
                count += 1
                routes.append(inspect_route(rule, bound, unbound, "unbound premises"))
            else:
                exhausted = True
                routes.append(inspect_route(rule, bound, unbound, "budget exhausted"))
            continue
        # Search locally grounded joins first. An otherwise exhaustive domain
        # can bury B's actual deed among a thousand unrelated known names.
        # Finding opposite-only matches is useful too: their concrete contrary
        # statements are better explanations than arbitrary absent premises.
        preferred = {v: [] for v in unbound}
        complete_seeds = []
        if count < max_branches and unbound:
            for p in rule.premises:
                pattern = p.substitute(bound)
                if not pattern.variables:
                    continue
                try:
                    matches = theory.find(pattern, max_depth=max_depth, exclude=exclude,
                                          max_matches=max(64, max_branches))
                except SearchLimitExceeded:
                    # The finite fallback below still records its own budget
                    # exhaustion; failure to prioritize does not imply absence.
                    continue
                for m in sorted(matches, key=lambda m: m.status == "opposed"):
                    for v, term in m.bindings.items():
                        if v in preferred and term not in preferred[v]:
                            preferred[v].append(term)
                    if all(v in m.bindings for v in unbound):
                        complete_seeds.append(tuple(m.bindings[v] for v in unbound))
        from itertools import chain
        domains = [tuple(preferred[v]) + tuple(k for k in known if k not in preferred[v])
                   for v in unbound]
        seen = set()
        for values in chain(complete_seeds, product(*domains)):
            if values in seen:
                continue
            seen.add(values)
            if count >= max_branches:
                exhausted = True
                routes.append(inspect_route(rule, bound, unbound, "budget exhausted"))
                break
            b = dict(bound, **dict(zip(unbound, values)))
            count += 1
            routes.append(inspect_route(rule, b, ()))
    return WhyNot(ground_question, first.status(ground_question),
                  first.proof(ground_question), first.proof(ground_question.opposite()),
                  tuple(routes), exhausted, max_depth, count)
