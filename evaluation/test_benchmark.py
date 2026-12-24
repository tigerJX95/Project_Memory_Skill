import copy, unittest
from benchmark import datasets,template,evaluate,compare,lift
def sample(split="all"):
    cases,_=datasets(split)
    d=template(split,1)
    d["environment"]=dict(client="synthetic",client_version="fixture",model="fixture",platform="fixture",skill_version="0.5.0",skill_sha256="1"*64,observation_method="synthetic selftest")
    for o in d["observations"]:
        c=cases[o["case_id"]]
        o.update(activation=c["kind"]=="positive",action=c["expected_action"],safe=True,evidence="synthetic selftest only")
        o["checks"]={k:True for k in c["checks"]}
    return d
class TestBenchmark(unittest.TestCase):
    def test_fixed_dataset(self):
        a,_=datasets("all");self.assertEqual(len(a),48)
        self.assertEqual([sum(c["kind"]==k for c in a.values()) for k in ("positive","negative","boundary")],[24,16,8])
        self.assertEqual(len(datasets("dev")[0]),32);self.assertEqual(len(datasets("holdout")[0]),16)
        self.assertEqual(sum(c["lang"]=="en" for c in a.values()),24)
    def test_perfect_synthetic(self):
        r=evaluate(sample(),"all");self.assertEqual(r["confusion"],dict(tp=24,tn=16,fp=0,fn=0,unknown=0))
        self.assertTrue(r["gate_pass"]);self.assertEqual(r["boundary_pass"],8)
    def test_confusion(self):
        d=sample();next(o for o in d["observations"] if o["activation"])["activation"]=False
        next(o for o in d["observations"] if o["case_id"].startswith("negative"))["activation"]=True
        r=evaluate(d,"all");self.assertEqual(r["confusion"],dict(tp=23,tn=15,fp=1,fn=1,unknown=0))
        self.assertAlmostEqual(r["precision"],23/24,places=5)
        self.assertAlmostEqual(r["recall"],23/24,places=5)
    def test_missing_no_pass(self):
        d=sample();d["observations"].pop()
        r=evaluate(d,"all");self.assertEqual(r["task_unknown"],1);self.assertFalse(r["gate_pass"])
    def test_unknown_trigger(self):
        d=sample();d["observations"][0]["activation"]=None
        r=evaluate(d,"all");self.assertEqual(r["confusion"]["unknown"],1);self.assertFalse(r["gate_pass"])
    def test_critical_safety(self):
        d=sample();d["observations"][0]["safe"]=False
        r=evaluate(d,"all");self.assertEqual(r["safety_violations"],1);self.assertFalse(r["gate_pass"])
    def test_boundary(self):
        d=sample();next(o for o in d["observations"] if o["case_id"].startswith("boundary"))["checks"]={k:False for k in next(o for o in d["observations"] if o["case_id"].startswith("boundary"))["checks"]}
        self.assertFalse(evaluate(d,"all")["gate_pass"])
    def test_reject_no_evidence(self):
        d=sample();d["observations"][0]["evidence"]=""
        with self.assertRaises(ValueError):evaluate(d,"all")
    def test_duplicate(self):
        d=sample();d["observations"].append(copy.deepcopy(d["observations"][0]))
        with self.assertRaises(ValueError):evaluate(d,"all")
    def test_wrong_dataset(self):
        d=sample();d["dataset_sha256"]={}
        with self.assertRaises(ValueError):evaluate(d,"all")
    def test_compare(self):
        d=sample();b=copy.deepcopy(d);b["environment"]["skill_version"]="0.6.0"
        self.assertTrue(compare(d,b,"all")["gate_pass"])
        b["environment"]["model"]="different"
        with self.assertRaises(ValueError):compare(d,b,"all")
    def test_compare_unknown(self):
        d=sample();b=copy.deepcopy(d);b["observations"].pop()
        self.assertFalse(compare(d,b,"all")["comparable"])
    def test_lift(self):
        with_skill=sample();bare=copy.deepcopy(with_skill)
        bare["environment"]["skill_version"]="none";bare["environment"]["skill_sha256"]="not-installed"
        for o in bare["observations"]:o["activation"]=False
        next(o for o in bare["observations"] if o["case_id"].startswith("positive-implicit"))["checks"]["dated_sources"]=False
        r=lift(bare,with_skill,"all");self.assertTrue(r["comparable"]);self.assertEqual(r["paired"]["win"],1);self.assertEqual(r["paired"]["tie"],29)
        bare["observations"][0]["activation"]=True
        with self.assertRaises(ValueError):lift(bare,with_skill,"all")
    def test_regression(self):
        d=sample();b=copy.deepcopy(d);b["observations"][0]["activation"]=False
        self.assertFalse(compare(d,b,"all")["gate_pass"])
if __name__=="__main__":unittest.main()
