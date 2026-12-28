import unittest
from unittest.mock import patch
from goblet.propositions import atom as P, Rule, Theory, probe_rule
from goblet.coldstore import EvidenceArchive
from goblet.qualification import contrast,qualify,cases_for
from goblet.concept_formation import DiscoveryLimit

R=Rule('persons may witness',(P('person','?x'),),P('eligible','?x'))

def bindings(*names):
    return [{'?x':n} for n in names]

def facts():
    rows=[]
    for x,yes,marker in [('a',True,True),('b',True,True),('c',False,False),('d',False,False),
                         ('e',True,False),('f',False,True),('unknown',None,None)]:
        rows.append((P('person',x),'encounter '+x))
        if yes is not None:
            rows.extend([(P('eligible' if yes else '!eligible',x),'independent verdict '+x),
                         (P('answers' if yes else '!answers',x),'examination '+x),
                         (P('sealed' if marker else '!sealed',x),'registry '+x)])
    return rows

class QualificationTests(unittest.TestCase):
    def test_new_distinction_validates_and_confound_fails(self):
        t=Theory('observer',facts(),[R])
        original=list(t.rules);assertions=dict(t.facts)
        d=qualify(t,R,bindings('a','b','c','d'),holdout=bindings('e','f','unknown'))
        outcomes={str(x.guard[0]):x for x in d.candidates}
        self.assertEqual(outcomes['answers(?x)'].result,'validated')
        self.assertEqual(outcomes['sealed(?x)'].result,'contradicted')
        fit=outcomes['answers(?x)'];self.assertEqual(fit.validation[-1][1],'unscored:unknown')
        self.assertEqual(t.rules,original);self.assertEqual(t.facts,assertions)
        # The narrower rule makes no assertion about the opposite conclusion
        # in a subject outside scope. This is not a learned opposite law.
        trial=Theory('trial',[(P('person','x'),'visit'),(P('!answers','x'),'visit')],[fit.rule])
        self.assertEqual(trial.status(P('eligible','x')),'unknown')
        self.assertEqual(fit.validation[0][0].feature(P('answers','?x')).proof.source,'examination e')
        self.assertEqual(fit.validation[1][0].verdict.counterproof.source,'independent verdict f')

    def test_relational_conjunction_and_explicit_counterexamples(self):
        r=Rule('custody permits use',(P('holds','?p','?x'),),P('may_use','?p','?x'))
        rows=[]
        for subject,item,first,second,expected in [
                ('a','one',True,True,True),('b','two',True,True,True),
                ('c','three',True,False,False),('d','four',False,True,False),
                ('e','five',True,True,True),('f','six',False,True,False)]:
            for name,sign in [('holds',True),('maintains',first),('entrusted',second),('may_use',expected)]:
                rows.append((P(name if sign else '!'+name,subject,item),'observed '+subject+name))
        t=Theory('local',rows,[r]);cases=cases_for(t,r)
        train=[b for b in cases if b['?p'] in 'abcd'];held=[b for b in cases if b['?p'] in 'ef']
        d=qualify(t,r,train,holdout=held,features=(P('maintains','?p','?x'),P('entrusted','?p','?x')),discover_vocabulary=False)
        self.assertEqual(len(d.candidates),1)
        fit=d.candidates[0]
        self.assertEqual(set(fit.guard),{P('maintains','?p','?x'),P('entrusted','?p','?x')})
        self.assertEqual(fit.result,'validated')
        self.assertEqual(fit.rule.kind,'fact')

    def test_auxiliary_bindings_do_not_multiply_a_single_verdict(self):
        r=Rule('holds may speak',(P('holds','?p','?x'),),P('eligible','?p'))
        facts=[]
        for a,v in [('a',True),('b',False)]:
            facts.append((P('eligible' if v else '!eligible',a),'verdict '+a))
            for item in ['one','two','three']:
                facts.append((P('holds',a,item),'held '+a+item))
                facts.append((P('knows' if v else '!knows',a,item),'knows '+a+item))
        t=Theory('local',facts,[r]);cases=cases_for(t,r)
        self.assertFalse(qualify(t,r,cases).candidates)
        with self.assertRaises(ValueError):qualify(t,r,cases[:2],holdout=cases[2:3])

    def test_ignorance_and_verdict_proxy_not_distinctions(self):
        rows=[(P('person',x),'case') for x in 'abcd']
        rows.extend([(P('eligible',x),'independent') for x in 'ab'])
        rows.extend([(P('!eligible',x),'independent') for x in 'cd'])
        rows.extend([(P('answers',x),'exam') for x in 'ab'])
        proxy=Rule('verdict proxy',(P('eligible','?x'),),P('official','?x'))
        t=Theory('observer',rows,[R,proxy])
        d=qualify(t,R,bindings(*'abcd'))
        self.assertFalse(d.candidates)
        self.assertNotIn(P('official','?x'),d.contrast.features)
        self.assertEqual(d.contrast.cases[-1].feature(P('answers','?x')).status,'unknown')

    def test_competing_judgments_not_factual_counterexamples(self):
        rows=[(P('person',x),'case') for x in 'abcd']
        rows.extend([(P('acceptable',x),'exam') for x in 'ab'])
        rows.extend([(P('!acceptable',x),'exam') for x in 'cd'])
        rules=[R,Rule('affirm',(P('acceptable','?x'),),P('eligible','?x'),'judgment'),
                 Rule('oppose',(P('!acceptable','?x'),),P('!eligible','?x'),'judgment')]
        t=Theory('observer',rows,rules)
        self.assertFalse(qualify(t,R,bindings(*'abcd')).candidates)
        normative=Rule(R.name,R.premises,R.conclusion,'judgment')
        d=qualify(t,normative,bindings(*'abcd'))
        self.assertEqual(len(d.candidates),1)
        self.assertEqual(d.candidates[0].result,'provisional')
        self.assertEqual(d.contrast.cases[2].classification,'competing judgment')
        self.assertIn(R,t.rules)

    def test_cold_press_and_find_without_materialization(self):
        archive=EvidenceArchive()
        try:
            hot=Theory('observer',facts(),[R]);cold=archive.theory('observer',facts(),[R])
            # Unrelated observer records are not feature vocabulary or case evidence.
            other=archive.theory('stranger')
            other.assert_fact(P('secret','a'),'private')
            for n in range(100):other.assert_fact(P('unrelated',str(n)),'not visible')
            rev=archive.revision
            with patch.object(archive,'all',side_effect=AssertionError('full materialization')):
                d=qualify(cold,R,bindings(*'abcd'),holdout=bindings('e','f','unknown'))
                rows=cases_for(cold,R)
                probe=probe_rule(cold,R,{'?x':['a','b','c','d']})
            self.assertEqual({r['?x'] for r in rows},set('abcdef')|{'unknown'})
            self.assertEqual([c.classification for c in d.contrast.cases[:4]],[r[1] for r in probe])
            x=next(x for x in d.candidates if x.result=='validated')
            self.assertTrue(x.validation[0][0].verdict.sources)
            self.assertNotIn(P('secret','?x'),d.contrast.features)
            self.assertEqual(archive.revision,rev)
            self.assertEqual([c.result for c in d.candidates],[c.result for c in qualify(hot,R,bindings(*'abcd'),holdout=bindings('e','f','unknown')).candidates])
        finally:archive.close()

    def test_distinct_case_targets_with_shared_rumour_remain_provisional(self):
        rows=[(a,'the same rumour' if a.predicate=='eligible' else s) for a,s in facts()]
        t=Theory('observer',rows,[R])
        d=qualify(t,R,bindings(*'abcd'),holdout=bindings('e','f'))
        outcomes={str(x.guard[0]):x for x in d.candidates}
        self.assertEqual(outcomes['answers(?x)'].result,'provisional')
        self.assertEqual(outcomes['answers(?x)'].provenance,'shared verdict roots')
        # A genuinely accepted opposing case still conflicts; shared source
        # does not delete or smooth away contrary evidence.
        self.assertEqual(outcomes['sealed(?x)'].result,'contradicted')
    def test_shared_visible_event_prevents_false_source_independence(self):
        archive=EvidenceArchive()
        try:
            t=archive.theory('observer',[(a,s) for a,s in facts() if a.predicate!='eligible'],[R])
            for a,s in facts():
                if a.predicate=='eligible':t.assert_fact(a,s,event='one hearing',method='firsthand')
            d=qualify(t,R,bindings(*'abcd'),holdout=bindings('e','f'))
            fit=next(x for x in d.candidates if x.guard==(P('answers','?x'),))
            self.assertEqual(fit.result,'provisional')
            self.assertEqual(fit.provenance,'shared verdict roots')
        finally:archive.close()

    def test_distinct_local_report_labels_do_not_unmask_hidden_provenance(self):
        archive=EvidenceArchive()
        try:
            t=archive.theory('observer',[(a,s) for a,s in facts() if a.predicate!='eligible'],[R])
            for a,s in facts():
                if a.predicate!='eligible':continue
                record=archive.record(a,'private underlying informer',origin='testimony',event='same hidden event')
                archive.learn('observer',record,source='report received '+a.args[0],method='testimony')
            with patch.object(archive,'all',side_effect=AssertionError('full materialization')):
                d=qualify(t,R,bindings(*'abcd'),holdout=bindings('e','f'))
            fit=next(x for x in d.candidates if x.guard==(P('answers','?x'),))
            self.assertEqual(fit.result,'provisional');self.assertEqual(fit.provenance,'opaque verdict roots')
            self.assertNotIn('private underlying informer',str(fit))
            self.assertNotIn('same hidden event',str(fit))
        finally:archive.close()

    def test_budgets_case_independence_and_no_self_confirmation(self):
        t=Theory('observer',facts(),[R])
        with self.assertRaises(ValueError):qualify(t,R,bindings(*'abcd'),holdout=bindings('a'))
        with self.assertRaises(DiscoveryLimit):contrast(t,R,bindings(*'abcd'),max_queries=2)
        with self.assertRaises(DiscoveryLimit):qualify(t,R,bindings(*'abcd'),max_candidates=1)
        with self.assertRaises(DiscoveryLimit):cases_for(t,R,{'?x':list('abcd')},max_cases=1)
        blank=Theory('empty',[(P('person',x),'case') for x in 'abcd'],[R])
        d=qualify(blank,R,bindings(*'abcd'))
        self.assertFalse(d.candidates)
        self.assertTrue(all(r.classification=='open question' for r in d.contrast.cases))

if __name__=='__main__':unittest.main()
