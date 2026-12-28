import unittest
from goblet.propositions import atom as P, Rule, Theory
from goblet.engagement import Participant, Situation, Option
from goblet.discourse import Dialogue, revise_rule

PERSON=Rule("twins are people",(P("twin","?x"),),P("person","?x"))
RIGHT=Rule("persons can reclaim",(P("person","?x"),P("owns","?x","?y")),P("reclaim","?x","?y"))
ELIGIBLE=Rule("people may testify",(P("person","?x"),),P("eligible","?x"))
def part(name, facts, rules, **kw):
    return Participant(Theory(name,[(a,"observed "+str(a)) for a in facts],rules),depth=4,attention=30,**kw)
def kinds(d):return [x.kind for x in d.run()]

class DiscourseTests(unittest.TestCase):
    def test_follow_objection_down_one_level(self):
        a=part("A",[P("twin","C"),P("owns","C","house")],[PERSON,RIGHT])
        b=part("B",[P("!person","C"),P("owns","C","house")],[RIGHT])
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        self.assertEqual(kinds(d),["proof","challenge_premise","proof","challenge_rule","unresolved","reconsider","unresolved"])
        self.assertEqual(d.history[2].question,P("person","C"))
        self.assertEqual(d.outcome,"unresolved")
        self.assertEqual(b.theory.status(P("person","C")),"opposed")

    def test_trusted_fact_can_resolve_parent(self):
        a=part("A",[P("twin","C"),P("owns","C","house")],[PERSON,RIGHT])
        b=part("B",[P("owns","C","house")],[PERSON,RIGHT],trusted=frozenset({"A"}))
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        h=kinds(d)
        self.assertIn("accept_testimony",h)
        self.assertIn("return",h)
        self.assertEqual(d.outcome,"agreed")
        self.assertEqual(b.theory.status(P("reclaim","C","house")),"supported")

    def test_untrusted_does_not_convert(self):
        a=part("A",[P("person","C")],[])
        b=part("B",[],[])
        d=Dialogue(Situation(P("person","C")),a,b)
        self.assertEqual(kinds(d),["testimony","unresolved"])
        self.assertEqual(b.theory.status(P("person","C")),"unknown")

    def test_restrict_known_counterexample(self):
        # Direct observations independent of the challenged rule.
        facts=[P("person","A"),P("person","B"),P("competent","A"),P("!competent","B"),P("eligible","A"),P("!eligible","B")]
        a=part("A",facts,[ELIGIBLE])
        result=revise_rule(a.theory,ELIGIBLE)
        self.assertEqual(result.replacement.premises,(P("person","?x"),P("competent","?x")))
        self.assertEqual(a.theory.status(P("eligible","B")),"opposed")
        self.assertNotIn(ELIGIBLE,a.theory.rules)

    def test_unobserved_condition_does_not_count(self):
        facts=[P("person","A"),P("person","B"),P("competent","A"),P("eligible","A"),P("!eligible","B")]
        a=part("A",facts,[ELIGIBLE])
        result=revise_rule(a.theory,ELIGIBLE)
        self.assertIsNone(result.replacement)
        self.assertEqual(a.theory.status(P("eligible","B")),"opposed")

    def test_conversation_can_revise_rule(self):
        # C is a new case: no independent verdict. B is the counterexample.
        a=part("A",[P("person","A"),P("person","B"),P("person","C"),P("competent","A"),P("competent","C"),P("!competent","B"),P("eligible","A")],[ELIGIBLE],trusted=frozenset({"B"}))
        b=part("B",[P("person","B"),P("!eligible","B")],[])
        d=Dialogue(Situation(P("eligible","C")),a,b)
        h=kinds(d)
        self.assertIn("counterexample",h)
        self.assertIn("revise_rule",h)
        self.assertEqual(len(d.revisions),1)
        self.assertEqual(a.theory.status(P("eligible","C")),"supported")
        self.assertEqual(a.theory.status(P("eligible","B")),"opposed")
        self.assertNotIn(ELIGIBLE,a.theory.rules)

    def test_counterexample_requires_acceptance(self):
        a=part("A",[P("person","B"),P("person","C")],[ELIGIBLE])
        b=part("B",[P("person","B"),P("!eligible","B")],[])
        d=Dialogue(Situation(P("eligible","C")),a,b)
        h=kinds(d)
        self.assertIn("counterexample_disputed",h)
        self.assertEqual(d.revisions,[])
        self.assertIn(ELIGIBLE,a.theory.rules)

    def test_grudge_blocks_rule_revision_from_report(self):
        a=part("A",[P("person","B"),P("person","C")],[ELIGIBLE],trusted=frozenset({"B"}),grudges=frozenset({"B"}))
        b=part("B",[P("person","B"),P("!eligible","B")],[])
        d=Dialogue(Situation(P("eligible","C")),a,b)
        self.assertIn("counterexample_disputed",kinds(d))
        self.assertEqual(d.revisions,[])
        self.assertIn(ELIGIBLE,a.theory.rules)

    def test_rival_judgment_is_not_a_counterexample(self):
        title=Rule("title matters",(P("title","?x"),),P("keep","?x"),"judgment")
        need=Rule("need matters",(P("hungry","?x"),),P("!keep","?x"),"judgment")
        a=part("A",[P("title","C")],[title],trusted=frozenset({"B"}))
        b=part("B",[P("hungry","C")],[need],trusted=frozenset({"A"}))
        d=Dialogue(Situation(P("keep","C")),a,b)
        self.assertIn("weigh_reason",kinds(d))
        self.assertEqual(d.revisions,[])
        self.assertIn(title,a.theory.rules)
        self.assertIn(need,b.theory.rules)
        self.assertIn(P("hungry","C"),a.theory.facts)
        self.assertIn(P("title","C"),b.theory.facts)
        self.assertEqual(a.theory.status(P("keep","C")),"supported")
        self.assertEqual(b.theory.status(P("keep","C")),"opposed")

    def test_release_defeats_application_not_history(self):
        promise=Rule("promise binds",(P("promised","?x"),),P("owes","?x"),"judgment",(P("released","?x"),))
        release=Rule("release ends debt",(P("released","?x"),),P("!owes","?x"),"judgment")
        a=part("A",[P("promised","C"),P("promised","D")],[promise,release],trusted=frozenset({"B"}))
        b=part("B",[P("released","C")],[promise,release],trusted=frozenset({"A"}))
        self.assertEqual(a.theory.status(P("owes","C")),"supported")
        d=Dialogue(Situation(P("owes","C")),a,b)
        self.assertIn("accept_exception",kinds(d))
        self.assertEqual(a.theory.status(P("owes","C")),"opposed")
        self.assertEqual(a.theory.status(P("owes","D")),"supported")
        self.assertIn(P("promised","C"),a.theory.facts)
        self.assertIn(promise,a.theory.rules)
        self.assertEqual(d.revisions,[])

    def test_contested_release_does_not_silence_both_grounds(self):
        q=P("owes","C")
        promise=Rule("promise binds",(P("promised","?x"),),P("owes","?x"),"judgment",(P("released","?x"),))
        release=Rule("release ends debt",(P("released","?x"),),P("!owes","?x"),"judgment")
        a=part("A",[P("promised","C"),P("released","C"),P("!released","C")],[promise,release])
        self.assertEqual(a.theory.status(q),"both")
        d=Dialogue(Situation(q),a,part("B",[],[]))
        self.assertEqual(kinds(d),["conflict"])
        self.assertEqual(d.outcome,"contested")

    def test_normative_derived_opposite_not_factual_disproof(self):
        rule=Rule("observed fact",(P("test","?x"),),P("result","?x"))
        rival=Rule("norm",(P("custom","?x"),),P("!result","?x"),"judgment")
        a=part("A",[P("test","C"),P("custom","C")],[rule,rival])
        self.assertIsNone(revise_rule(a.theory,rule))
        self.assertIn(rule,a.theory.rules)

    def test_untrusted_release_is_not_known(self):
        promise=Rule("promise binds",(P("promised","?x"),),P("owes","?x"),"judgment",(P("released","?x"),))
        a=part("A",[P("promised","C")],[promise])
        b=part("B",[P("released","C")],[])
        d=Dialogue(Situation(P("owes","C")),a,b)
        self.assertIn("counterexample_disputed",kinds(d))
        self.assertEqual(a.theory.status(P("owes","C")),"supported")
        self.assertNotIn(P("released","C"),a.theory.facts)
        self.assertNotEqual(a.theory.status(P("owes","D")),"supported")

    def test_low_depth_asks_about_one_step(self):
        a=part("A",[P("twin","C"),P("owns","C","house")],[PERSON,RIGHT])
        b=part("B",[P("owns","C","house")],[PERSON,RIGHT])
        b.depth=1;b.attention=1
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        self.assertEqual(d.step().kind,"proof")
        m=d.step()
        self.assertEqual(m.kind,"clarify")
        self.assertEqual(m.question,P("person","C"))
        self.assertEqual(d.stack[-1].question,P("person","C"))

    def test_nested_pause_preserves_question(self):
        a=part("A",[P("twin","C"),P("owns","C","house")],[PERSON,RIGHT])
        b=part("B",[P("owns","C","house")],[PERSON,RIGHT],trusted=frozenset({"A"}))
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        d.step();d.step()
        a.attention=0
        self.assertEqual(d.step().kind,"postpone")
        self.assertEqual(d.stack[-1].question,P("person","C"))
        a.attention=20
        d.resume()
        d.run()
        self.assertEqual(d.outcome,"agreed")

    def test_alternate_proof(self):
        alternative=Rule("title by charter",(P("charter","?x","?y"),),P("reclaim","?x","?y"))
        facts=[P("person","C"),P("owns","C","house"),P("charter","C","house")]
        a=part("A",facts,[RIGHT,alternative])
        b=part("B",[P("charter","C","house")],[alternative])
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        # Already knows the conclusion; acceptance doesn't require accepting RIGHT.
        self.assertEqual(kinds(d),["proof","concede"])
        self.assertNotIn(RIGHT,b.theory.rules)
        b=part("B",[],[alternative],trusted=frozenset({"A"}))
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        h=kinds(d)
        self.assertIn("challenge_rule",h)
        self.assertEqual([x.proof.rule for x in d.history if x.kind=="proof"],[RIGHT,alternative])
        self.assertEqual(d.outcome,"agreed")

    def test_alternate_premise_proof(self):
        a=part("A",[P("twin","C"),P("born","C"),P("owns","C","house")],[PERSON,RIGHT,Rule("birth confers personhood",(P("born","?x"),),P("person","?x"))])
        b=part("B",[P("born","C"),P("owns","C","house")],[RIGHT,Rule("birth confers personhood",(P("born","?x"),),P("person","?x"))])
        # Force a genuine challenge rather than already knowing the conclusion.
        b.theory.withdraw(P("born","C"))
        b.trusted=frozenset({"A"})
        d=Dialogue(Situation(P("reclaim","C","house")),a,b)
        kinds(d)
        self.assertIn("challenge_rule",[x.kind for x in d.history])
        self.assertEqual(d.outcome,"agreed")

    def test_failed_argument_can_end_in_practical_proposal(self):
        a=part("A",[P("person","C")],[],concerns={"shelter":2})
        b=part("B",[P("!person","C")],[])
        d=Dialogue(Situation(P("person","C"),options=(Option("temporary shelter",(("shelter",1),)),)),a,b)
        self.assertEqual(kinds(d),["testimony","disagree","testimony","disagree","proposal"])
        self.assertEqual(d.outcome,"disagreed")
        self.assertEqual(d.proposal,"temporary shelter")
        self.assertEqual(b.theory.status(P("person","C")),"opposed")

    def test_negative_opening_is_argument_not_ignorance(self):
        a=part("A",[P("!person","C")],[])
        b=part("B",[P("!person","C")],[])
        d=Dialogue(Situation(P("person","C")),a,b)
        self.assertEqual(kinds(d),["testimony","concede"])
        self.assertEqual(d.resolution,P("!person","C"))
        self.assertEqual(d.outcome,"agreed")

    def test_pause_and_resume(self):
        a=part("A",[P("person","C")],[])
        b=part("B",[P("person","C")],[])
        b.attention=0
        d=Dialogue(Situation(P("person","C")),a,b)
        self.assertEqual(kinds(d),["testimony","postpone"])
        self.assertEqual(d.outcome,"postponed")
        b.attention=4
        self.assertTrue(d.resume())
        self.assertEqual(kinds(d)[-1],"concede")
        self.assertEqual(d.outcome,"agreed")

    def test_no_false_proof(self):
        a=part("A",[P("person","C")],[],false_avowal=True)
        b=part("B",[],[])
        d=Dialogue(Situation(P("person","C")),a,b)
        self.assertEqual(kinds(d),["assertion"])
        self.assertIsNone(d.history[0].proof)
        self.assertEqual(a.theory.status(P("person","C")),"supported")

if __name__=="__main__":unittest.main()
