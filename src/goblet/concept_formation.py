"""Experimental concept splitting from contrary cases, not truth by induction.

A case is an independent local theory about an instantiated broad rule.
The contested rule is removed before any training labels are read.
Candidate distinctions come from already expressible factual properties,
not from the desired verdict or predicates that depend upon it.
"""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations, product
from collections import Counter
from .propositions import Atom, Rule, Theory, Proof


class DiscoveryLimit(RuntimeError):
    pass


@dataclass(frozen=True)
class Case:
    name: str
    theory: Theory
    bindings: dict[str,str]


@dataclass
class IndependentCase:
    case: Case
    result: str
    target: Atom
    facts: dict[Atom,Proof]
    proof: Proof | None
    counterproof: Proof | None

    @property
    def resolved(self):
        return self.result in ("supported","opposed")

    @property
    def direct_reference(self):
        p=self.proof if self.result=="supported" else self.counterproof if self.result=="opposed" else None
        return p is not None and p.rule is None


def _status(statement,proofs):
    return ("both" if statement.opposite() in proofs else "supported") if statement in proofs else ("opposed" if statement.opposite() in proofs else "unknown")


def _bindings(rule):
    return set().union(*(a.variables for a in rule.premises))


def _without_rule(theory,prototype):
    return Theory(theory.name,((f,s) for f,ss in theory.facts.items() for s in ss),
                  [r for r in theory.rules if r.name!=prototype.name and not r.equivalent(prototype)])


def independent(case, prototype):
    """Examine prior case evidence without allowing the proposed law to label itself."""
    variables=_bindings(prototype)
    if set(case.bindings)!=variables or any(not isinstance(v,str) or v.startswith("?") for v in case.bindings.values()):
        raise ValueError("case must bind all premise variables to concrete terms")
    t=_without_rule(case.theory,prototype);proofs=t.closure()
    q=prototype.conclusion.substitute(case.bindings)
    if any(_status(a.substitute(case.bindings),proofs)!="supported" for a in prototype.premises):
        result="out of scope"
    elif any(a.substitute(case.bindings) in t.facts and a.substitute(case.bindings).opposite() not in t.facts for a in prototype.unless):
        result="existing exception"
    else:result=_status(q,proofs)
    return IndependentCase(case,result,q,proofs,proofs.get(q),proofs.get(q.opposite()))


def _dependent_predicates(prototype,training):
    # A proxy verdict derived from the verdict isn't an independent
    # characteristic, even if it has a reassuringly different name.
    blocked={prototype.conclusion.predicate}
    rules=[r for row in training for r in row.case.theory.rules]
    changed=True
    while changed:
        previous=len(blocked)
        for r in rules:
            if any(p.predicate in blocked for p in r.premises+r.unless):
                blocked.add(r.conclusion.predicate)
        changed=len(blocked)!=previous
    return blocked


def _features(prototype,training,max_features):
    blocked=_dependent_predicates(prototype,training)
    features=set()
    for row in training:
        if not row.resolved:continue
        reverse={}
        for variable,constant in row.case.bindings.items():reverse.setdefault(constant,[]).append(variable)
        for claim,proof in row.facts.items():
            if proof.judgment or claim.predicate in blocked or not claim.args:continue
            if any(x not in reverse for x in claim.args):continue
            # Only case-bound variables, never a particular person's name
            # or an invented existential default. This permits relational
            # distinctions between several participants.
            for args in product(*(reverse[x] for x in claim.args)):
                f=Atom(claim.predicate,tuple(args),claim.negative)
                if f in prototype.premises or f.opposite() in prototype.premises:continue
                features.update((f,f.opposite()))
                if len(features)>max_features:raise DiscoveryLimit("too many independent feature patterns")
    return tuple(sorted(features))


@dataclass(frozen=True)
class Split:
    prototype: Rule
    guard: tuple[Atom,...]

    @property
    def concept(self):
        content=str(self.prototype.conclusion)+"|"+str(self.prototype.premises)+"|"+str(self.guard)
        # New symbol with an explicit definition; no claim to semantic
        # natural-language naming or existence outside its evidence.
        return Atom(self.prototype.conclusion.predicate+"_kind_"+sha256(content.encode()).hexdigest()[:10],
                    tuple(sorted(_bindings(self.prototype))))

    def rules(self):
        """Produce a signed intermediate concept, then competing judgments.

        Both halves use the same initial applicability premises. Explicit
        contrary grounds create the negative subtype; missing evidence
        does not. A conflicted subtype can yield both judgments.
        """
        r=self.prototype;k=self.concept
        positive=Rule("define "+str(k),r.premises+self.guard,k,"fact",r.unless)
        contrary=tuple(Rule("distinguish "+str(k)+" by "+str(a.opposite()),r.premises+(a.opposite(),),k.opposite(),"fact",r.unless)
                       for a in self.guard)
        return (positive,)+contrary+(
            Rule("apply positive subtype",(k,),r.conclusion,r.kind),
            Rule("apply contrary subtype",(k.opposite(),),r.conclusion.opposite(),r.kind))

    def predict(self,row):
        """An independent case's factual feature pattern, not its label."""
        if row.result in ("out of scope","existing exception"):return row.result
        b=row.case.bindings;pos=True;neg=False
        for feature in self.guard:
            a=feature.substitute(b)
            p=row.facts.get(a);n=row.facts.get(a.opposite())
            # Learned evaluative conclusions must not masquerade as
            # factual features. Absence of either is simply unknown.
            pos=pos and p is not None and not p.judgment
            neg=neg or n is not None and not n.judgment
        return "both" if pos and neg else "supported" if pos else "opposed" if neg else "unknown"

    def trial(self,row):
        """Prove the *proposed* judgment without including case verdicts.

        The trial contains only the existing applicability grounds,
        directly supported exceptions, and the selected factual conditions.
        It is an isolated Goblet theory, not a new assertion in the casebook.
        """
        r=self.prototype;b=row.case.bindings
        t=Theory("hypothesis: "+row.case.name,rules=self.rules())
        if row.result=="out of scope":return t
        # Do not accidentally install an opposite of the target as evidence.
        # A broad rule that directly contains its own conclusion is circular
        # and rejected before induction.
        for pattern in r.premises:
            a=pattern.substitute(b);p=row.facts.get(a)
            if p and not p.judgment and a not in (row.target,row.target.opposite()):
                t.assert_fact(a,p.source)
        original=_without_rule(row.case.theory,r)
        for pattern in r.unless:
            for a in (pattern.substitute(b),pattern.substitute(b).opposite()):
                if a in original.facts and a not in (row.target,row.target.opposite()):
                    for source in original.facts[a]:t.assert_fact(a,source)
        for pattern in self.guard:
            for a in (pattern.substitute(b),pattern.substitute(b).opposite()):
                p=row.facts.get(a)
                if p and not p.judgment and a not in (row.target,row.target.opposite()):
                    t.assert_fact(a,p.source)
        return t


@dataclass
class Discovery:
    prototype: Rule
    training: tuple[IndependentCase,...]
    cases_tested: int
    features: tuple[Atom,...]
    candidates: tuple[Split,...]
    reason: str
    direct_only: bool = True

    def validate(self,cases):
        """Evaluation is separate; validation labels are not in discovery."""
        cases=tuple(cases)
        if {c.name for c in cases}&{x.case.name for x in self.training}:
            raise ValueError("holdout case names must be new")
        old={tuple(sorted(x.case.bindings.items())) for x in self.training}
        new=[tuple(sorted(c.bindings.items())) for c in cases]
        if len(new)!=len(set(new)) or old&set(new):
            raise ValueError("holdout subjects must be distinct from training subjects")
        rows=tuple(independent(c,self.prototype) for c in cases)
        out=[]
        for split in self.candidates:
            details=[]
            for row in rows:
                predicted=split.predict(row)
                # Re-use actual inference for the generated concept.
                trial=split.trial(row);proofs=trial.closure()
                actual=trial.status(row.target,proofs)
                if row.result not in ("out of scope","existing exception") and actual!=predicted:
                    # A premise which is a judgment rather than independently
                    # factual is outside this deliberately narrow experiment.
                    predicted="unknown" if actual=="unknown" else "both"
                details.append(dict(case=row.case.name,independent=row.result,direct_reference=row.direct_reference,predicted=predicted,
                                    proof_found=actual,
                                    proof=proofs.get(row.target) or proofs.get(row.target.opposite())))
            resolved=[d for d in details if d["independent"] in ("supported","opposed") and (not self.direct_only or d["direct_reference"])]
            counts=Counter(d["independent"] for d in resolved)
            correct=sum(d["independent"]==d["predicted"] for d in resolved)
            errors=sum(d["predicted"] in ("supported","opposed") and d["independent"]!=d["predicted"] for d in resolved)
            unresolved=len(resolved)-correct-errors
            result="survived" if counts["supported"] and counts["opposed"] and correct==len(resolved) else "contradicted" if errors else "insufficient validation"
            out.append(dict(split=split,result=result,correct=correct,errors=errors,
                            unresolved=unresolved,unscored=len(details)-len(resolved),independent_counts=dict(counts),cases=details))
        return out


def discover(prototype,cases,*,max_features=64,max_width=2,max_candidates=4096,min_per_sign=2,direct_only=True):
    """Propose minimal fully supported distinctions, never modify any theory."""
    if not 1<=max_width<=3 or min_per_sign<1:raise ValueError("invalid discovery bounds")
    if not _bindings(prototype) or any(p.predicate==prototype.conclusion.predicate for p in prototype.premises+prototype.unless):
        raise ValueError("prototype must have variable-bearing, non-circular applicability")
    cases=tuple(cases)
    if len({c.name for c in cases})!=len(cases):raise ValueError("case names must be unique")
    if len({tuple(sorted(c.bindings.items())) for c in cases})!=len(cases):raise ValueError("training bindings must be independent cases")
    rows=tuple(independent(c,prototype) for c in cases)
    labels=[r for r in rows if r.resolved and (not direct_only or r.direct_reference)]
    counts=Counter(r.result for r in labels)
    if counts["supported"]<min_per_sign or counts["opposed"]<min_per_sign:
        return Discovery(prototype,rows,0,(),(),"insufficient independently resolved opposing cases",direct_only)
    features=_features(prototype,labels,max_features)
    tested=0;found=[]
    for width in range(1,max_width+1):
        for guard in combinations(features,width):
            if any(a.opposite() in guard for a in guard):continue
            if any(set(s.guard)<=set(guard) for s in found):continue
            tested+=1
            if tested>max_candidates:raise DiscoveryLimit("candidate distinction budget exhausted")
            split=Split(prototype,guard)
            if all(split.predict(row)==row.result for row in labels):
                # A fitting feature is only a candidate. The generated rule
                # must also reproduce each *known* training judgment when
                # actually run without the training verdict.
                if all(split.trial(row).status(row.target)==row.result for row in labels):found.append(split)
    return Discovery(prototype,rows,tested,features,tuple(found),
                     "candidate distinctions" if found else "no supported separation in the available vocabulary",direct_only)
