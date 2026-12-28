import unittest
from goblet.propositions import atom as P,Rule,Theory
from goblet.concept_formation import Case,discover,independent,DiscoveryLimit
from pathlib import Path
import runpy

DEMO=runpy.run_path(str(Path(__file__).parents[1]/"examples"/"concept_chemistry.py"))

class ConceptFormationTests(unittest.TestCase):
    def test_conjoined_distinction_rejects_training_confound(self):
        r=DEMO["BROAD"];train=DEMO["TRAIN"];held=DEMO["HOLDOUT"]
        versions=[(t.theory.facts.copy(),list(t.theory.rules)) for t in train]
        d=discover(r,train)
        self.assertEqual(len(d.candidates),2)
        self.assertEqual({tuple(a.predicate for a in s.guard) for s in d.candidates},
                         {("office_seal",),("answers_questions","locates_event")})
        results={tuple(a.predicate for a in v["split"].guard):v for v in d.validate(held)}
        fit=results[("answers_questions","locates_event")]
        self.assertEqual((fit["result"],fit["correct"],fit["errors"],fit["unscored"]),("survived",4,0,2))
        self.assertEqual(results[("office_seal",)]["errors"],4)
        self.assertEqual(next(c["predicted"] for c in fit["cases"] if c["case"]=="unexamined_figure"),"unknown")
        self.assertEqual(next(c["independent"] for c in fit["cases"] if c["case"]=="divided_tribunals"),"both")
        for t,(facts,rules) in zip(train,versions):
            self.assertEqual(t.theory.facts,facts)
            self.assertEqual(t.theory.rules,rules)
        # The test outcome follows from the new concept, not copied verdict.
        case=independent(held[1],r);split=fit["split"]
        theory=split.trial(case);target=case.target.opposite()
        self.assertNotIn(target,theory.facts)
        proof=theory.closure()[target]
        self.assertEqual(proof.premises[0].claim.predicate,split.concept.predicate)

    def test_relational_guard_and_unknown(self):
        d=discover(DEMO["POSSESSION"],DEMO["PROPERTY_TRAIN"])
        results=d.validate(DEMO["PROPERTY_HOLDOUT"])
        fit=next(v for v in results if v["result"]=="survived")
        self.assertEqual(fit["split"].guard,(P("!entrusted","?p","?thing"),))
        self.assertEqual(fit["correct"],2)
        self.assertEqual(fit["cases"][-1]["predicted"],"unknown")

    def test_no_self_generated_case_labels(self):
        r=DEMO["BROAD"]
        cases=[Case(str(i),Theory(str(i),[(P("person",str(i)),"record")],[r]),{"?who":str(i)}) for i in range(4)]
        d=discover(r,cases)
        self.assertFalse(d.candidates)
        self.assertTrue(all(row.result=="unknown" for row in d.training))

    def test_derived_judgments_not_direct_observations(self):
        r=DEMO["BROAD"]
        cases=[]
        for i in range(4):
            n=str(i);flag=i%2==0
            q=P("verdict",n) if flag else P("!verdict",n)
            other=Rule("positive procedure" if flag else "negative procedure",(q,),P("eligible" if flag else "!eligible",n),"judgment")
            cases.append(Case(n,Theory(n,[(P("person",n),"prior"),(q,"procedure")],[r,other]),{"?who":n}))
        d=discover(r,cases)
        self.assertFalse(d.candidates)
        self.assertTrue(all(not row.direct_reference for row in d.training))
        self.assertTrue(all(row.resolved for row in d.training))

    def test_holdout_must_not_be_training_and_budget_is_explicit(self):
        r=DEMO["BROAD"];train=DEMO["TRAIN"]
        d=discover(r,train)
        with self.assertRaises(ValueError):d.validate(train[:1])
        x=train[0]
        with self.assertRaises(ValueError):d.validate([Case("new name",x.theory,x.bindings)])
        with self.assertRaises(DiscoveryLimit):discover(r,train,max_candidates=1)

    def test_new_distinction_combines_with_other_rules(self):
        t,q=DEMO["collision"]()
        self.assertEqual(t.status(q),"both")

    def test_fold_detects_joint_inference_and_conflict_without_merge(self):
        first,second,new=DEMO["mixed_doctrines"]()
        q=P("eligible","unlicensed_ghost");d=next(v for v in new if v.question==q)
        self.assertEqual(d.kind,"joint inference")
        self.assertEqual(d.after,"supported")
        self.assertEqual({name for i in d.ingredients for name in i.accepted_by},{first.name,second.name})
        self.assertEqual(first.status(q),"unknown");self.assertEqual(second.status(q),"unknown")
        result=next(v for v in new if v.question==P("must_hear","unlicensed_ghost"))
        self.assertEqual(result.kind,"new collision")
        self.assertIsNotNone(result.positive);self.assertIsNotNone(result.negative)

    def test_fold_can_defeat_previously_valid_conditional(self):
        from goblet.chemistry import fold
        q=P("eligible","witness")
        r=Rule("qualified",(P("person","?w"),),P("eligible","?w"),unless=(P("disqualified","?w"),))
        a=Theory("one",[(P("person","witness"),"record")],[r]);b=Theory("two",[(P("disqualified","witness"),"new finding")])
        combined,changes=fold([a,b]);c=next(x for x in changes if x.question==q)
        self.assertEqual(c.kind,"defeated inference");self.assertEqual(c.after,"unknown")
        self.assertEqual(c.defeated[0][0],"one")
        self.assertEqual(a.status(q),"supported")

if __name__=="__main__":unittest.main()
