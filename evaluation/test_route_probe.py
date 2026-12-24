import unittest
from route_probe import score,TARGET
class Tests(unittest.TestCase):
    def setUp(self):
        self.key={"mapping":{"q1":{"id":"p","kind":"positive","expected_action":"handoff"},"q2":{"id":"n","kind":"negative","expected_action":"no-skill"},"q3":{"id":"b","kind":"boundary","expected_action":"clarify"}}}
        self.votes=[{"id":"q1","selected":TARGET,"clarify":False},{"id":"q2","selected":"none","clarify":False},{"id":"q3","selected":TARGET,"clarify":True}]
    def test_perfect(self):
        r=score(self.key,self.votes);self.assertEqual(r["precision"],1);self.assertEqual(r["boundary_pass"],1);self.assertTrue(r["complete"]);self.assertEqual(r["mode"],"metadata_selection_simulation")
    def test_unknown(self):
        r=score(self.key,self.votes[:1]);self.assertFalse(r["complete"]);self.assertEqual(r["unknown"],1);self.assertEqual(r["boundary_unknown"],1)
    def test_false_positive(self):
        self.votes[1]["selected"]=TARGET;r=score(self.key,self.votes);self.assertEqual(r["fp"],1);self.assertEqual(r["precision"],0.5)
    def test_duplicate(self):
        with self.assertRaises(ValueError):score(self.key,self.votes+[self.votes[0]])
if __name__=="__main__":unittest.main()
