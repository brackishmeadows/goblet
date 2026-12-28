import unittest
from unittest.mock import patch
from goblet.propositions import atom as P, Rule, Theory
from goblet.coldstore import EvidenceArchive
from goblet.discourse import Dialogue
from goblet.engagement import Participant, Situation

R=Rule("title",(P("person","?x"),P("deed","?x")),P("owns","?x"))
class VocabularyTests(unittest.TestCase):
    def test_unknown_in_dialogue_has_concrete_missing_premise(self):
        a=EvidenceArchive()
        try:
            hot=Theory("A",[(P("person","Mara"),"encounter")],[R])
            cold=a.theory("A",[(P("person","Mara"),"encounter")],[R])
            q=P("owns","Mara")
            for t in (hot,cold):
                other=Theory("B")
                d=Dialogue(Situation(q),Participant(t,depth=3,attention=5),Participant(other,depth=3,attention=5))
                move=d.step()
                self.assertEqual(move.kind,"unresolved")
                self.assertEqual(move.obstacle,P("deed","Mara"))
                self.assertEqual(move.obstacle_kind,"unknown")
                self.assertEqual(t.why_not(q).status,"unknown")
                self.assertEqual(t.intervene((q,),assumptions=(P("deed","Mara"),)).after.status(q),"supported")
                self.assertEqual(t.independent_grounds(q).status,"unsupported")
                self.assertEqual(t.direct_sources(P("person","Mara")),frozenset({"encounter"}))
                self.assertEqual(t.status(q),"unknown")
        finally:a.close()

if __name__=="__main__":unittest.main()
