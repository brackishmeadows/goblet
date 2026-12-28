import unittest
from goblet.propositions import Theory, Rule, atom as A
from goblet.coldstore import EvidenceArchive
from goblet.independent import independent_grounds as independent

Q=A('eligible','R')
R1=Rule('testimony creates eligibility',(A('witnessed','?x'),),A('eligible','?x'))
R2=Rule('another route',(A('heard','?x'),),A('eligible','?x'))

class IndependentTests(unittest.TestCase):
    def test_warm_shared_source_and_same_rule_independent(self):
        t=Theory('resident',[(A('witnessed','R'),'report A'),(A('heard','R'),'report A')],[R1,R2])
        r=independent(t,Q)
        self.assertEqual(r.status,'shared')
        self.assertEqual(r.shared,{('source','report A')})
        t.assert_fact(A('witnessed','R'),'separate document')
        r=independent(t,Q)
        self.assertEqual(r.status,'independent')
        self.assertEqual(r.first.proof.rule,R1)
        self.assertEqual(r.alternate.proof.rule,R1)
        self.assertFalse(r.shared)

    def test_cold_opaque_reports_and_same_record(self):
        a=EvidenceArchive()
        try:
            t=a.theory('resident',rules=[R1,R2])
            rid=a.record(A('witnessed','R'),'unknown source',event='unknown occasion')
            a.learn(t.name,rid,source='A told me',method='testimony')
            a.learn(t.name,rid,source='B told me',method='testimony')
            before=a.revision
            r=independent(t,Q)
            self.assertEqual(r.status,'shared')
            self.assertIn(('record',rid),r.shared)
            self.assertTrue(all(g.original_source is None and g.event is None for p in (r.first,r.alternate) for g in p.grounds))
            self.assertEqual(before,a.revision)
            other=a.record(A('heard','R'),'unknown second source')
            a.learn(t.name,other,source='C told me',method='testimony')
            self.assertEqual(independent(t,Q).status,'uncertain-provenance')
            # Archive has a private direct proof. A resident cannot use it.
            hidden=a.record(Q,'secret deed',event='private hearing')
            a.learn('other resident',hidden)
            a.learn(t.name,hidden,source='D told me',method='testimony')
            self.assertEqual(independent(t,Q).status,'uncertain-provenance')
        finally:a.close()

    def test_cold_direct_sources_events_and_scoped_forgetting(self):
        a=EvidenceArchive()
        try:
            t=a.theory('resident',rules=[R1,R2])
            first=a.record(A('witnessed','R'),'deed A',event='same grant')
            second=a.record(A('heard','R'),'copy of deed A',event='same grant')
            for r in (first,second):a.learn(t.name,r,method='document')
            self.assertEqual(independent(t,Q).status,'shared')
            third=a.record(A('witnessed','R'),'physical inspection',event='separate visit')
            a.learn(t.name,third)
            self.assertEqual(independent(t,Q).status,'independent')
            a.forget(t.name,third)
            self.assertEqual(independent(t,Q).status,'shared')
            a.forget(t.name,second)
            self.assertEqual(independent(t,Q).status,'no-alternative')
        finally:a.close()

    def test_exceptions_not_removed_and_budget(self):
        rule=Rule('blocked',(A('heard','?x'),),A('eligible','?x'),unless=(A('blocked','?x'),))
        t=Theory('resident',[(A('witnessed','R'),'first'),(A('heard','R'),'second'),(A('blocked','R'),'first')],[R1,rule])
        self.assertEqual(independent(t,Q).status,'no-alternative')
        self.assertEqual(independent(t,Q,max_paths=1).status,'budget-exhausted')
        self.assertEqual(independent(t,Q,max_warmed=1).status,'budget-exhausted')
        self.assertEqual(independent(t,Q,max_depth=0).status,'unsupported')
        t.assert_fact(A('!blocked','R'),'contrary witness')
        self.assertEqual(independent(t,Q).status,'independent')

    def test_warm_cold_parity_and_irrelevant_field(self):
        facts=[(A('witnessed','R'),'A'),(A('heard','R'),'B')]+[(A('witnessed',str(i)),str(i)) for i in range(100)]
        a=EvidenceArchive()
        try:
            t=a.theory('resident',facts,[R1,R2])
            warm=Theory('resident',facts,[R1,R2])
            self.assertEqual(independent(t,Q,max_warmed=2).status,'independent')
            self.assertEqual(independent(warm,Q,max_warmed=2).status,'independent')
        finally:a.close()
