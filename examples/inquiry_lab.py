"""A little jurisprudence laboratory, not a scripted argument transcript."""
from goblet.propositions import atom as P, Rule, Theory
from goblet.qualification import cases_for

TITLE=Rule("a claimed deed establishes title",(P("deed","?who","?home"),),P("owns","?who","?home"))
facts=[(P("deed","Mara","cottage"),"copy of deed"),
       (P("!owns","Sable","cottage"),"adverse ruling"),
       (P("person","Edda"),"met Edda")]
rule=Rule("persons who witnessed the event may testify",(P("person","?who"),P("witnessed","?who")),P("eligible","?who"))
t=Theory("clerk",facts,[TITLE,rule])
print("FIND owns(?person, cottage)")
for row in t.find(P("owns","?person","cottage")):
    print(" ",row.bindings,row.status)
q=P("eligible","Edda")
why=t.why_not(q)
print("\nWHY NOT",q,":",why.status)
for route in why.routes:
    print(" ",route.reason,", ".join(str(p.claim)+": "+p.status for p in route.premises))
print("\nINTERVENE with a hypothetical witness statement")
trial=t.intervene((q,),assumptions=(P("witnessed","Edda"),))
for delta in trial.changed: print(" ",delta.question,delta.before,"->",delta.after)
print(" Actual belief still:",t.status(q))

# Distinct named observations, with a seductive surface correlate that
# fails on other cases. These are authored laboratory records, not a
# universal declaration about real or fictional ghosts.
broad=Rule("all ghosts may testify",(P("ghost","?x"),),P("eligible","?x"))
cases=[("reed-keeper",True,True),("winter-mother",True,True),
       ("bell-echo",False,False),("lost-voice",False,False),
       ("unsealed-witness",True,False),("sealed-echo",False,True)]
records=[]
for x,answers,seal in cases:
    records.extend([(P("ghost",x),"encounter "+x),
                    (P("answers" if answers else "!answers",x),"questioning "+x),
                    (P("sealed" if seal else "!sealed",x),"register "+x),
                    (P("eligible" if answers else "!eligible",x),"independent ruling "+x)])
clerk=Theory("student",records,[broad])
training=[{"?x":x} for x,_,_ in cases[:4]]
holdout=[{"?x":x} for x,_,_ in cases[4:]]
print("\nQUALIFY all ghosts may testify")
print(" Local cases:",len(cases_for(clerk,broad)))
report=clerk.qualify(broad,training,holdout=holdout)
for candidate in report.candidates:
    print(" ",str(candidate.rule),candidate.result)
print(" Accepted doctrine still broad:",broad in clerk.rules)
print("\nINDEPENDENT GROUNDS")
rumour=Theory("report",[(P("report","Edda"),"same rumour"),(P("document","Edda"),"same rumour")],
              [Rule("report",(P("report","?x"),),P("eligible","?x")),
               Rule("document",(P("document","?x"),),P("eligible","?x"))])
print(" two repeated accounts:",rumour.independent_grounds(q).status)
rumour.assert_fact(P("document","Edda"),"independent signed registry")
print(" after genuinely distinct report:",rumour.independent_grounds(q).status)
