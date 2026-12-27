import unittest
from goblet.propositions import Atom, Rule, Theory, atom as P, compare, generalize, probe_rule, restrict, transfer
from goblet.engagement import Participant, Situation, Option, Precedent

ELIGIBLE=Rule("persons may testify",(P("person","?x"),),P("eligible","?x"))
PROMISE=Rule("promises create obligations",(P("promised","?a","?b","?x"),),P("owes","?a","?b","?x"))
SUCCESSOR=Rule("obligations transfer",(P("successor","?a","?b"),P("owes","?b","?c","?x")),P("owes","?a","?c","?x"))

class PropositionEngine(unittest.TestCase):
    def setUp(self):
        self.a=Theory("one",[(P("person","a"),"local opinion"),(P("promised","a","b","book"),"observed"),(P("successor","c","a"),"record")],[ELIGIBLE,PROMISE,SUCCESSOR])
        self.b=Theory("two",[(P("!person","a"),"local opinion")],[ELIGIBLE])
        self.q=P("owes","c","b","book")
    def test_local_properties(self):
        self.assertEqual(self.a.status(P("eligible","a")),"supported")
        self.assertEqual(self.b.status(P("eligible","a")),"unknown")
        self.assertEqual(compare(self.a,self.b,P("eligible","a"))["differences"],[("one","premise","person(a)","opposed")])
    def test_proof_and_depth(self):
        proof=self.a.closure()[self.q]
        self.assertEqual(proof.depth,2)
        self.assertEqual(proof.premises[1].premises[0].claim,P("promised","a","b","book"))
        self.assertEqual(self.a.status(self.q,self.a.closure(max_depth=1)),"unknown")
    def test_distinct_negation_and_conflict(self):
        self.a.assert_fact(self.q.opposite(),"other opinion")
        self.assertEqual(self.a.status(self.q),"both")
        self.assertEqual(self.a.status(P("unrelated","a")),"unknown")
    def test_transfer(self):
        other=transfer(self.q,"b","d")
        self.assertEqual(other,P("owes","c","d","book"))
        self.assertEqual(self.a.status(other),"unknown")
    def test_generalization_is_hypothesis(self):
        r=generalize(self.a.closure()[self.q],"candidate",{"a":"?original","b":"?creditor","c":"?heir","book":"?object"})
        self.assertEqual(r.conclusion,P("owes","?heir","?creditor","?object"))
        self.assertNotIn(r,self.a.rules)
    def test_counterexample_no_circular_validation(self):
        self.a.assert_fact(P("!eligible","a"),"accepted counterexample")
        self.assertEqual(probe_rule(self.a,ELIGIBLE,{"?x":["a","b"]})[0][1],"counterexample")
        narrowed=restrict(ELIGIBLE,"fit persons",P("fit","?x"))
        self.assertEqual(probe_rule(self.a,narrowed,{"?x":["a"]},exclude={ELIGIBLE.name})[0][1],"insufficient premises")
    def test_retract_and_fork(self):
        fork=self.a.fork()
        fork.withdraw(P("promised","a","b","book"))
        self.assertEqual(fork.status(self.q),"unknown")
        self.assertEqual(self.a.status(self.q),"supported")
    def test_range_restriction(self):
        with self.assertRaises(ValueError):Rule("unsafe",(P("person","?a"),),P("knows","?a","?b"))
    def test_engagement_capacity_and_refusal(self):
        s=Situation(self.q)
        p=Participant(self.a,depth=3,attention=4)
        self.assertEqual(p.speak(s).kind,"proof")
        p.willingness=0
        self.assertEqual(p.speak(s).kind,"refuse")
        low=Participant(self.a.fork(),depth=1,attention=2)
        self.assertEqual(low.speak(s).kind,"uncertain")
    def test_deference_depends_on_actual_report(self):
        s=Situation(self.q,authorities=("one",))
        p=Participant(self.b,depth=1,strategies=("defer",),trusted=frozenset({"one"}))
        self.assertEqual(p.speak(s).kind,"consult")
        self.assertFalse(p.accept_testimony("one",self.q))
        m=Participant(self.a).speak(s)
        p.hear(m);self.assertTrue(p.accept_testimony("one",self.q))
        self.assertEqual(p.theory.status(self.q),"supported")
        self.assertEqual(p.theory.status(P("person","c")),"unknown")
    def test_practical_choice_is_not_proof(self):
        s=Situation(self.q,options=(Option("repay",(("cost",-3),("fairness",2))),Option("negotiate",(("cost",-1),("fairness",1)))))
        p=Participant(self.b,strategies=("practical",),concerns={"cost":2,"fairness":1})
        self.assertEqual(p.speak(s).proposal,"negotiate")
        self.assertEqual(p.theory.status(self.q),"unknown")
    def test_false_avowal(self):
        p=Participant(self.a,false_avowal=True)
        move=p.speak(Situation(self.q))
        self.assertTrue(move.misstatement)
        self.assertEqual(move.claim,self.q.opposite())
        self.assertIsNone(move.proof)
        self.assertEqual(p.theory.status(self.q),"supported")
if __name__=="__main__":unittest.main()
