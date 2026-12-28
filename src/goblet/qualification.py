"""Contrast accepted cases and propose a *narrower* law without installing it.

No invented properties or closed-world negatives: all distinguishing predicates
come from the caller's vocabulary or from existing local proof leaves. A
contrary normative judgment is recorded as such, not a factual refutation.
"""
from __future__ import annotations
from dataclasses import dataclass
from itertools import combinations, product
from collections import Counter
from inspect import signature
from .propositions import Atom, Rule, Proof
from .concept_formation import DiscoveryLimit


@dataclass(frozen=True)
class Evidence:
    status: str
    proof: Proof | None
    counterproof: Proof | None
    sources: tuple = ()
    counter_sources: tuple = ()
    root_ids: tuple[tuple[str,str],...] = ()
    counter_root_ids: tuple[tuple[str,str],...] = ()
    roots_known: bool = False
    counter_roots_known: bool = False


@dataclass(frozen=True)
class Case:
    bindings: tuple[tuple[str,str],...]
    target: Atom
    classification: str
    verdict: Evidence
    premises: tuple[Evidence,...]
    features: tuple[tuple[Atom,Evidence],...]
    revision: int | None = None

    @property
    def values(self):
        return dict(self.bindings)

    def feature(self, pattern):
        return dict(self.features)[pattern]


@dataclass(frozen=True)
class Distinction:
    guard: tuple[Atom,...]
    rule: Rule
    training: tuple[tuple[Case,str],...]
    validation: tuple[tuple[Case,str],...]
    result: str
    provenance: str = "not evaluated"


@dataclass(frozen=True)
class Contrast:
    prototype: Rule
    cases: tuple[Case,...]
    features: tuple[Atom,...]
    queries: int
    records_warmed: int = 0


@dataclass(frozen=True)
class Qualification:
    prototype: Rule
    contrast: Contrast
    training_count: int
    candidates: tuple[Distinction,...]
    tested: int
    reason: str


def _variables(rule):
    return set().union(*(p.variables for p in rule.premises))


def _excluded(theory, rule):
    return {rule.name}|{r.name for r in theory.rules if r.equivalent(rule)}


def _bindings(rule, cases, max_cases):
    keys=_variables(rule);rows=[];seen=set()
    for case in cases:
        if len(rows)>=max_cases:raise DiscoveryLimit("case budget exhausted")
        if set(case)!=keys or any(not isinstance(v,str) or v.startswith("?") for v in case.values()):
            raise ValueError("each case must bind every premise variable to a concrete term")
        row=tuple(sorted(case.items()))
        if row in seen:raise ValueError("cases must have distinct bindings")
        seen.add(row);rows.append(row)
    return tuple(rows)


def cases_for(theory, rule, domains=None, *, max_cases=128, binding_budget=4096, evidence_budget=4096):
    """Generate a bounded field from either explicit domains or local FIND.

    Without domains, joins known signed premise instances (including
    contested and opposed instances), rather than guessing missing bindings.
    Full premise status is assessed again in CONTRAST.
    """
    variables=sorted(_variables(rule))
    if domains is not None:
        sizes=1;values=[]
        for v in variables:
            pool=tuple(dict.fromkeys(domains[v]));sizes*=len(pool)
            if sizes>max_cases:raise DiscoveryLimit("case field exceeds budget")
            values.append(pool)
        return tuple(dict(zip(variables,row)) for row in product(*values))
    exclude=_excluded(theory,rule);paths=[{}];work=0
    params=signature(theory.find).parameters
    kwargs=dict(exclude=exclude,max_matches=binding_budget)
    if 'max_warmed' in params:kwargs['max_warmed']=evidence_budget
    if 'max_patterns' in params:kwargs['max_patterns']=evidence_budget
    for premise in rule.premises:
        rows=theory.find(premise,**kwargs);next_paths={}
        for b in paths:
            for match in rows:
                work+=1
                if work>binding_budget:raise DiscoveryLimit("case binding budget exhausted")
                bindings=match.bindings
                if any(v in b and b[v]!=x for v,x in bindings.items()):continue
                merged=b|bindings;next_paths[tuple(sorted(merged.items()))]=merged
                if len(next_paths)>max_cases:raise DiscoveryLimit("case field exceeds budget")
        paths=list(next_paths.values())
    return tuple(paths)


def _press(theory, questions, exclude, budget):
    kwargs={'exclude':exclude}
    supported=signature(theory.press).parameters
    if 'max_warmed' in supported:kwargs['max_warmed']=budget
    if 'max_patterns' in supported:kwargs['max_patterns']=budget
    return theory.press(questions,**kwargs)


def _root_ids(theory, proof, records, archived):
    """Identify locally accessible verdict roots, not latent record origins.

    A report with a masked origin cannot establish source independence, even
    if its access labels differ. The original record ID is not a substitute
    for a known source: a rumour can generate many record IDs.
    """
    if proof is None:return (),False
    def leaves(p):
        if p.rule is None:return {p.claim}
        return set().union(*(leaves(x) for x in p.premises))
    def named(source):
        return isinstance(source,str) and source.strip() and source.strip().casefold() not in {
            "unknown","opaque","anonymous","unspecified","unattributed","?","none"}
    identities=set();known=True
    for claim in leaves(proof):
        if archived:
            accepted=[r for r in records if r.statement==claim]
            if not accepted:known=False
            for r in accepted:
                # The archive masks original_source/event for indirect access.
                # Use only visible local source and visible event labels.
                if not named(r.source):known=False
                else:identities.add(("source",r.source.strip()))
                if r.original_source is None:known=False
                if named(r.event):identities.add(("event",r.event.strip()))
        else:
            accepted=theory.direct_sources(claim) if hasattr(theory,"direct_sources") else ()
            if not accepted:known=False
            for source in accepted:
                if named(source):identities.add(("source",source.strip()))
                else:known=False
    return tuple(sorted(identities)),known and bool(identities)


def _evidence(press, atom, theory=None):
    proof,counter=press.proof(atom),press.proof(atom.opposite())
    sources,counter_sources=press.sources(atom),press.sources(atom.opposite())
    roots,known=_root_ids(theory,proof,sources,press.revision is not None) if theory is not None else ((),False)
    opposite,opposite_known=_root_ids(theory,counter,counter_sources,press.revision is not None) if theory is not None else ((),False)
    return Evidence(press.status(atom),proof,counter,sources,counter_sources,roots,opposite,known,opposite_known)


def _classify(premises, verdict, exceptions):
    if any(exceptions):return "explicit exception"
    if any(x.status=='opposed' for x in premises):return "inapplicable"
    if any(x.status=='unknown' for x in premises):return "insufficient premises"
    if any(x.status=='both' for x in premises):return "contested premises"
    if verdict.status=='unknown':return "open question"
    if verdict.status=='both':return "contested conclusion"
    proof=verdict.proof if verdict.status=='supported' else verdict.counterproof
    if verdict.status=='supported':return "judgment support" if proof.judgment else "supporting case"
    return "competing judgment" if proof.judgment else "counterexample"


def _grounded_atoms(proof):
    # Non-judgment subproofs can appear below a normative conclusion.
    if proof is None:return ()
    return (() if proof.judgment else (proof.claim,))+tuple(a for p in proof.premises for a in _grounded_atoms(p))


def _blocked(theory,rule):
    block={rule.conclusion.predicate}
    while True:
        new=block|{r.conclusion.predicate for r in theory.rules if any(p.predicate in block for p in r.premises+r.unless)}
        if new==block:return block
        block=new


def _features(theory,rule,rows,features,max_features,*,discover_vocabulary,derive_features):
    blocked=_blocked(theory,rule);out=set();variables=sorted(_variables(rule))
    def add(a):
        if not a.args or not a.variables or not a.variables<=set(variables) or a.predicate in blocked:return
        if any(a==p or a.opposite()==p for p in rule.premises+rule.unless):return
        out.update((a,a.opposite()))
        if len(out)>max_features:raise DiscoveryLimit("feature budget exhausted")
    for a in features:add(a)
    for row in rows if derive_features else ():
        reverse={}
        for var,val in row.values.items():reverse.setdefault(val,[]).append(var)
        for e in (*row.premises,row.verdict):
            for proof in (e.proof,e.counterproof):
                for a in _grounded_atoms(proof):
                    # Lift only existing case-bound values. Never invent a
                    # new quantified witness or a case-specific proper noun.
                    if not all(x in reverse for x in a.args):continue
                    for args in product(*(reverse[x] for x in a.args)):add(Atom(a.predicate,args,a.negative))
    if discover_vocabulary and hasattr(theory,'vocabulary'):
        for predicate,arity in theory.vocabulary():
            if predicate in blocked or arity<1:continue
            for args in product(variables,repeat=arity):
                add(Atom(predicate,args))
    return tuple(sorted(out))


def contrast(theory,rule,cases,*,features=(),discover_vocabulary=True,derive_features=True,
             max_cases=128,max_features=64,max_queries=4096,evidence_budget=4096):
    """Inspect signed local evidence for concrete instances of a prototype.

    Excludes all accepted equivalent versions of the broad rule. Cases and
    candidate features use the same local press contract, including cold
    theories; no hypothetical premises are installed. Every cell carries
    the actual proof and counterproof (and archive records where available).
    """
    rows=_bindings(rule,cases,max_cases)
    if not rows:return Contrast(rule,(),(),0)
    exclude=_excluded(theory,rule);out=[];queries=0;records_warmed=0
    revision=None
    def asked(qs):
        nonlocal queries,revision,records_warmed
        qs=tuple(dict.fromkeys(qs));queries+=len(qs)
        if queries>max_queries:raise DiscoveryLimit("question budget exhausted")
        p=_press(theory,qs,exclude,evidence_budget)
        records_warmed+=len(p.evidence)
        if records_warmed>evidence_budget:raise DiscoveryLimit("cumulative evidence budget exhausted")
        if revision is not None and p.revision!=revision:raise DiscoveryLimit("local evidence changed during trial")
        revision=p.revision
        return p
    for row in rows:
        b=dict(row);q=rule.conclusion.substitute(b)
        ps=tuple(p.substitute(b) for p in rule.premises)
        ex=tuple(p.substitute(b) for p in rule.unless)
        press=asked((*ps,q,*ex));verdict=_evidence(press,q,theory);premises=tuple(_evidence(press,p) for p in ps)
        classification=_classify(premises,verdict,[press.direct(a) and not press.direct(a.opposite()) for a in ex])
        out.append(Case(row,q,classification,verdict,premises,(),press.revision))
    patterns=_features(theory,rule,out,features,max_features,discover_vocabulary=discover_vocabulary,derive_features=derive_features)
    if patterns:
        updated=[]
        for row in out:
            ground=tuple(p.substitute(row.values) for p in patterns)
            press=asked(ground)
            vals=[]
            for p,a in zip(patterns,ground):
                vals.append((p,_evidence(press,a)))
            updated.append(Case(row.bindings,row.target,row.classification,row.verdict,row.premises,tuple(vals),row.revision))
        out=updated
    return Contrast(rule,tuple(out),patterns,queries,records_warmed)


def _label(case,rule):
    if case.classification=="supporting case":return "support"
    if rule.kind=="judgment" and case.classification=="judgment support":return "support"
    if case.classification=="counterexample":return "oppose"
    if rule.kind=="judgment" and case.classification=="competing judgment":return "oppose"
    return "unscored"


def _provenance(training,heldout,rule):
    # Repeated auxiliary bindings are already one verdict; do not mistake
    # their repeated identical proof roots for multiple sources. Across
    # distinct target verdicts every resolved reference must be independent
    # to the extent that the observer's accessible evidence establishes it.
    seen=set();roots=set();opaque=False;shared=False
    if not any(_label(c,rule)!="unscored" for c in heldout):return "no held-out verdicts"
    for case in (*training,*heldout):
        label=_label(case,rule)
        if label=="unscored" or case.target in seen:continue
        seen.add(case.target)
        verdict=case.verdict
        ids,known=(verdict.root_ids,verdict.roots_known) if label=="support" else (verdict.counter_root_ids,verdict.counter_roots_known)
        if roots&set(ids):shared=True
        roots.update(ids)
        if not known:opaque=True
    if shared:return "shared verdict roots"
    if opaque:return "opaque verdict roots"
    return "distinct local verdict roots"


def _guard(case,guard):
    cells=[case.feature(p) for p in guard]
    # A normative proof cannot masquerade as a descriptive condition.
    if any(e.status=='both' for e in cells):return "contested"
    if any(e.status=='opposed' and e.counterproof is not None and not e.counterproof.judgment for e in cells):
        return "explicitly outside"
    if all(e.status=='supported' and e.proof is not None and not e.proof.judgment for e in cells):
        return "inside"
    return "unknown"


def _score(case,rule,guard):
    label=_label(case,rule);prediction=_guard(case,guard)
    if label=="unscored":return "unscored:"+prediction
    if (label,prediction) in (("support","inside"),("oppose","explicitly outside")):return "fits"
    if (label,prediction) in (("support","explicitly outside"),("oppose","inside")):return "conflict"
    return "unresolved"


def qualify(theory,rule,training,*,holdout=(),features=(),discover_vocabulary=True,max_width=2,
            min_per_sign=2,max_cases=128,max_features=64,max_candidates=4096,max_queries=4096,
            evidence_budget=4096):
    """Propose conjunctive refinements and test on separately named cases.

    Explicit contrary descriptive grounds must exclude every independently
    opposed training case. Unknown is a failure to discriminate, never an
    implicit exception. Held-out cases cannot contribute features or training
    labels. A refinement says nothing about subjects outside its scope.
    """
    if not 1<=max_width<=3 or min_per_sign<1:raise ValueError("invalid qualification bounds")
    if not _variables(rule) or any(p.predicate==rule.conclusion.predicate for p in rule.premises+rule.unless):
        raise ValueError("qualification needs a non-circular variable-bearing rule")
    train=_bindings(rule,training,max_cases)
    held=_bindings(rule,holdout,max_cases-len(train))
    if set(train)&set(held):raise ValueError("holdout cases overlap training")
    train_targets={rule.conclusion.substitute(dict(b)) for b in train}
    held_targets={rule.conclusion.substitute(dict(b)) for b in held}
    if train_targets&held_targets:raise ValueError("holdout repeats a training conclusion")
    first=contrast(theory,rule,map(dict,train),features=features,discover_vocabulary=discover_vocabulary,
                   max_cases=max_cases,max_features=max_features,max_queries=max_queries,evidence_budget=evidence_budget)
    # A single verdict with different auxiliary-variable bindings is still
    # one case, not repeated independent confirmation.
    counts=Counter(label for label,_ in {(_label(c,rule),c.target) for c in first.cases})
    if counts["support"]<min_per_sign or counts["oppose"]<min_per_sign:
        return Qualification(rule,first,len(train),(),0,"insufficient independently resolved opposing cases")
    # Holdout features are restricted exactly to training vocabulary. The
    # feature discovery used to construct the first contrast never sees them.
    second=contrast(theory,rule,map(dict,held),features=first.features,max_cases=max_cases,discover_vocabulary=False,derive_features=False,
                    max_features=max_features,max_queries=max_queries-first.queries,evidence_budget=evidence_budget-first.records_warmed)
    if first.cases and second.cases and first.cases[0].revision!=second.cases[0].revision:
        raise DiscoveryLimit("local evidence changed between case fields")
    all_cases=Contrast(rule,first.cases+second.cases,first.features,first.queries+second.queries,first.records_warmed+second.records_warmed)
    provenance=_provenance(first.cases,second.cases,rule)
    tested=0;found=[]
    for width in range(1,max_width+1):
        for guard in combinations(first.features,width):
            if any(a.opposite() in guard for a in guard):continue
            if any(set(d.guard)<=set(guard) for d in found):continue
            tested+=1
            if tested>max_candidates:raise DiscoveryLimit("qualification candidate budget exhausted")
            taught=tuple((c,_score(c,rule,guard)) for c in first.cases)
            if any(s!="fits" for c,s in taught if _label(c,rule)!="unscored"):continue
            validation=tuple((c,_score(c,rule,guard)) for c in second.cases)
            scored=[(c,s) for c,s in validation if _label(c,rule)!="unscored"]
            n=Counter(label for label,_ in {(_label(c,rule),c.target) for c,s in scored})
            result="contradicted" if any(s=="conflict" for c,s in scored) else (
                   "validated" if n["support"] and n["oppose"] and all(s=="fits" for c,s in scored) and provenance=="distinct local verdict roots" else "provisional")
            narrowed=Rule(rule.name+" / "+" & ".join(map(str,guard)),rule.premises+guard,rule.conclusion,rule.kind,rule.unless)
            found.append(Distinction(guard,narrowed,taught,validation,result,provenance))
    return Qualification(rule,all_cases,len(train),tuple(found),tested,
                         "candidate qualifications" if found else "no explicit supported distinction")
