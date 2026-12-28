"""Strategies for taking part in a dispute; not every talk is a proof session.

Situation options and earlier cases are supplied by the caller, not invented
by this layer. A proposed practical action is never performed here.
"""
from dataclasses import dataclass, field
from .propositions import Atom, Proof, Theory

@dataclass(frozen=True)
class Precedent:
    question: Atom
    decision: str
    source: str
    observers: frozenset[str]

@dataclass(frozen=True)
class Option:
    name: str
    consequences: tuple[tuple[str,int], ...]

@dataclass(frozen=True)
class Situation:
    question: Atom
    precedents: tuple[Precedent,...]=()
    options: tuple[Option,...]=()
    authorities: tuple[str,...]=()

@dataclass(frozen=True)
class Move:
    actor: str
    kind: str
    text: str
    target: str | None=None
    claim: Atom | None=None
    proof: Proof | None=None
    proposal: str | None=None
    cost: int=0
    misstatement: bool=False

@dataclass
class Participant:
    theory: Theory
    depth: int=2
    attention: int=4
    willingness: int=2
    strategies: tuple[str,...]=("reason","example","plain","defer","practical")
    trusted: frozenset[str]=frozenset()
    concerns: dict[str,int]=field(default_factory=dict)
    testimony: set[tuple[str,Atom]]=field(default_factory=set)
    false_avowal: bool=False
    suspicious: bool=False
    grudges: frozenset[str]=frozenset()

    @property
    def name(self):
        return self.theory.name

    def _move(self, kind, text, cost=1, **args):
        if cost>self.attention:raise ValueError("not enough attention")
        self.attention-=cost
        if self.false_avowal and kind in ('proof','assertion') and args.get('claim') is not None:
            claim=args['claim'].opposite()
            # The outward declaration does not acquire a fictitious proof.
            return Move(self.name,'assertion',"I think "+str(claim)+".",claim=claim,cost=cost,misstatement=True)
        return Move(self.name,kind,text,cost=cost,**args)

    def speak(self, situation: Situation, previous: Move | None=None):
        q=situation.question
        if self.willingness<=0:
            return self._move("refuse","I do not want to argue about "+str(q)+".",0)
        if self.attention<=0:
            return self._move("postpone","Not now. I can come back to this.",0)
        # Deliberately bounded: difficult propositions do not become available
        # just because the unlimited reasoner could derive them.
        questions=(q,*(p.claim for p in previous.proof.premises)) if previous and previous.proof else (q,)
        proofs=self.theory.press(questions,max_depth=min(self.depth,self.attention)).proofs
        status=self.theory.status(q,proofs)

        for strategy in self.strategies:
            if strategy=="reason":
                if previous and previous.proof:
                    p=previous.proof
                    # A limited participant asks about one inferential step,
                    # rather than pretending to inspect a chain it cannot hold.
                    if p.depth>self.depth or p.depth>self.attention:
                        return self._move("clarify","Wait. What makes "+str(p.premises[0].claim)+" relevant to "+str(p.claim)+"?",target=previous.actor,claim=p.claim)
                    if p.rule and p.rule not in self.theory.rules:
                        return self._move("challenge_rule","I don't accept the rule: "+str(p.rule),target=previous.actor,claim=p.claim)
                    for premise in p.premises:
                        st=self.theory.status(premise.claim,proofs)
                        if st in ("unknown","opposed","both"):
                            return self._move("challenge_premise",("How do you know " if st=="unknown" else "I dispute ")+str(premise.claim)+"?",target=previous.actor,claim=premise.claim)
                if status=="both":
                    return self._move("conflict","I have reasons for both "+str(q)+" and "+str(q.opposite())+".",cost=min(2,self.attention),claim=q)
                for claim in (q,q.opposite()):
                    if claim in proofs and proofs[claim].rule:
                        p=proofs[claim]
                        cost=max(1,p.depth)
                        if cost<=self.attention:
                            return self._move("proof",str(claim)+" because "+", ".join(str(k.claim) for k in p.premises)+".",cost=cost,claim=claim,proof=p)
            elif strategy=="example":
                # A concrete analogy may prompt a question; it is not a proof.
                candidates=[p for p in situation.precedents if p.question.predicate==q.predicate and len(p.question.args)==len(q.args) and self.name in p.observers]
                if candidates:
                    p=min(candidates,key=lambda p:(sum(x!=y for x,y in zip(p.question.args,q.args)),str(p.question),p.source))
                    return self._move("example",f"I remember {p.question}: {p.decision}. Does this case differ?",claim=p.question)
            elif strategy=="plain":
                # Can state an actual local judgment without providing a proof.
                if status in ("supported","opposed"):
                    claim=q if status=="supported" else q.opposite()
                    return self._move("assertion","I think "+str(claim)+".",claim=claim)
            elif strategy=="defer":
                names=[n for n in situation.authorities if n!=self.name and n in self.trusted]
                if names:
                    return self._move("consult",f"I would rather ask {names[0]}.", target=names[0],claim=q)
            elif strategy=="practical":
                if situation.options and self.concerns:
                    scores=[(sum(self.concerns.get(k,0)*v for k,v in o.consequences),i,o) for i,o in enumerate(situation.options)]
                    # A prior declared preference, no factual conclusion inferred.
                    _,_,o=max(scores,key=lambda x:(x[0],-x[1]))
                    return self._move("proposal","Whatever the answer to that is, I propose "+o.name+".",proposal=o.name)
        return self._move("uncertain","I don't know enough about "+str(q)+".")

    def hear(self, move: Move):
        """An attributed judgment can be remembered without accepting its truth."""
        if move.claim is not None and move.kind in ("proof","assertion"):
            self.testimony.add((move.actor,move.claim))

    def accept_testimony(self, speaker: str, claim: Atom):
        """A specific, witnessed, trusted judgment may be adopted.

        Trust does not imply accepting rules, or adopting arbitrary statements
        the speaker never made. It remains an attributed local belief.
        """
        if speaker not in self.trusted or speaker in self.grudges or (speaker,claim) not in self.testimony:
            return False
        if self.suspicious and self.theory.status(claim) in ("opposed","both"):
            return False
        self.theory.assert_fact(claim,"accepted judgment from "+speaker)
        return True
