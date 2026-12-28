"""A bounded dispute, with a stack of questions instead of repeated speeches.

No participant sees another participant's private theory. Public moves expose
only statements, proof steps, or counterexamples the speaker can derive.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from itertools import product
from .engagement import Participant, Situation, Move
from .propositions import Atom, Proof, Rule, restrict, probe_rule, bind


@dataclass(frozen=True)
class Exchange:
    actor: str
    kind: str
    question: Atom
    text: str
    proof: Proof | None = None
    rule: Rule | None = None
    candidate: Rule | None = None
    evidence: tuple[Proof, ...] = ()
    obstacle: Atom | None = None
    obstacle_kind: str | None = None


@dataclass(frozen=True)
class Revision:
    old: Rule
    replacement: Rule | None
    counterexamples: tuple[Atom, ...]
    supporting_cases: tuple[Atom, ...]


def _domains(theory, rule):
    # All substitutions are made from locally known constants. No foreign facts.
    values = sorted(theory.constants())
    return {v: values for v in sorted(set().union(*(p.variables for p in rule.premises)))}


def _observations(theory, rule, budget=4096):
    domains = _domains(theory, rule)
    count = 1
    for d in domains.values():
        count *= len(d)
    if count > budget:
        return None
    return probe_rule(theory, rule, domains)


def revise_rule(theory, rule, *, budget=4096):
    """Respond to a locally accepted, independently supported counterexample.

    Add at most one *observed* differentiating condition. A restriction needs
    independent supporting cases, no known counterexample or contested case.
    Open cases remain open. If no restriction qualifies, suspend the old rule.
    Untrusted reports never become counterexamples merely by being reported.
    """
    # A contrary moral/legal judgment is not an empirical falsification.
    if rule.kind == "judgment" or rule not in theory.rules:
        return None
    rows = _observations(theory, rule, budget)
    if rows is None:
        return None
    bad = [(b, q) for b, kind, q in rows if kind == "counterexample"]
    good = [(b, q) for b, kind, q in rows if kind == "supporting case"]
    if not bad:
        return None
    equivalent={r.name for r in theory.rules if r.equivalent(rule)}
    independent = theory.closure(exclude=equivalent | {rule.name})
    candidates = set()
    variables = sorted(set().union(*(p.variables for p in rule.premises)))
    # Lift a witnessed predicate of a supporting case using the same bindings.
    # Avoid unrelated constants and new variables; repeated values are ambiguous.
    for binding, _ in good:
        for fact in independent:
            if not fact.args:
                continue
            choices = [[v for v in variables if binding[v] == a] for a in fact.args]
            if not all(choices):
                continue
            for args in product(*choices):
                condition = Atom(fact.predicate, args, fact.negative)
                if condition in rule.premises or condition == rule.conclusion:
                    continue
                # Must discriminate positively: the counterexample must support
                # the explicit opposite, not simply lack the desired property.
                if not all(theory.status(condition.substitute(b), independent) == "opposed" for b, _ in bad):
                    continue
                candidates.add(condition)
    valid = []
    for condition in sorted(candidates):
        candidate = restrict(rule, rule.name + " / " + str(condition), condition)
        domains = _domains(theory, candidate)
        checked = probe_rule(theory, candidate, domains, exclude=equivalent | {rule.name})
        supporting = tuple(sorted({q for _, k, q in checked if k == "supporting case"}))
        if supporting and not any(k in ("counterexample", "contested premises", "contested conclusion") for _, k, _ in checked):
            valid.append((len(supporting), str(condition), candidate, supporting))
    for accepted in theory.rules[:]:
        if accepted.name in equivalent:theory.withdraw_rule(accepted)
    best = sorted(valid, key=lambda x: (-x[0], x[1]))[0] if valid else None
    if best:
        theory.accept_rule(best[2])
    return Revision(rule, best[2] if best else None,
                    tuple(sorted({q for _, q in bad})), best[3] if best else ())


@dataclass
class _Issue:
    question: Atom
    speaker: int
    stage: str = "present"
    proof: Proof | None = None
    attempted: set[Proof] = field(default_factory=set)
    blocked: set[str] = field(default_factory=set)
    inspected: set[Atom] = field(default_factory=set)
    active_premise: Atom | None = None
    child_result: bool | None = None
    counterproof: Proof | None = None
    counterpremises: tuple[Proof, ...] = ()


class Dialogue:
    """Two-party, resumable conversation. One public turn per step.

    A shared practical proposal is not executed here. Disputes can end in
    disagreement, lack of evidence, concession, fatigue or negotiated proposal.
    """
    def __init__(self, situation: Situation, first: Participant, second: Participant, *, max_turns=32):
        if first.name == second.name:
            raise ValueError("participants need distinct identities")
        self.situation = situation
        self.people = (first, second)
        self.stack = [_Issue(situation.question, 0)]
        self.max_turns = max_turns
        self.history: list[Exchange] = []
        self.revisions: list[Revision] = []
        self.outcome: str | None = None
        self.proposal: str | None = None
        self._fallback_done = False
        self._counterclaim_done = False
        self.resolution: Atom | None = None

    def _say(self, p, kind, q, text, *, proof=None, rule=None, candidate=None, evidence=(), cost=1, obstacle=None, obstacle_kind=None):
        p.attention -= min(p.attention, cost)
        x = Exchange(p.name, kind, q, text, proof, rule, candidate, evidence, obstacle, obstacle_kind)
        self.history.append(x)
        return x

    def _finish(self, success, outcome):
        finished=self.stack.pop()
        if self.stack:
            self.stack[-1].child_result = success
        else:
            self.outcome = outcome
            if success:self.resolution=finished.question

    def _available(self, p, q):
        if p.willingness <= 0:
            self._finish(False, "refused")
            return self._say(p, "refuse", q, "I won't discuss " + str(q), cost=0)
        if p.attention <= 0:
            # Preserve focus; caller can replenish attention and resume.
            self.outcome = "postponed"
            return self._say(p, "postpone", q, "Not now.", cost=0)
        return None

    def resume(self):
        if self.outcome == "postponed":
            self.outcome = None
            return True
        return False

    def _press(self, p, questions, exclude=()):
        return p.theory.press(questions,max_depth=min(p.depth,p.attention),exclude=exclude)

    def _offer(self, issue, p):
        q=issue.question
        proofs=self._press(p,(q,),issue.blocked).proofs
        # The proponent can try a different derivation once an inference fails.
        proof=proofs.get(q)
        if proof and p.theory.status(q,proofs)=="both" and proof.rule and proof.rule.kind=="judgment":
            self._finish(False,"contested")
            return self._say(p,"conflict",q,"I have grounds both ways: "+str(q)+" and "+str(q.opposite())+".",proof=proof,evidence=(proofs[q.opposite()],))
        if proof is None or proof in issue.attempted or p.theory.status(q, proofs) == "both":
            # At the opening, an advocate may actually hold the negative
            # position. Don't mistake "can prove not-X" for no opinion on X.
            if len(self.stack)==1 and not self.history and proofs.get(q.opposite()) and proof is None:
                issue.question=q.opposite()
                return self._offer(issue,p)
            self._finish(False, "unresolved")
            if proof is None and p.attention>=2 and not p.false_avowal:
                # A failed inference may still identify one useful next question.
                # No other person's theory is read, and the suggested premise
                # is not asserted or accepted as testimony.
                audit=p.theory.why_not(q,max_depth=min(p.depth,p.attention),
                                       max_branches=min(8,p.attention),exclude=issue.blocked)
                ranked=[]
                for route in audit.routes:
                    if not route.grounded or route.reason=="budget exhausted":continue
                    supported=sum(x.status in ("supported","both") for x in route.premises)
                    if not supported and any(k not in route.rule.conclusion.variables for k,_ in route.bindings):continue
                    for x in route.exceptions:
                        if x.decisive_exception:ranked.append((-supported,0,x.claim,"exception"))
                    for x in route.premises:
                        if x.status in ("unknown","opposed"):ranked.append((-supported,1,x.claim,x.status))
                if ranked:
                    _,_,a,kind=min(ranked)
                    text=({"exception":"That route is blocked by ","opposed":"My grounds oppose ","unknown":"I would need to establish "}[kind]+str(a)+".")
                    return self._say(p,"unresolved",q,text,obstacle=a,obstacle_kind=kind)
            return self._say(p, "unresolved", q, "I cannot establish " + str(q) + " on those grounds.")
        issue.attempted.add(proof)
        if p.false_avowal:
            public = q.opposite()
            self.people[1-issue.speaker].hear(Move(p.name,"assertion",str(public),claim=public,misstatement=True))
            self._finish(False, "misstatement")
            return self._say(p, "assertion", public, "I maintain " + str(public) + ".")
        issue.proof=proof
        issue.inspected.clear()
        issue.stage="respond"
        if proof.rule:
            return self._say(p,"proof",q,str(q)+" because "+", ".join(str(x.claim) for x in proof.premises)+".",proof=proof,cost=max(1,proof.depth))
        return self._say(p,"testimony",q,"My grounds are "+proof.source+" for "+str(q)+".",proof=proof)

    def _accept(self, p, speaker, proof):
        # Only the explicit public claim, never every fact behind it.
        p.hear(Move(speaker.name,"assertion",str(proof.claim),claim=proof.claim))
        return p.accept_testimony(speaker.name,proof.claim)

    def _objection(self, issue, defender, critic):
        q=issue.question
        proof=issue.proof
        bindings={}
        if proof.rule:
            for pattern,actual in zip(proof.rule.premises,proof.premises):
                bindings=bind(pattern,actual.claim,bindings)
        exceptions=tuple(a.substitute(bindings) for a in proof.rule.unless) if proof.rule else ()
        press=self._press(critic,(q,*(p.claim for p in proof.premises),*exceptions))
        local=press.proofs
        status=press.status(q)
        if status == "supported":
            if critic.false_avowal:
                public=q.opposite()
                defender.hear(Move(critic.name,"assertion",str(public),claim=public,misstatement=True))
                self._finish(False,"misstatement")
                return self._say(critic,"assertion",public,"I maintain "+str(public)+".")
            self._finish(True, "agreed")
            return self._say(critic,"concede",q,"I accept "+str(q)+".")
        if not proof.rule:
            if status=="unknown" and self._accept(critic,defender,proof):
                self._finish(True,"agreed")
                return self._say(critic,"accept_testimony",q,"I take your word for "+str(q)+".")
            self._finish(False,"disagreed" if status in ("opposed","both") else "unresolved")
            return self._say(critic,"disagree" if status in ("opposed","both") else "unresolved",q,"I cannot accept your account of "+str(q)+".",proof=local.get(q.opposite()))
        rule=proof.rule
        if proof.depth>min(critic.depth,critic.attention):
            # The listener can request a single missing step without purporting
            # to have evaluated the complete chain or its full generalization.
            premise=next((p for p in proof.premises if critic.theory.status(p.claim,local)!='supported' and p.claim not in issue.inspected),None)
            if premise is not None:
                issue.active_premise=premise.claim
                issue.stage="await_child"
                self.stack.append(_Issue(premise.claim,issue.speaker))
                return self._say(critic,"clarify",premise.claim,"Can we take this one step at a time? Why "+str(premise.claim)+"?")
            self._finish(False,"unresolved")
            return self._say(critic,"limited",q,"I cannot hold all these steps together.")
        # A shared rule can still be challenged by an independent case.
        # Explicitly disclosed exceptions defeat a particular application,
        # not the underlying obligation or doctrine.
        bindings={}
        for pattern, actual in zip(rule.premises, proof.premises):
            bindings=bind(pattern,actual.claim,bindings)
        exception=next((local[a.substitute(bindings)] for a in rule.unless
                        if press.direct(a.substitute(bindings)) and not press.direct(a.substitute(bindings).opposite()) and a.substitute(bindings) in local),None)
        if exception is not None and not critic.false_avowal:
            issue.counterproof=exception
            issue.stage="exception"
            return self._say(critic,"exception",q,"That rule does not apply here: "+str(exception.claim)+".",proof=exception,rule=rule)
        rows=_observations(critic.theory,rule) if rule.kind=="fact" else None
        bad=None
        for b,k,c in rows or []:
            if k!="counterexample":continue
            independent=self._press(critic,(c,*(p.substitute(b) for p in rule.premises)),{rule.name}).proofs
            if c.opposite() in independent and all(p.substitute(b) in independent for p in rule.premises):
                bad=(b,c);break
        if bad and not critic.false_avowal:
            b,c=bad
            issue.stage="counterexample"
            issue.active_premise=c
            issue.counterproof=independent[c.opposite()]
            issue.counterpremises=tuple(independent[p.substitute(b)] for p in rule.premises)
            return self._say(critic,"counterexample",c,"Your rule also covers "+str(c)+", but "+str(c.opposite())+".",proof=issue.counterproof,rule=rule,evidence=issue.counterpremises)
        shared=any(r.equivalent(rule) for r in critic.theory.rules)
        if not shared and rule.kind=="fact":
            issue.blocked.add(rule.name)
            issue.stage="present"
            return self._say(critic,"challenge_rule",q,"I don't accept that "+str(rule)+".",rule=rule)
        # Follow the first unresolved premise; a child issue can expose its own proof.
        for premise in proof.premises:
            c=premise.claim
            if c in issue.inspected:
                continue
            if critic.theory.status(c,local) != "supported":
                issue.active_premise=c
                issue.stage="await_child"
                self.stack.append(_Issue(c,issue.speaker))
                return self._say(critic,"challenge_premise",c,"Why "+str(c)+"?",rule=rule)
            issue.inspected.add(c)
        if rule.kind=="judgment" and not shared:
            # Having understood the grounds is not the same as accepting the conclusion.
            issue.blocked.add(rule.name)
            issue.stage="present"
            opposed=local.get(q.opposite())
            return self._say(critic,"weigh_reason",q,
                "I understand those grounds, but they do not settle "+str(q)+"."
                + (" I have another reason: "+str(opposed.claim)+"." if opposed else ""),
                proof=opposed,rule=rule)
        if status=="unknown" and proof.depth>min(critic.depth,critic.attention):
            self._finish(False,"unresolved")
            return self._say(critic,"limited",q,"I cannot hold all these steps together.")
        self._finish(False,"disagreed" if status in ("opposed","both") else "unresolved")
        return self._say(critic,"disagree" if status in ("opposed","both") else "unresolved",q,"I still cannot accept "+str(q)+".",proof=local.get(q.opposite()))

    def step(self):
        if self.outcome or not self.stack:
            # Ask the other party to substantiate their counter-position.
            # Their public move exposes only their own bounded proof.
            if self.outcome in ("unresolved","disagreed") and not self._counterclaim_done and len(self.history)<self.max_turns:
                self._counterclaim_done=True
                root=self.history[0].question if self.history else self.situation.question
                opposite=root.opposite()
                critic=self.people[1]
                proofs=self._press(critic,(opposite,)).proofs
                if critic.willingness>0 and critic.attention>0 and "reason" in critic.strategies and critic.theory.status(opposite,proofs)=="supported":
                    # Avoid offering a counter-position already discussed.
                    if not any(x.actor==critic.name and x.question==opposite and x.kind in ("proof","testimony") for x in self.history):
                        self.stack.append(_Issue(opposite,1))
                        self.outcome=None
                        return self._offer(self.stack[-1],critic)
            # A real practical move is possible even if the thesis is unresolved.
            # No proposal is treated as a factual inference or performed action.
            if self.outcome in ("unresolved","disagreed") and not self._fallback_done and len(self.history)<self.max_turns:
                self._fallback_done=True
                for p in self.people:
                    if "practical" not in p.strategies or not p.concerns or not self.situation.options or not p.attention or p.willingness<=0:
                        continue
                    practical=replace(p,strategies=("practical",))
                    move=practical.speak(self.situation)
                    if move.kind=="proposal":
                        self.proposal=move.proposal
                        return self._say(p,"proposal",self.situation.question,move.text,cost=move.cost)
            return None
        if len(self.history)>=self.max_turns:
            self.outcome="turn_limit"
            return None
        i=self.stack[-1]
        defender,critic=self.people[i.speaker],self.people[1-i.speaker]
        p=critic if i.stage=="respond" else defender
        unavailable=self._available(p,i.question)
        if unavailable:
            return unavailable
        if i.stage=="present":
            if "reason" not in defender.strategies:
                move=defender.speak(replace(self.situation,question=i.question))
                if move.kind=="proposal":self.proposal=move.proposal
                self._finish(False,"proposal" if move.kind=="proposal" else move.kind)
                return self._say(defender,move.kind,i.question,move.text,cost=0)
            return self._offer(i,defender)
        if i.stage=="respond":
            if "reason" not in critic.strategies:
                move=critic.speak(replace(self.situation,question=i.question))
                if move.kind=="proposal":self.proposal=move.proposal
                self._finish(False,"proposal" if move.kind=="proposal" else move.kind)
                return self._say(critic,move.kind,i.question,move.text,cost=0)
            return self._objection(i,defender,critic)
        if i.stage=="await_child":
            if i.child_result:
                i.inspected.add(i.active_premise)
                i.child_result=None
                i.stage="respond"
                return self._say(defender,"return",i.question,"Then let us return to "+str(i.question)+".")
            # If the disputed premise itself was derived, try rebuilding the
            # original argument without that derivation before abandoning its
            # final inference. A factual leaf has no alternative rule to block.
            premise = next(p for p in i.proof.premises if p.claim == i.active_premise)
            i.blocked.add(premise.rule.name if premise.rule else i.proof.rule.name)
            i.stage="present"
            i.child_result=None
            return self._say(defender,"reconsider",i.question,"That premise remains disputed; can I establish my claim another way?")
        if i.stage=="exception":
            if self._accept(defender,critic,i.counterproof):
                # The original promise remains in the resident's memory.
                i.stage="present"
                return self._say(defender,"accept_exception",i.question,
                    "Then that case is different: "+str(i.counterproof.claim)+".",proof=i.counterproof)
            i.blocked.add(i.proof.rule.name)
            i.stage="present"
            return self._say(defender,"counterexample_disputed",i.question,"I have not accepted that exception.")
        if i.stage=="counterexample":
            # Require known antecedents as well as an independently accepted
            # negative example. Do not import the critic's other private beliefs.
            public=(*i.counterpremises,i.counterproof)
            for evidence in public:
                if defender.theory.status(evidence.claim)=="unknown":
                    self._accept(defender,critic,evidence)
                elif evidence is i.counterproof and defender.theory.status(evidence.claim)=="opposed":
                    # The old rule itself may support the contrary; judge
                    # independent evidence under the ordinary trust policy.
                    self._accept(defender,critic,evidence)
            revision=revise_rule(defender.theory,i.proof.rule)
            if revision:
                self.revisions.append(revision)
                i.stage="present"
                return self._say(defender,"revise_rule",i.question,
                    "That case breaks my rule. "+("I would restrict it to "+str(revision.replacement)+"." if revision.replacement else "I withdraw the general rule."),
                    rule=revision.old,candidate=revision.replacement)
            i.blocked.add(i.proof.rule.name)
            i.stage="present"
            return self._say(defender,"counterexample_disputed",i.question,"I haven't accepted that counterexample.")
        raise RuntimeError(i.stage)

    def run(self):
        while self.step() is not None:
            pass
        return tuple(self.history)
