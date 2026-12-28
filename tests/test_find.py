import random
import unittest
from unittest.mock import patch
from goblet.propositions import atom as P, Rule, Theory, SearchLimitExceeded
from goblet.coldstore import EvidenceArchive, FieldLimitExceeded

TITLE=Rule("title",(P("deed","?x","?h"),),P("owns","?x","?h"),
           unless=(P("revoked","?x","?h"),))
HEIR=Rule("inherit",(P("owns","?x","?h"),P("heir","?y","?x")),P("owns","?y","?h"))

class FindTests(unittest.TestCase):
    def setUp(self):self.a=EvidenceArchive()
    def tearDown(self):self.a.close()
    def pair(self,facts,rules=()):
        facts=[(a,"witness:"+str(a)) for a in facts]
        return Theory("local",facts,rules),self.a.theory("local",facts,rules)

    def test_find_signed_ground_instances_and_repeated_variables(self):
        hot,cold=self.pair([P("deed","A","H"),P("!owns","B","H"),P("!owns","A","H"),
            P("deed","C","I"),P("heir","D","A"),P("heir","E","D"),
            P("related","A","A"),P("related","B","A"),P("!related","B","B")],[TITLE,HEIR])
        for q in (P("owns","?x","H"),P("!owns","?x","H"),P("owns","?x","?h"),P("related","?x","?x")):
            for depth in (None,0,1,2,3):
                self.assertEqual(hot.find(q,max_depth=depth),cold.find(q,max_depth=depth))
        rows=cold.find(P("owns","?x","H"))
        self.assertEqual({r.bindings["?x"]:r.status for r in rows},{"A":"both","B":"opposed","D":"supported","E":"supported"})
        self.assertEqual(cold.find(P("related","?x","?x"))[1].status,"opposed")

    def test_find_scope_history_budget_and_no_materialization(self):
        hot,cold=self.pair([P("deed","A","H")],[TITLE])
        foreign=self.a.theory("foreign",[(P("deed","B","H"),"private"),(P("secret","B"),"private")],[TITLE])
        for i in range(300):cold.assert_fact(P("deed",f"x{i}",f"elsewhere{i}"),"other")
        rev=self.a.revision
        with patch.object(self.a,"all",side_effect=AssertionError("full materialization")):
            self.assertEqual(cold.find(P("owns","?x","H"),max_warmed=1)[0].bindings,{"?x":"A"})
            self.assertNotIn(("secret",1),cold.vocabulary())
            self.assertIn(("secret",1),foreign.vocabulary())
            with self.assertRaises(FieldLimitExceeded):cold.find(P("owns","?x","H"),max_warmed=0)
            with self.assertRaises(SearchLimitExceeded):cold.find(P("owns","?x","H"),max_matches=0)
        self.assertEqual(self.a.revision,rev)
        cold.withdraw(P("deed","A","H"))
        self.assertEqual(cold.find(P("owns","?x","H")),())
        self.assertEqual(self.a.find("local",P("owns","?x","H"),at=rev)[0].status,"supported")

    def test_find_trial_and_exceptions(self):
        hot,cold=self.pair([P("deed","A","H"),P("heir","B","A")],[TITLE])
        q=P("owns","?x","H");rev=self.a.revision
        for assumptions in ((),(P("revoked","A","H"),),(P("revoked","A","H"),P("!revoked","A","H"))):
            args=dict(assumptions=assumptions,rules=(HEIR,))
            self.assertEqual(hot.find(q,**args),cold.find(q,**args))
        self.assertEqual(self.a.revision,rev)
        self.assertEqual([r.claim for r in cold.find(q)],[P("owns","A","H")])

    def test_cycle_and_signed_join_differential(self):
        rng=random.Random(203);names="ABCD"
        for i in range(15):
            facts=[]
            for p in ("deed","!deed","revoked","!revoked","heir","!owns"):
                for x in names:
                    for y in names:
                        if rng.randrange(6)==0:facts.append((P(p,x,y),f"case {len(facts)}"))
            hot=Theory(f"case{i}",facts,[TITLE,HEIR]);cold=self.a.theory(hot.name,facts,hot.rules)
            for q in (P("owns","?x","?h"),P("!owns","?x","A"),P("owns","?x","?x")):
                self.assertEqual(hot.find(q),cold.find(q))

if __name__=="__main__":unittest.main()
