"""Missing grounds, disagreement and a directly evidenced exception differ."""
import unittest
from unittest.mock import patch
from goblet.propositions import atom as P, Rule, Theory
from goblet.coldstore import EvidenceArchive
from goblet.inquiry import why_not


TITLE = Rule("deed title", (P("deed","?u","?h"),),
             P("owns","?u","?h"), unless=(P("revoked","?u","?h"),))
HEIR = Rule("inherit", (P("heir","?u","?p"),P("owns","?p","?h")),
            P("owns","?u","?h"))
REVOKED = Rule("revocation inferred", (P("notice","?u","?h"),),
               P("revoked","?u","?h"))
Q = P("owns","A","H")


class InquiryTests(unittest.TestCase):
    def setUp(self):
        self.archive = EvidenceArchive()

    def tearDown(self):
        self.archive.close()

    def parity(self, facts, rules, q=Q, **opts):
        facts=[(p, "seen "+str(p)) for p in facts]
        hot=Theory("local", facts, rules)
        cold=self.archive.theory("local", facts, rules)
        hidden=self.archive.theory("private", [(P("secret","nobody"),"private")], ())
        rev=self.archive.revision
        a=why_not(hot,q,**opts)
        with patch.object(self.archive, "all", side_effect=AssertionError("eager materialization")):
            b=why_not(cold,q,**opts)
        self.assertEqual(a,b)
        self.assertEqual(self.archive.revision,rev)
        self.assertNotIn("nobody",repr(a))
        return a

    def test_missing_is_not_opposition(self):
        a=self.parity([P("!revoked","A","H")],[TITLE])
        self.assertEqual(a.status,"unknown")
        self.assertEqual(a.routes[0].reason,"insufficient premises")
        self.assertEqual(a.routes[0].premises[0].status,"unknown")
        self.assertEqual(a.routes[0].exceptions[0].status,"opposed")

    def test_opposition(self):
        d=P("!deed","A","H")
        a=self.parity([d,Q.opposite()],[TITLE])
        self.assertEqual(a.status,"opposed")
        self.assertEqual(a.routes[0].reason,"opposed premises")
        self.assertEqual(a.routes[0].premises[0].counterproof.claim,d)

    def test_explicit_exception(self):
        a=self.parity([P("deed","A","H"),P("revoked","A","H")],[TITLE])
        self.assertEqual(a.status,"unknown")
        self.assertEqual(a.routes[0].reason,"explicit exception")
        self.assertTrue(a.routes[0].exceptions[0].decisive_exception)

    def test_inferred_exception_not_decisive(self):
        a=self.parity([P("deed","A","H"),P("notice","A","H")],[TITLE,REVOKED])
        self.assertEqual(a.status,"supported")
        self.assertEqual(a.routes[0].exceptions[0].status,"supported")
        self.assertFalse(a.routes[0].exceptions[0].decisive_exception)
        self.assertEqual(a.routes[0].reason,"satisfied premises")

    def test_contested_exception_and_premise(self):
        a=self.parity([P("deed","A","H"),P("!deed","A","H"),P("revoked","A","H"),
                       P("!revoked","A","H"),Q.opposite()],[TITLE])
        self.assertEqual(a.status,"both")
        self.assertEqual(a.routes[0].reason,"contested premises")
        self.assertFalse(a.routes[0].exceptions[0].decisive_exception)

    def test_recursive_grounding(self):
        a=self.parity([P("deed","C","H"),P("heir","B","C"),P("heir","A","B")],
                       [TITLE,HEIR])
        self.assertEqual(a.status,"supported")
        branch=next(r for r in a.routes if dict(r.bindings).get("?p")=="B")
        self.assertEqual(branch.reason,"satisfied premises")
        self.assertEqual(branch.premises[1].proof.claim,P("owns","B","H"))

    def test_cycle_without_base(self):
        a=self.parity([P("heir","A","A")],[HEIR])
        self.assertEqual(a.status,"unknown")
        self.assertTrue(all(r.reason=="insufficient premises" for r in a.routes))

    def test_budget_and_partial(self):
        a=self.parity([P("heir","A","B"),P("heir","A","C")],[HEIR],max_branches=1)
        self.assertTrue(a.exhausted)
        self.assertFalse(a.complete)
        self.assertEqual(a.branches,1)
        self.assertEqual(a.routes[-1].reason,"budget exhausted")
        self.assertEqual(a.routes[-1].unbound,("?p",))

    def test_actual_grounding_precedes_unrelated_constants(self):
        facts=[P("heir","A","Z"),P("owns","Z","H")] + [
                P("irrelevant",str(i)) for i in range(100)]
        a=self.parity(facts,[HEIR],max_branches=1)
        self.assertEqual(a.routes[0].reason,"satisfied premises")
        self.assertEqual(dict(a.routes[0].bindings)["?p"],"Z")
        self.assertTrue(a.exhausted)

    def test_depth_limit(self):
        a=self.parity([P("deed","A","H")],[TITLE],max_depth=0)
        self.assertEqual(a.status,"unknown")
        self.assertEqual(a.routes[0].reason,"depth limit")
        self.assertTrue(a.depth_limited)

    def test_unbound_without_local_domain(self):
        r=Rule("a visitor exists",(P("visitor","?u"),),P("has_visitor"))
        a=self.parity([], [r],q=P("has_visitor"))
        self.assertFalse(a.complete)
        self.assertFalse(a.exhausted)
        self.assertEqual(a.routes[0].reason,"unbound premises")
        self.assertEqual(a.routes[0].premises[0].status,"unbound")

    def test_no_matching_local_rule(self):
        a=self.parity([],[TITLE],q=P("exists","A"))
        self.assertEqual(a.routes,())
        self.assertEqual(a.status,"unknown")
