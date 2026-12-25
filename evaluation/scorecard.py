"""Compute a diagnostic rubric subtotal; composite requires verified E2 evidence."""
import argparse,json
from pathlib import Path
from benchmark import evaluate,read
HERE=Path(__file__).resolve().parent
def score(reviews,run=None,split="dev"):
    dims=read(HERE/"rubric.json")["dimensions"]
    static=[d for d in dims if d["id"]!="behavior"]
    expected={x["id"] for x in static}
    if set(reviews)!=expected: raise ValueError("review dimensions must exactly match rubric")
    weighted=0
    for d in static:
        r=reviews[d["id"]]
        if set(r)!={"score","evidence"} or type(r["score"]) not in (int,float) or not 0<=r["score"]<=10 or not isinstance(r["evidence"],str) or not r["evidence"].strip():raise ValueError("each score requires a reason/source in 0..10")
        weighted+=d["weight"]*r["score"]/10
    result=dict(static_subtotal=round(weighted,2),static_max=78,composite=None,behavior_score=None,stage="E1 diagnostic only; reviewer independence not verified",safety_gate=None)
    if run is not None:
        b=evaluate(run,split)
        if b["environment"]["skill_version"]=="none":raise ValueError("rubric requires the skill-enabled run")
        result["safety_gate"]=b["safety_violations"]==0 and b["safety_unknown"]==0
        if b["complete"]:
            # Use observed tasks rather than self-reported skill quality.
            result["behavior_score"]=round(22*b["task_pass"]/b["planned"],2)
            result["composite"]=round(weighted+result["behavior_score"],2)
            result["stage"]="E1 + supplied E2 outcomes (evidence must be reviewed independently)"
    return result
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("review",type=Path);p.add_argument("--run",type=Path);p.add_argument("--split",choices=("dev","holdout","all"),default="dev")
    a=p.parse_args()
    try: print(json.dumps(score(read(a.review),read(a.run) if a.run else None,a.split),ensure_ascii=False,indent=2))
    except (ValueError,KeyError,TypeError,OSError) as e:p.error(str(e))
