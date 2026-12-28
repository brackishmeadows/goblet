import random
import tempfile
import unittest
from pathlib import Path
from goblet.coldstore import EvidenceArchive,ForgottenSource,FieldLimitExceeded
from goblet.propositions import atom as P, Rule, Theory

TITLE=Rule('recorded title creates claim',(P('deed','?person','?home'),),P('owns','?person','?home'))
HEIR=Rule('a successor inherits a claim',(P('heir','?h','?p'),P('owns','?p','?home')),P('owns','?h','?home'),
          unless=(P('disclaimed','?h','?home'),))

class ColdstoreTests(unittest.TestCase):
    def setUp(self):
        self.a=EvidenceArchive()
    def tearDown(self):self.a.close()

    def test_demand_field_keeps_binding_and_private_access(self):
        a=self.a
        e=a.record(P('deed','Mara','cottage'),'signed deed',origin='simulated',event='day 12 grant')
        other=a.record(P('deed','Sable','cottage'),'private deed',origin='simulated',event='day 15 grant')
        a.learn('court',e,method='document')
        a.learn('Sable',other)
        a.accept_rule('court',TITLE)
        for i in range(200):
            r=a.record(P('deed',f'owner{i}',f'home{i}'),'unrelated document')
            a.learn('court',r,method='document')
            r=a.record(P('fish',f'fish{i}'),'unrelated catch')
            a.learn('court',r)
        before=a.revision
        answer=a.ask('court',P('owns','Mara','cottage'))
        self.assertEqual(answer.status,'supported')
        self.assertEqual(len(answer.field.evidence),1)
        self.assertEqual(answer.sources()[0].id,e)
        self.assertEqual(answer.sources()[0].event,'day 12 grant')
        self.assertEqual(a.ask('court',P('owns','Sable','cottage')).status,'unknown')
        self.assertEqual(a.ask('Mara',P('deed','Mara','cottage')).status,'unknown')
        self.assertEqual(a.revision,before)
        self.assertEqual(set(a.observers()),{'court','Sable'})
        self.assertEqual(len(a.evidence('court')),401)

    def test_budget_does_not_manufacture_unknown(self):
        t=self.a.theory('court',[(P('deed','A','H'),'deed')],[TITLE])
        revision=self.a.revision
        for kwargs in ({'max_patterns':1},{'max_warmed':0}):
            with self.assertRaises(FieldLimitExceeded):
                self.a.ask('court',P('owns','A','H'),**kwargs)
        self.assertEqual(self.a.revision,revision)
        self.assertEqual(t.status(P('owns','A','H')),'supported')

    def test_scoped_forgetting_and_actual_relearning(self):
        a=self.a
        e=a.record(P('deed','Mara','cottage'),'Mara privately saw the deed',origin='simulated',event='private hearing')
        a.learn('Mara',e);a.learn('Clerk',e,source='Clerk inspected the ledger',method='document')
        a.accept_rule('Mara',TITLE);a.accept_rule('Clerk',TITLE)
        q=P('owns','Mara','cottage');before=a.revision
        self.assertEqual(a.ask('Mara',q).status,'supported')
        a.forget('Mara',e)
        self.assertEqual(a.ask('Mara',q).status,'unknown')
        self.assertEqual(a.ask('Clerk',q).status,'supported')
        self.assertEqual(a.ask('Mara',q,at=before).status,'supported')
        self.assertEqual(a.inspect_record(e)['event'],'private hearing')
        with self.assertRaises(ForgottenSource):a.learn('Mara',e)
        with self.assertRaises(ValueError):a.learn('Mara',e,method='testimony')
        a.learn('Mara',e,source='Clerk told me after forgetting',method='testimony')
        proof=a.ask('Mara',q)
        self.assertEqual(proof.status,'supported')
        self.assertEqual(proof.sources()[0].source,'Clerk told me after forgetting')
        self.assertIsNone(proof.sources()[0].event)
        self.assertIsNone(proof.sources()[0].original_source)

    def test_recursive_chain_and_contested_exception_match_eager(self):
        t=self.a.theory('judge',[(P('deed','A','H'),'deed'),
            (P('heir','B','A'),'parentage'),(P('heir','C','B'),'parentage'),
            (P('disclaimed','B','H'),'renunciation')],[TITLE,HEIR])
        q=P('owns','C','H')
        self.assertEqual(t.status(q),'unknown')
        t.assert_fact(P('!disclaimed','B','H'),'contrary witness')
        self.assertEqual(t.status(q),'supported')
        t.assert_fact(q.opposite(),'rival court')
        self.assertEqual(t.status(q),'both')
        a=self.a.ask('judge',q);warm=t.fork()
        self.assertEqual(a.proof,warm.closure()[q])
        self.assertEqual(a.counterproof,warm.closure()[q.opposite()])
        for depth in range(5):
            self.assertEqual(self.a.ask('judge',q,max_depth=depth).status,warm.status(q,warm.closure(max_depth=depth)))
        self.a.withdraw_rule('judge',HEIR)
        self.assertEqual(t.status(q),'opposed')

    def test_partial_retraction_preserves_order_and_ephemeral_forks(self):
        t=self.a.theory('judge',[(P('deed','A','H'),'one'),(P('deed','B','H'),'two'),(P('deed','A','H'),'three')],[TITLE])
        t.withdraw(P('deed','A','H'),'one')
        self.assertEqual(list(t.facts),[P('deed','A','H'),P('deed','B','H')])
        p=t.fork();p.assert_fact(P('deed','C','H'),'hypothetical')
        self.assertEqual(p.status(P('owns','C','H')),'supported')
        self.assertEqual(t.status(P('owns','C','H')),'unknown')
        t.withdraw(P('deed','A','H'))
        self.assertFalse(t.assert_fact(P('deed','A','H'),'three'))
        t.assert_fact(P('deed','A','H'),'new testimony')
        self.assertEqual(list(t.facts),[P('deed','B','H'),P('deed','A','H')])

    def test_reopen_preserves_rules_access_and_history(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'facts.sqlite'
            a=EvidenceArchive(p)
            e=a.record(P('deed','A','H'),'scribe',origin='authored')
            a.learn('judge',e,method='document');a.accept_rule('judge',TITLE);rev=a.revision
            a.forget('judge',e);a.close()
            a=EvidenceArchive(p,create=False)
            self.assertEqual(a.ask('judge',P('owns','A','H')).status,'unknown')
            self.assertEqual(a.ask('judge',P('owns','A','H'),at=rev).status,'supported')
            a.close()
            with self.assertRaises(FileExistsError):EvidenceArchive(p)

    def test_combinatorial_differential(self):
        # Cycles, fixed constants, existential joins, explicit opposing
        # premises, arbitrary sources and normative rule types.
        rs=[TITLE,HEIR,
            Rule('transfer',(P('owns','?a','?h'),P('gave','?a','?b','?h')),P('owns','?b','?h')),
            Rule('trust',(P('deed','?a','H'),P('person','?a')),P('trusted','?a')),
            Rule('no title',(P('!person','?a'),P('deed','?a','?h')),P('!owns','?a','?h'),kind='judgment'),
            Rule('loop',(P('trusted','?a'),),P('person','?a'))]
        rng=random.Random(19);names=('A','B','C','D');homes=('H','I')
        for trial in range(12):
            facts=[]
            for n in names:
                for predicate in ('person','!person','trusted'):
                    if rng.randrange(3)==0:facts.append((P(predicate,n),f'obs{len(facts)}'))
                for h in homes:
                    for predicate in ('deed','disclaimed','!disclaimed','!owns'):
                        if rng.randrange(4)==0:facts.append((P(predicate,n,h),f'obs{len(facts)}'))
                    for m in names:
                        if rng.randrange(6)==0:facts.append((P('gave',n,m,h),f'obs{len(facts)}'))
                        if rng.randrange(8)==0:facts.append((P('heir',n,m),f'obs{len(facts)}'))
            t=self.a.theory(f'trial{trial}',facts,rs);eager=Theory(t.name,facts,rs)
            for depth in (None,1,3):
                closure=eager.closure(max_depth=depth)
                for n in names:
                    for h in homes:
                        q=P('owns',n,h);v=self.a.ask(t.name,q,max_depth=depth)
                        self.assertEqual(v.status,eager.status(q,closure),(trial,depth,q))
                        self.assertEqual(v.proof,closure.get(q),(trial,depth,q))
                        self.assertEqual(v.counterproof,closure.get(q.opposite()),(trial,depth,q))
if __name__=='__main__':unittest.main()
