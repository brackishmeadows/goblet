"""A press is a semantic boundary, not a storage setting."""
import unittest
from unittest.mock import patch
from goblet.propositions import atom as P, Rule, Theory, compare, probe_rule
from goblet.coldstore import EvidenceArchive, FieldLimitExceeded
from goblet.fields import assess, Axis
from goblet.engagement import Participant, Situation
from goblet.discourse import Dialogue, revise_rule

TITLE=Rule('deeds establish title',(P('deed','?x','?h'),),P('owns','?x','?h'),
           unless=(P('revoked','?x','?h'),))
HEIR=Rule('heirs inherit',(P('owns','?p','?h'),P('heir','?x','?p')),P('owns','?x','?h'))
ELIGIBLE=Rule('people may testify',(P('person','?x'),),P('eligible','?x'))

class PressTests(unittest.TestCase):
    def setUp(self):self.archive=EvidenceArchive()
    def tearDown(self):self.archive.close()

    def pair(self,name,facts,rules):
        records=[(a,'observed '+str(a)) for a in facts]
        return Theory(name,records,rules),self.archive.theory(name,records,rules)

    def test_trial_rules_expand_demands_and_do_not_write(self):
        facts=[P('deed','A','H'),P('heir','B','A'),P('!owns','B','H')]
        hot,cold=self.pair('clerk',facts,[TITLE])
        for i in range(200):cold.assert_fact(P('unrelated',str(i)),'irrelevant')
        q=P('owns','B','H');r=P('owns','A','H');rev=self.archive.revision
        for assumptions,rules,exclude in [
            ((),(),()),((),(HEIR,),()),((P('revoked','A','H'),),(HEIR,),()),
            ((P('revoked','A','H'),P('!revoked','A','H')),(HEIR,),()),
            ((),(HEIR,),(TITLE.name,))]:
            kwargs=dict(assumptions=assumptions,rules=rules,exclude=exclude)
            a=hot.press((q,r),**kwargs)
            with patch.object(self.archive,'all',side_effect=AssertionError('eager materialization')):
                b=cold.press((q,r),max_warmed=3,**kwargs)
            self.assertEqual(a.proofs,b.proofs)
            self.assertEqual(a.direct_facts,b.direct_facts)
            self.assertEqual(a.status(q),b.status(q))
            self.assertEqual(b.revision,rev)
            self.assertLessEqual(len(b.evidence),3)
            with self.assertRaises(ValueError):b.status(P('unrelated','0'))
        self.assertEqual(self.archive.revision,rev)
        self.assertEqual(cold.status(q),'opposed')
        self.assertNotIn(HEIR,cold.rules)
        with self.assertRaises(FieldLimitExceeded):cold.press((q,r),max_warmed=0)

    def test_fields_comparison_and_probe_use_the_same_press(self):
        a,b=self.pair('A',[P('deed','A','H'),P('heir','B','A'),P('!owns','B','H')],[TITLE,HEIR])
        x,y=self.pair('X',[P('deed','A','H'),P('!revoked','A','H')],[TITLE])
        q=P('owns','B','H');r=P('owns','A','H')
        axes=(Axis('heir',q),Axis('holder',r))
        domains={'?x':['A','B'],'?h':['H']}
        with patch.object(self.archive,'all',side_effect=AssertionError('eager materialization')):
            self.assertEqual(assess(a,axes,assumptions=(P('revoked','A','H'),)),
                             assess(b,axes,assumptions=(P('revoked','A','H'),)))
            self.assertEqual(compare(a,x,q),compare(b,y,q))
            self.assertEqual(probe_rule(a,TITLE,domains),probe_rule(b,TITLE,domains))
            self.assertEqual(a.constants(),b.constants())

    def test_daily_argument_and_scoped_proof_match(self):
        a,b=self.pair('A',[P('deed','A','H'),P('heir','B','A')],[TITLE,HEIR])
        x,y=self.pair('X',[P('deed','A','H'),P('revoked','A','H')],[TITLE,HEIR])
        q=P('owns','B','H')
        def dial(t,u):
            return Dialogue(Situation(q),Participant(t,depth=4,attention=30),
                            Participant(u,depth=4,attention=30))
        hot=dial(a,x);cold=dial(b,y)
        moves=hot.run()
        with patch.object(self.archive,'all',side_effect=AssertionError('eager materialization')):
            self.assertEqual(moves,cold.run())
        self.assertEqual(hot.outcome,cold.outcome)
        self.assertEqual(hot.revisions,cold.revisions)

    def test_rule_revision_is_a_real_archived_change(self):
        hot,cold=self.pair('A',[P('person','A'),P('person','B'),P('competent','A'),P('!competent','B'),
            P('eligible','A'),P('!eligible','B')],[ELIGIBLE])
        before=self.archive.revision
        self.assertEqual(revise_rule(hot,ELIGIBLE),revise_rule(cold,ELIGIBLE))
        self.assertEqual(cold.rules,hot.rules)
        self.assertEqual(cold.status(P('eligible','B')),'opposed')
        self.assertEqual(self.archive.ask('A',P('eligible','B'),at=before).status,'both')
        self.assertNotIn(ELIGIBLE,cold.rules)

    def test_press_revision_and_real_source(self):
        hot,cold=self.pair('A',[P('deed','A','H')],[TITLE])
        q=P('owns','A','H')
        first=cold.press((q,))
        self.assertEqual(len(first.sources(q)),1)
        cold.withdraw(P('deed','A','H'))
        self.assertEqual(first.status(q),'supported')
        self.assertEqual(cold.press((q,)).status(q),'unknown')
        self.assertEqual(self.archive.press('A',(q,),at=first.revision).proof(q),first.proof(q))
        trial=cold.press((q,),assumptions=(P('deed','A','H'),))
        self.assertEqual(trial.status(q),'supported')
        self.assertEqual(trial.sources(q),())
        self.assertEqual(cold.press((q,)).status(q),'unknown')

    def test_empty_and_variable_fields_are_rejected(self):
        hot,cold=self.pair('A',[],[])
        for t in (hot,cold):
            for qs in ((),(P('owns','?x','H'),)):
                with self.assertRaises(ValueError):t.press(qs)

if __name__=='__main__':unittest.main()
