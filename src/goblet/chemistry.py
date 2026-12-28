"""Hypothetically fold theories together and inspect *new* consequences.

A fold is an experimental theory, not a merge of residents' memories.
Different accepted rules/properties become jointly available only within
that explicit hypothetical scope.
"""
from dataclasses import dataclass
from itertools import combinations
from .propositions import Atom,Theory,Proof
from .concept_formation import DiscoveryLimit

@dataclass(frozen=True)
class Ingredient:
    claim: Atom
    kind: str
    accepted_by: tuple[str,...]
    source: str

@dataclass(frozen=True)
class Precipitate:
    question: Atom
    kind: str
    before: tuple[tuple[str,str],...]
    after: str
    positive: Proof | None
    negative: Proof | None
    ingredients: tuple[Ingredient,...]
    defeated: tuple[tuple[str,Proof],...]=()


def fold(theories,*,max_depth=None,max_consequences=4096):
    """Return a warm hypothetical Theory and newly emergent consequences.

    All ingredients have to be actually accepted by a supplied theory.
    A signed collision is preserved, not resolved by majority or explosion.
    Neither input theory is changed. A proof is not external truth.
    """
    theories=tuple(t.fork() for t in theories)
    if len(theories)<2 or len({t.name for t in theories})!=len(theories):
        raise ValueError("fold needs at least two independently named theories")
    combined=Theory(" + ".join(t.name for t in theories))
    for t in theories:
        for f,sources in t.facts.items():
            for source in sorted(sources):combined.assert_fact(f,t.name+": "+source)
        for r in t.rules:combined.accept_rule(r)
    local=[t.closure(max_depth=max_depth) for t in theories]
    together=combined.closure(max_depth=max_depth)
    if len(together)>max_consequences:
        raise DiscoveryLimit("folded theory exceeded its consequence budget")
    result=[]
    def trace(p):
        if p is None:return []
        if p.rule is None:
            claimed=tuple(t.name for t in theories if p.claim in t.facts)
            return [Ingredient(p.claim,"assertion",claimed,p.source)]
        owners=tuple(t.name for t in theories if p.rule in t.rules)
        return [Ingredient(p.claim,"rule",owners,p.rule.name)]+[v for child in p.premises for v in trace(child)]
    keys=sorted({Atom(a.predicate,a.args,False) for p in [together]+local for a in p})
    for q in keys:
        before=tuple((t.name,t.status(q,p)) for t,p in zip(theories,local))
        statuses=[s for _,s in before];after=combined.status(q,together)
        defeated=tuple((t.name,p[a]) for t,p in zip(theories,local) for a in (q,q.opposite()) if a in p and a not in together)
        if after=="both" and "both" not in statuses:kind="new collision"
        elif after in ("supported","opposed") and all(s=="unknown" for s in statuses):kind="joint inference"
        elif defeated:kind="defeated inference"
        else:continue
        positive=together.get(q);negative=together.get(q.opposite())
        result.append(Precipitate(q,kind,before,after,positive,negative,tuple(dict.fromkeys(trace(positive)+trace(negative))),defeated))
    return combined,tuple(result)


def fold_pairs(theories,*,max_pairs=128,max_depth=None,max_consequences=4096):
    theories=tuple(theories)
    if len(theories)*(len(theories)-1)//2>max_pairs:
        raise DiscoveryLimit("theory pairing budget exceeded")
    return [(a.name,b.name,fold((a,b),max_depth=max_depth,max_consequences=max_consequences)[1])
            for a,b in combinations(theories,2)]
