"""A deliberately fallible philosophical casebook for concept formation.

The case judgments are authored, not discovered truths. The distinctions
are not hand-picked by the learner. Training and held-out worlds differ.
Run via PYTHONPATH=src python examples/concept_chemistry.py.
"""
from goblet.propositions import atom as P, Rule, Theory
from goblet.concept_formation import Case,discover

BROAD=Rule("personhood suffices for testimony",(P("person","?who"),),P("eligible","?who"),"judgment")
# Competing candidates: some features only correlate in training. The
# casebook includes the truth values independently, with explicit negatives.
def witness(name,*,answers,locates,seal,body,verdict):
    facts=[(P("person",name),"case description")]
    for predicate,value in (("answers_questions",answers),("locates_event",locates),("office_seal",seal),("has_body",body)):
        if value is not None:facts.append((P(predicate if value else "!"+predicate,name),"independent case observation"))
    if verdict in (True,False):
        facts.append((P("eligible" if verdict else "!eligible",name),"casebook judgment"))
    elif verdict=="both":
        facts.extend([(P("eligible",name),"first tribunal"),(P("!eligible",name),"second tribunal")])
    # Deliberately circular proxy: learner must not discover this as a feature.
    proxy=Rule("approved witnesses are registered",(P("eligible","?w"),),P("registered","?w"))
    return Case(name,Theory(name,facts,[BROAD,proxy]),{"?who":name})

TRAIN=(
    witness("examined_resident",answers=True,locates=True,seal=True,body=True,verdict=True),
    witness("questioned_apparition",answers=True,locates=True,seal=True,body=False,verdict=True),
    witness("talkative_bystander",answers=True,locates=False,seal=False,body=True,verdict=False),
    witness("silent_recorder",answers=False,locates=True,seal=False,body=True,verdict=False),
    witness("empty_echo",answers=False,locates=False,seal=False,body=False,verdict=False),
    witness("remembering_machine",answers=True,locates=True,seal=True,body=False,verdict=True),
)
HOLDOUT=(
    witness("unlicensed_ghost",answers=True,locates=True,seal=False,body=False,verdict=True),
    witness("credentialed_impostor",answers=True,locates=False,seal=True,body=True,verdict=False),
    witness("licensed_silent_witness",answers=False,locates=True,seal=True,body=True,verdict=False),
    witness("unlicensed_living_witness",answers=True,locates=True,seal=False,body=True,verdict=True),
    witness("unexamined_figure",answers=None,locates=True,seal=False,body=False,verdict=None),
    witness("divided_tribunals",answers=True,locates=True,seal=True,body=True,verdict="both"),
)

# A genuinely relational field: "possession establishes entitlement" is
# too broad. The candidate features describe the claimant-object pair,
# not a person's general moral character.
POSSESSION=Rule("custody is entitlement",(P("holds","?p","?thing"),),P("right_to_keep","?p","?thing"),"judgment")
def held(name,item,*,entrusted,returned,recorded,verdict):
    facts=[(P("holds",name,item),"physical custody")]
    for label,value in (("entrusted",entrusted),("returned",returned),("recorded_title",recorded)):
        if value is not None:facts.append((P(label if value else "!"+label,name,item),"case observation"))
    if verdict is not None:facts.append((P("right_to_keep" if verdict else "!right_to_keep",name,item),"independent local judgment"))
    return Case(name,Theory(name,facts,[POSSESSION]),{"?p":name,"?thing":item})

PROPERTY_TRAIN=(
 held("keeper","basket",entrusted=False,returned=False,recorded=True,verdict=True),
 held("owner","cloak",entrusted=False,returned=False,recorded=True,verdict=True),
 held("borrower","lamp",entrusted=True,returned=False,recorded=False,verdict=False),
 held("courier","parcel",entrusted=True,returned=False,recorded=False,verdict=False),
)
PROPERTY_HOLDOUT=(
 held("unregistered_owner","chair",entrusted=False,returned=False,recorded=False,verdict=True),
 held("registered_steward","key",entrusted=True,returned=False,recorded=True,verdict=False),
 held("unknown_custodian","cup",entrusted=None,returned=False,recorded=False,verdict=None),
)

def show(rule,train,test):
    d=discover(rule,train)
    print("\n"+rule.name+": "+d.reason)
    print("Independently resolved training:",[(r.case.name,r.result) for r in d.training])
    print(f"Tested {d.cases_tested} candidates from {len(d.features)} signed features.")
    for result in d.validate(test):
        split=result["split"]
        print("Distinction:",' AND '.join(map(str,split.guard)))
        print("  ",result["result"],result["correct"],"correct;",result["errors"],"contrary cases")
        for c in result["cases"]:
            print(f"  {c['case']}: {c['predicted']} (independent: {c['independent']})")
        if result["result"]=="survived":
            exact=next((c for c in result['cases'] if c['independent']=='opposed' and c['proof']),None)
            if exact:print("  New inference without the supplied verdict:\n"+"\n".join("  "+x for x in exact['proof'].lines()))
    return d

def collision():
    """Combine a validated candidate with two further procedural commitments."""
    d=discover(BROAD,TRAIN)
    surviving=[r["split"] for r in d.validate(HOLDOUT) if r["result"]=="survived"]
    split=surviving[0]
    case=next(c for c in HOLDOUT if c.name=="unlicensed_ghost")
    from goblet.concept_formation import independent
    row=independent(case,BROAD)
    t=split.trial(row)
    t.assert_fact(P("!office_seal","unlicensed_ghost"),"case description")
    t.accept_rule(Rule("eligible witnesses must be heard",(P("eligible","?w"),),P("must_hear","?w"),"judgment"))
    t.accept_rule(Rule("unlicensed witnesses must not be heard",(P("!office_seal","?w"),),P("!must_hear","?w"),"judgment"))
    q=P("must_hear","unlicensed_ghost");p=t.closure()
    print("\nChemical collision:",t.status(q,p))
    for sign in (q,q.opposite()):
        if sign in p:print("\n".join(p[sign].lines()))
    return t,q

def mixed_doctrines():
    from goblet.chemistry import fold
    d=discover(BROAD,TRAIN)
    split=next(r["split"] for r in d.validate(HOLDOUT) if r["result"]=="survived")
    n="unlicensed_ghost"
    first=Theory("questioners",[(P("person",n),"casebook"),(P("answers_questions",n),"interview")],split.rules())
    second=Theory("registrars",[(P("locates_event",n),"recorded account"),(P("!office_seal",n),"registration check")],[
        Rule("eligible witnesses must be heard",(P("eligible","?w"),),P("must_hear","?w"),"judgment"),
        Rule("unlicensed witnesses must not be heard",(P("!office_seal","?w"),),P("!must_hear","?w"),"judgment")])
    _,new=fold([first,second])
    print("\nIsolated doctrines folded together:")
    for v in new:
        if v.question.predicate not in ("eligible","must_hear"):continue
        print(v.kind,str(v.question),v.before,"->",v.after)
        p=v.positive or v.negative
        print("\n".join("  "+line for line in p.lines()))
    return first,second,new

if __name__=='__main__':
    show(BROAD,TRAIN,HOLDOUT)
    show(POSSESSION,PROPERTY_TRAIN,PROPERTY_HOLDOUT)
    collision()
    mixed_doctrines()
