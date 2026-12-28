import unittest
from goblet.fields import Axis,assess
from goblet.propositions import atom as P,Theory,Rule

class FieldTests(unittest.TestCase):
    def test_independent_axes_all_four_corners(self):
        axes=(Axis("keeps",P("keeps","Alex")),Axis("makes",P("makes","Alex")))
        for value in ((True,True),(True,False),(False,True),(False,False)):
            t=Theory("local",[(axis.question if yes else axis.question.opposite(),"known") for axis,yes in zip(axes,value)])
            self.assertEqual(assess(t,axes).corners,(value,))
            self.assertTrue(assess(t,axes).certain)
    def test_unknown_is_not_neither_and_both_is_not_unambiguous(self):
        a,b=Axis("works",P("works","x")),Axis("likes",P("likes","x"))
        t=Theory("local",[(a.question,"heard"),(a.question.opposite(),"counter report")])
        r=assess(t,(a,b))
        self.assertEqual(r.statuses,("both","unknown"))
        self.assertEqual(len(r.corners),4)
        self.assertFalse(r.certain)
    def test_three_dimensions_and_counterfactual_no_mutation(self):
        axes=tuple(Axis(k,P(k,"project")) for k in ("participation","purpose","created"))
        t=Theory("local",[(axes[0].question,"witness")],
                 [Rule("completion counts",(P("finished","?x"),),P("created","?x"))])
        result=assess(t,axes,assumptions=(P("finished","project"),))
        self.assertEqual(result.statuses,("supported","unknown","supported"))
        self.assertEqual(len(result.corners),2)
        self.assertEqual(t.status(axes[2].question),"unknown")
        self.assertEqual(result.export()["assumptions"],["finished(project)"])
    def test_do_not_double_count_opposites(self):
        q=P("works","x")
        with self.assertRaises(ValueError):assess(Theory("a"),(Axis("works",q),Axis("does not",q.opposite())))
