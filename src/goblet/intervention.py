"""Reversible changes to a declared question field, not to its owner's beliefs.

Removal concerns direct commitments: a premise can still be inferred by a
different path. Both signs of each question use the same revision. A delta
also detects changed selected proofs or evidence when the answer stays put.
"""
from __future__ import annotations
from dataclasses import dataclass
from .propositions import Atom, Rule, Theory, Press, _questions, evaluate_press
from .coldstore import ColdTheory


@dataclass(frozen=True)
class QuestionChange:
    question: Atom
    before: str
    after: str
    proof_before: object
    proof_after: object
    counterproof_before: object
    counterproof_after: object
    sources_before: tuple
    sources_after: tuple
    counter_sources_before: tuple
    counter_sources_after: tuple
    direct_before: tuple[bool, bool]
    direct_after: tuple[bool, bool]

    @property
    def status_changed(self):
        return self.before != self.after

    @property
    def proof_changed(self):
        return (self.proof_before, self.counterproof_before,
                self.sources_before, self.counter_sources_before) != (
                self.proof_after, self.counterproof_after,
                self.sources_after, self.counter_sources_after)

    @property
    def changed(self):
        return self.status_changed or self.proof_changed or self.direct_before != self.direct_after

    def why(self):
        """Actual before/after proof lines for support and opposition."""
        return {label: p.lines() if p else [] for label,p in (
            ("support_before",self.proof_before),("support_after",self.proof_after),
            ("opposition_before",self.counterproof_before),
            ("opposition_after",self.counterproof_after))}


@dataclass(frozen=True)
class Intervention:
    before: Press
    after: Press
    changes: tuple[QuestionChange, ...]

    @property
    def changed(self):
        return tuple(c for c in self.changes if c.changed)


def intervene(theory, questions, *, assumptions=(), remove_premises=(),
              remove_sources=(), remove_rules=(), rules=(), at=None,
              max_depth=None, max_patterns=4096, max_warmed=None):
    """Compare a baseline to an ephemeral intervention.

    Sources may be accepted source descriptions (str), a specific
    (Atom, source description), or a cold archive record ID (int). A record
    ID removes that record's accepted evidence locally, never the original
    archive record. Rule removals accept names or exact Rule objects.
    Removals precede additions. Proposed rules enlarge the dependency field.
    For a warm Theory, only current state is available; cold theories also
    support historical revisions. No accepted fact, rule or journal changes.
    """
    questions=_questions(questions)
    assumptions=tuple(assumptions);remove_premises=frozenset(remove_premises)
    remove_sources=tuple(remove_sources);remove_rules=tuple(remove_rules);rules=tuple(rules)
    if any(not isinstance(a,Atom) or a.variables for a in (*assumptions,*remove_premises)):
        raise ValueError("intervention premises must be ground atoms")
    if any(not isinstance(r,Rule) for r in rules):
        raise ValueError("proposed rules must be Rule objects")
    if any(not isinstance(r,(str,Rule)) for r in remove_rules):
        raise ValueError("rule removals need a name or Rule")
    if any(not (isinstance(s,str) or type(s) is int or
                isinstance(s,tuple) and len(s)==2 and isinstance(s[0],Atom)
                and not s[0].variables and isinstance(s[1],str)) for s in remove_sources):
        raise ValueError("source removals need an accepted source, (atom,source), or archival record ID")
    if max_depth is not None and max_depth<0:
        raise ValueError("negative reasoning depth")

    def removed(a,source,record=None):
        return a in remove_premises or source in remove_sources or (a,source) in remove_sources or (
            record is not None and record in remove_sources)

    def retained(r):
        return r not in remove_rules and r.name not in remove_rules

    if isinstance(theory,ColdTheory):
        archive=theory.archive
        # Resolve the revision once. Union warming retains original rule
        # dependencies (including exceptions) and every proposed route.
        with archive.lock:
            field=archive.warm(theory.name,questions,at=at,extra_rules=rules,
                               max_patterns=max_patterns,max_warmed=max_warmed)
            existing=archive.rules(theory.name,at=field.revision)
        selected=set(field.theory.rules)
        base_rules=tuple(r for r in existing if r in selected)
        trial_rules=tuple(dict.fromkeys((*filter(retained,base_rules),*filter(lambda r:r in selected,rules))))
        full_evidence=field.evidence
        kept=tuple(e for e in full_evidence if not removed(e.statement,e.source,e.id))
        base=Theory(theory.name,((e.statement,e.source) for e in full_evidence),base_rules)
        trial=Theory(theory.name,((e.statement,e.source) for e in kept),trial_rules)
        rev=field.revision
    else:
        if at is not None:
            raise ValueError("a warm Theory does not retain historical revisions")
        if any(type(s) is int for s in remove_sources):
            raise ValueError("record IDs require a cold Theory")
        base=theory.fork()
        trial=Theory(base.name,((a,s) for a,src in base.facts.items() for s in src if not removed(a,s)),
                     (*filter(retained,base.rules),*rules))
        full_evidence=kept=();rev=None

    for a in assumptions:trial.assert_fact(a,"hypothetical premise, not observed")
    before=evaluate_press(base,questions,max_depth=max_depth,revision=rev,evidence=full_evidence)
    after=evaluate_press(trial,questions,max_depth=max_depth,revision=rev,evidence=kept)
    changes=[]
    for q in questions:
        n=q.opposite()
        changes.append(QuestionChange(q,before.status(q),after.status(q),
            before.proof(q),after.proof(q),before.proof(n),after.proof(n),
            before.sources(q),after.sources(q),before.sources(n),after.sources(n),
            (before.direct(q),before.direct(n)),(after.direct(q),after.direct(n))))
    return Intervention(before,after,tuple(changes))
