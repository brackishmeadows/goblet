"""Run with PYTHONPATH=src python examples/coldstore_demo.py."""
from goblet.coldstore import EvidenceArchive
from goblet.propositions import atom as P, Rule

a=EvidenceArchive()
title=Rule("A deed establishes a claim",(P("deed","?person","?house"),),P("owns","?person","?house"))
question=P("owns","Mara","cottage")
record=a.record(P("deed","Mara","cottage"),"Mara read the deed",
                origin="simulated",event="day 12: title registered")
a.accept_rule("Mara",title)
a.accept_rule("Clerk",title)
a.learn("Mara",record)
a.learn("Clerk",record,source="Clerk's title ledger",method="document")
for n in range(100):
    old=a.record(P("deed",f"holder{n}",f"house{n}"),"other title",origin="authored")
    a.learn("Clerk",old,method="document")
def show(person):
    result=a.ask(person,question)
    print(f"{person}: {result.status}; warmed {len(result.field.evidence)} records")
    if result.proof:print("\n".join(result.proof.lines()))
print("Before forgetting:");show("Mara");show("Clerk")
a.forget("Mara",record)
print("After forgetting:");show("Mara");show("Clerk")
a.learn("Mara",record,source="Clerk told Mara after forgetting",method="testimony")
print("After a real conversation:");show("Mara")
a.close()
