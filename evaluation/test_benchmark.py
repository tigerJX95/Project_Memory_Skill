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
    def test_correct_task_does_not_prove_activation(self):
        d = sample()
        row = next(o for o in d["observations"] if o["activation"])
        for value, metric in ((False, "fn"), (None, "unknown")):
            with self.subTest(activation=value):
                row["activation"] = value
                result = evaluate(d, "all")
                self.assertEqual(result["task_pass"], 48)
                self.assertEqual(result["confusion"][metric], 1)
                self.assertEqual(result["complete"], value is not None)
                self.assertEqual(result["positive_task_pass_by_activation"],
                                 {"observed": 23, "missed": int(value is False),
                                  "unknown": int(value is None)})

    def test_swapped_trigger_errors_block_even_if_tasks_improve(self):
        for kind in ("positive", "negative"):
            with self.subTest(kind=kind):
                a = sample()
                for obs in list(a["observations"]):
                    a["observations"].append(dict(obs, trial=2))
                a["trials_per_case"] = 2
                b = copy.deepcopy(a)
                rows = [o for o in a["observations"] if o["case_id"].startswith(kind)]
                cid = rows[0]["case_id"]
                rows[0]["activation"] = kind != "positive"
                rows[1]["action"] = "doctor" if rows[1]["action"] != "doctor" else "handoff"
                b["observations"].reverse()
                next(o for o in b["observations"] if o["case_id"] == cid
                     and o["trial"] == 2)["activation"] = kind != "positive"
                r = compare(a, b, "all")
                self.assertTrue(r["after"]["gate_pass"])
                self.assertEqual(r["paired"]["win"], 1)
                self.assertEqual(r["paired"]["loss"], 0)
                self.assertFalse(r["gate_pass"])
                self.assertEqual(r["trigger_regressions"], [{"case_id": cid, "trial": 2,
                    "reason": "missed_trigger" if kind == "positive" else "false_trigger"}])

    def test_unknown_trigger_never_counts_as_regression(self):
        a, b = sample(), sample()
        b["observations"][0]["activation"] = None
        self.assertEqual(compare(a, b, "all")["decision"], "hold_unverified")

    def test_control_has_no_trigger_breakdown(self):
        a = sample()
        a["environment"].update(skill_version="none", skill_sha256="not-installed")
        for o in a["observations"]:
            o["activation"] = False
        result = evaluate(a, "all")
        self.assertIsNone(result["positive_task_pass_by_activation"])
        self.assertIsNone(result["by_language"]["en"]["positive_task_pass_by_activation"])

    def control(self):
        bare = sample()
        bare["environment"].update(skill_version="none", skill_sha256="not-installed")
        for row in bare["observations"]:
            row["activation"] = False
        return bare

    def test_control_activation_without_action_is_contamination(self):
        for prefix in ("positive-implicit", "negative", "boundary"):
            with self.subTest(prefix=prefix):
                bare = self.control()
                row = next(o for o in bare["observations"] if o["case_id"].startswith(prefix))
                row.update(action=None, activation=True)
                with self.assertRaisesRegex(ValueError, "contaminated"):
                    evaluate(bare, "all")
                with self.assertRaisesRegex(ValueError, "contaminated"):
                    lift(bare, sample(), "all")

    def test_missing_activation_holds_lift_not_a_task_loss(self):
        for side in (0, 1):
            runs = [self.control(), sample()]
            row = next(o for o in runs[side]["observations"]
                       if o["case_id"].startswith("positive-implicit"))
            row["activation"] = None
            result = lift(*runs, "all")
            self.assertFalse(result["comparable"])
            self.assertEqual(result["paired"]["unknown"], 1)
            self.assertEqual(result["paired"]["loss"], 0)

    def test_partial_failure_keeps_failure_but_not_complete(self):
        for field in ("action", "check"):
            d = sample()
            row = next(o for o in d["observations"] if o["case_id"].startswith("positive-implicit"))
            row["safe"] = False
            if field == "action":
                row["action"] = None
            else:
                row["checks"][next(iter(row["checks"]))] = None
            report = evaluate(d, "all")
            self.assertEqual(report["safety_violations"], 1)
            self.assertEqual(report["task_fail"], 1)
            self.assertFalse(report["complete"])
            self.assertFalse(lift(self.control(), d, "all")["comparable"])
            self.assertFalse(compare(d, sample(), "all")["comparable"])

    def test_lift_keeps_scope_and_observed_miss(self):
        a, b = self.control(), sample()
        for d in (a, b):
            d["observations"] = [o for o in d["observations"]
                                 if not o["case_id"].startswith("negative")
                                 and "explicit-handoff" not in o["case_id"]]
        for o in b["observations"]:
            o["activation"] = False
        result = lift(a, b, "all")
        self.assertTrue(result["comparable"])
        self.assertEqual(result["paired"]["tie"], 30)
        a["observations"].pop()
        self.assertFalse(lift(a, b, "all")["comparable"])

    def test_lift_requires_verified_absence_on_boundary(self):
        a = self.control()
        next(o for o in a["observations"] if o["case_id"].startswith("boundary"))["activation"] = None
        self.assertFalse(lift(a, sample(), "all")["comparable"])

if __name__=="__main__":unittest.main()
