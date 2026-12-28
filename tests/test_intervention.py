import unittest
from unittest.mock import patch

from goblet.propositions import atom as P, Rule, Theory
from goblet.coldstore import EvidenceArchive, FieldLimitExceeded
from goblet.intervention import intervene

TITLE=Rule("deed conveys title",(P("deed","?a"),),P("owns","?a"),unless=(P("revoked","?a"),))
USE=Rule("occupation conveys title",(P("occupies","?a"),),P("owns","?a"))
HEIR=Rule("inheritance",(P("owns","?a"),P("heir","?b","?a")),P("owns","?b"))
Q=P("owns","A")
R=P("owns","B")

class InterventionTests(unittest.TestCase):
    def setUp(self):
        self.archive=EvidenceArchive()
    def tearDown(self):
        self.archive.close()
    def pair(self,facts,rules):
        return Theory("A",facts,rules),self.archive.theory("A",facts,rules)

    def test_exception_removal_can_enable_a_conclusion_and_proposed_rule_expands_field(self):
        hot,cold=self.pair([(P("deed","A"),"clerk"),(P("revoked","A"),"notice"),
                            (P("heir","B","A"),"genealogy")],[TITLE])
        for i in range(100):
            cold.assert_fact(P("unrelated",str(i)),"noise")
        rev=self.archive.revision
        kwargs=dict(remove_premises=(P("revoked","A"),),rules=(HEIR,))
        h=intervene(hot,(Q,R),**kwargs)
        with patch.object(self.archive,"all",side_effect=AssertionError("must warm only")):
            c=intervene(cold,(Q,R),max_warmed=3,**kwargs)
        for x,y in zip(h.changes,c.changes):
            self.assertEqual((x.before,x.after,x.proof_before,x.proof_after),
                             (y.before,y.after,y.proof_before,y.proof_after))
        self.assertEqual([("unknown","supported")]*2,[(d.before,d.after) for d in c.changed])
        self.assertEqual(c.before.revision,c.after.revision)
        self.assertEqual(c.after.revision,rev)
        self.assertEqual(self.archive.revision,rev)
        self.assertEqual(cold.status(Q),"unknown")
        self.assertNotIn(HEIR,cold.rules)
        with patch.object(self.archive,"all",side_effect=AssertionError("must warm only")):
            with self.assertRaises(FieldLimitExceeded):
                intervene(cold,(Q,R),max_warmed=2,**kwargs)
        self.assertEqual(self.archive.revision,rev)

    def test_alternate_proof_and_source_change_are_observable(self):
        hot,cold=self.pair([(P("deed","A"),"clerk"),(P("deed","A"),"register"),
                            (P("occupies","A"),"witness")],[TITLE,USE])
        for t in (hot,cold):
            source=intervene(t,(Q,),remove_sources=((P("deed","A"),"clerk"),)).changed[0]
            self.assertFalse(source.status_changed)
            self.assertTrue(source.proof_changed)
            self.assertIn("register",str(source.why()))
            alternate=intervene(t,(Q,),remove_rules=(TITLE,)).changed[0]
            self.assertEqual(alternate.before,"supported")
            self.assertEqual(alternate.after,"supported")
            self.assertEqual(alternate.proof_before.rule,TITLE)
            self.assertEqual(alternate.proof_after.rule,USE)
            self.assertEqual(t.status(Q),"supported")

    def test_historical_snapshot_record_removal_and_both_signs(self):
        f=[(P("deed","A"),"clerk"),(P("!owns","A"),"claimant")]
        _,cold=self.pair(f,[TITLE])
        then=self.archive.revision
        record=next(e for e in self.archive.evidence(cold.name) if e.source=="clerk")
        cold.withdraw(P("deed","A"))
        now=self.archive.revision
        old=intervene(cold,(Q,),at=then,remove_sources=(record.id,))
        self.assertEqual((old.changed[0].before,old.changed[0].after),("both","opposed"))
        self.assertEqual(old.before.revision,then)
        self.assertEqual(old.after.revision,then)
        self.assertEqual(old.after.sources(Q),())
        self.assertEqual(old.after.proof(Q.opposite()),old.before.proof(Q.opposite()))
        add=intervene(cold,(Q,),assumptions=(P("deed","A"),))
        self.assertEqual((add.changed[0].before,add.changed[0].after),("opposed","both"))
        self.assertEqual(add.after.sources(Q),())
        self.assertEqual(self.archive.revision,now)
        self.assertEqual(cold.status(Q),"opposed")

    def test_invalid_input_and_no_effect(self):
        hot,cold=self.pair([],[])
        for t in (hot,cold):
            rev=self.archive.revision
            with self.assertRaises(ValueError):
                intervene(t,(Q,),assumptions=(P("oops","?x"),))
            with self.assertRaises(ValueError):
                intervene(t,(Q,),max_depth=-1)
            self.assertEqual(intervene(t,(Q,),remove_premises=(P("deed","A"),)).changed,())
            self.assertEqual(self.archive.revision,rev)
        with self.assertRaises(ValueError):
            intervene(hot,(Q,),at=0)
