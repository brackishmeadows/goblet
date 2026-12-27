"""Three disputes; the prose is rendered from actual dialogue events."""
from goblet.propositions import atom as P, Theory, Rule
from goblet.engagement import Participant, Situation, Option
from goblet.discourse import Dialogue


def person(name, facts, rules, **kwargs):
    return Participant(Theory(name, ((f, "observed " + str(f)) for f in facts), rules),
                       depth=4, attention=24, **kwargs)


def show(title, question, a, b, options=()):
    session = Dialogue(Situation(question,options=options), a, b)
    print("\n" + title)
    for move in session.run():
        print(move.actor + ": " + move.text)
    print("Outcome:",session.outcome, "|", a.name, a.theory.status(question),
          "|", b.name, b.theory.status(question))
    return session


PERSON=Rule("twins are persons",(P("twin","?x"),),P("person","?x"))
CLAIM=Rule("owners who are persons may reclaim",(P("owns","?a","?x"),P("person","?a")),P("reclaim","?a","?x"))
ELIGIBLE=Rule("persons may testify",(P("person","?x"),),P("eligible","?x"))
def main():
    q=P("reclaim","claimant","cottage")
    a=person("advocate",[P("twin","claimant"),P("owns","claimant","cottage")],[PERSON,CLAIM],concerns={"shelter":2})
    b=person("respondent",[P("!person","claimant"),P("owns","claimant","cottage")],[CLAIM])
    show("A deeper disagreement",q,a,b,(Option("temporary shelter until a hearing",(("shelter",1),)),))

    a=person("advocate",[P("twin","claimant"),P("owns","claimant","cottage")],[PERSON,CLAIM])
    b=person("respondent",[P("owns","claimant","cottage")],[PERSON,CLAIM],trusted=frozenset({"advocate"}))
    show("An objection that can be resolved",q,a,b)

    q=P("eligible","new-witness")
    a=person("advocate",[P("person","old-witness"),P("person","contrary-case"),P("person","new-witness"),P("competent","old-witness"),P("competent","new-witness"),P("!competent","contrary-case"),P("eligible","old-witness")],[ELIGIBLE],trusted=frozenset({"respondent"}))
    b=person("respondent",[P("person","contrary-case"),P("!eligible","contrary-case")],[])
    d=show("A counterexample and revised rule",q,a,b)
    print("Independent case after revision:",a.theory.status(P("eligible","contrary-case")))
    print("Unknown case:",a.theory.status(P("eligible","unseen-witness")))
    print("Revisions:",len(d.revisions))
if __name__=="__main__":main()
