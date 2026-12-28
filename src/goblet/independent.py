"""Two grounds, not merely two routes through the same assertion.

This is an observer-local, bounded search over simple proof trees.  A source
name in a warm Theory is an explicitly supplied identity, not an investigation
of its real origin.  Cold records additionally expose their original source
and event when the observer actually has access to that provenance.  Opaque
reports can establish shared record identity but cannot certify independence.
"""
from __future__ import annotations
from dataclasses import dataclass
from .coldstore import ColdTheory, FieldLimitExceeded, dependency_field
from .propositions import Atom, Proof, bind


@dataclass(frozen=True)
class Ground:
    claim: Atom
    source: str
    record: int | None = None
    original_source: str | None = None
    event: str | None = None
    opaque: bool = False

    @property
    def keys(self):
        keys = {('source', self.source)}
        if self.record is not None:
            keys.add(('record', self.record))
        if self.original_source:
            keys.add(('source', self.original_source))
        if self.event:
            keys.add(('event', self.event))
        return frozenset(keys)


@dataclass(frozen=True)
class GroundedProof:
    proof: Proof
    grounds: frozenset[Ground]
    claims: frozenset[Atom]

    @property
    def keys(self):
        return frozenset(k for g in self.grounds for k in g.keys)

    @property
    def opaque(self):
        return any(g.opaque for g in self.grounds)


@dataclass(frozen=True)
class Independence:
    status: str
    first: GroundedProof | None = None
    alternate: GroundedProof | None = None
    examined: int = 0
    revision: int | None = None

    @property
    def shared(self):
        return self.first.keys & self.alternate.keys if self.first and self.alternate else frozenset()


class _SearchLimit(Exception):
    pass


def independent_grounds(theory, question, *, max_depth=8, max_paths=10000,
                        max_patterns=4096, max_warmed=4096):
    """Find two proofs of one signed question with disjoint known grounds.

    Search does not withdraw facts (which could erroneously enable an exception).
    It preserves globally accepted local exceptions throughout.  The statuses
    independent, shared, uncertain-provenance, no-alternative, unsupported and
    budget-exhausted describe this bounded search, not world truth.  Shared
    means two actual routes share a known ground; uncertain-provenance means
    disjoint accessible identities but at least one origin is opaque.  There
    is deliberately no rule-name exclusion: the same rule can have two genuine
    grounds, and different names can conceal one repeated rumour.
    """
    if question.variables or max_depth < 0 or max_paths < 1:
        raise ValueError('ground question and positive search budget required')
    revision = None
    try:
        if isinstance(theory, ColdTheory):
            field = theory.archive.warm(theory.name, (question,),
                                        max_patterns=max_patterns, max_warmed=max_warmed)
            revision = field.revision
            local = field.theory
            grounds = [Ground(e.statement, e.source, e.id, e.original_source,
                              e.event, e.original_source is None or
                              e.method == 'inference' or
                              e.source == 'hypothetical premise, not observed') for e in field.evidence]
        else:
            patterns, selected = dependency_field((question,), theory.rules, max_patterns=max_patterns)
            from .propositions import Theory
            grounds = []
            for a,sources in theory.facts.items():
                if not any(p.signature == (a.predicate,a.negative,len(a.args)) and
                           all(v is None or v == x for v,x in zip(p.args,a.args)) for p in patterns):
                    continue
                for source in sorted(sources):
                    if max_warmed is not None and len(grounds) >= max_warmed:
                        raise FieldLimitExceeded('relevant evidence exceeded its warming budget')
                    grounds.append(Ground(a,source,opaque=source == 'hypothetical premise, not observed'))
            local = Theory(theory.name,((g.claim,g.source) for g in grounds),selected)
    except FieldLimitExceeded:
        return Independence('budget-exhausted')

    paths = {}
    examined = 0
    first = shared = uncertain = None

    def spend():
        nonlocal examined
        if examined >= max_paths:
            raise _SearchLimit
        examined += 1

    def add(path):
        nonlocal first, shared, uncertain
        group = paths.setdefault(path.proof.claim, {})
        # Proof and actual selected grounds distinguish routes, even if one
        # directly asserted fact has been received by multiple routes.
        key = (path.proof, path.grounds)
        if key in group:
            return None
        if path.proof.claim == question:
            if first is None:
                first = path
            for old in group.values():
                spend()
                if old.keys & path.keys:
                    shared = shared or (old,path)
                elif old.opaque or path.opaque:
                    uncertain = uncertain or (old,path)
                else:
                    return Independence('independent',old,path,examined,revision)
        group[key] = path
        return None

    def result(status, pair=None):
        a,b = pair or (first,None)
        return Independence(status,a,b,examined,revision)

    try:
        for g in grounds:
            spend()
            found = add(GroundedProof(Proof(g.claim,g.source),frozenset((g,)),frozenset((g.claim,))))
            if found:
                return found
        for depth in range(1,max_depth+1):
            index = {}
            for a, options in paths.items():
                index.setdefault((a.predicate,a.negative,len(a.args)),[]).extend(options.values())
            changed = False
            for rule in local.rules:
                chains = [({},())]
                for premise in rule.premises:
                    next_chains = []
                    for bindings, chain in chains:
                        for p in index.get((premise.predicate,premise.negative,len(premise.args)),()):
                            spend()
                            unified = bind(premise,p.proof.claim,bindings)
                            if unified is not None:
                                next_chains.append((unified,chain+(p,)))
                    chains = next_chains
                    if not chains:
                        break
                for bindings, chain in chains:
                    spend()
                    if max(p.proof.depth for p in chain) != depth-1:
                        continue
                    if any(a.substitute(bindings) in local.facts and a.substitute(bindings).opposite() not in local.facts for a in rule.unless):
                        continue
                    c = rule.conclusion.substitute(bindings)
                    used = frozenset().union(*(p.claims for p in chain))
                    if c in used:
                        continue
                    proof = Proof(c,rule.name,rule,tuple(p.proof for p in chain))
                    path = GroundedProof(proof,frozenset().union(*(p.grounds for p in chain)),used|{c})
                    prior = len(paths.get(c,{}))
                    found = add(path)
                    if found:
                        return found
                    changed = changed or len(paths[c]) > prior
            if not changed:
                break
    except _SearchLimit:
        return result('budget-exhausted',uncertain or shared)
    if uncertain:
        return result('uncertain-provenance',uncertain)
    if shared:
        return result('shared',shared)
    return result('no-alternative' if first else 'unsupported')
