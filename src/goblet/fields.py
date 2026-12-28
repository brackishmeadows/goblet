"""Independent evaluative dimensions, without a forced total ordering.

An axis is a ground proposition; it is not the negation of the next
axis. Both and neither are genuine corners if the supporting/contrary
facts are known. Unknown and internally disputed axes produce a region,
not an invented answer. Trials are local hypothetical forks.
"""
from dataclasses import dataclass
from itertools import product
from .propositions import Atom, Theory

@dataclass(frozen=True)
class Axis:
    name: str
    question: Atom
    def __post_init__(self):
        if self.question.variables:
            raise ValueError("an assessed axis must be ground")

@dataclass(frozen=True)
class FieldResult:
    axes: tuple[Axis,...]
    statuses: tuple[str,...]
    corners: tuple[tuple[bool,...],...]
    assumptions: tuple[Atom,...]=()

    @property
    def certain(self):
        return len(self.corners)==1

    def export(self):
        return dict(axes=[dict(name=a.name,question=str(a.question),status=s)
                          for a,s in zip(self.axes,self.statuses)],
                    possible_corners=[[int(v) for v in row] for row in self.corners],
                    assumptions=list(map(str,self.assumptions)))

def assess(theory: Theory, axes, *, max_depth=None, assumptions=()):
    axes=tuple(axes);assumptions=tuple(assumptions)
    if not axes or len(axes)>8 or len({a.name for a in axes})!=len(axes):
        raise ValueError("a field needs 1..8 uniquely named axes")
    # Two signs of a single claim are one axis, not independent coordinates.
    if len({(a.question.predicate,a.question.args) for a in axes})!=len(axes):
        raise ValueError("axes must concern different propositions")
    t=theory.fork() if assumptions else theory
    for a in assumptions:t.assert_fact(a,"hypothetical premise, not observed")
    proofs=t.closure(max_depth=max_depth)
    statuses=tuple(t.status(a.question,proofs) for a in axes)
    options={"supported":(True,),"opposed":(False,),"unknown":(False,True),"both":(False,True)}
    return FieldResult(axes,statuses,tuple(product(*(options[s] for s in statuses))),assumptions)
