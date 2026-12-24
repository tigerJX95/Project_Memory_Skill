import json, tempfile, unittest, zipfile
from pathlib import Path
from check_skill import inspect
from blind_pair import pair,tally
from scorecard import score
from benchmark import datasets
from test_benchmark import sample
class Tests(unittest.TestCase):
    def test_rubric(self):
        from scorecard import HERE
        review=json.loads((HERE/"baseline-review.json").read_text())
        r=score(review);self.assertEqual(r["static_subtotal"],65);self.assertIsNone(r["composite"])
        full=score(review,sample("dev"),"dev");self.assertEqual(full["composite"],87)
        missing=dict(review);missing.pop("routing")
        with self.assertRaises(ValueError):score(missing)
    def test_pair(self):
        cid=next(iter(datasets("dev")[0]));a=[dict(case_id=cid,trial=1,output="foo old")];b=[dict(case_id=cid,trial=1,output="foo new")]
        panels,keys=pair(a,b,"dev",["foo"],3)
        self.assertTrue(all("foo" not in json.dumps(p) for p in panels))
        votes=[dict(judge=k["judge"],votes={"p001":{"choice":"A" if k["key"]["p001"]["A"]=="candidate" else "B","reason":"test"}}) for k in keys]
        self.assertEqual(tally(keys,votes)["win"],1)
        with self.assertRaises(ValueError):tally(keys,votes[:2])
    def test_bad_pair(self):
        with self.assertRaises(ValueError):pair([],[],"dev",[],3)
    def test_zip_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bad.zip"
            with zipfile.ZipFile(p,"w") as z:z.writestr("project-memory-skill/../x","bad")
            with self.assertRaises(ValueError):inspect(p)
if __name__=="__main__":unittest.main()
